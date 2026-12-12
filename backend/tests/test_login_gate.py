"""Round 3 Module 4, final pass: login admission (app/modules/auth/gate.py).

At most 4 logins check a password at once, at most 64 wait, any further login gets 503 LOGIN_BUSY
with Retry-After: 2 and nothing else happens. The API tests run every request in ONE event loop
(an ASGI client, as uvicorn does), so they can also prove that waiting logins hold no thread of the
shared AnyIO pool and that business endpoints keep answering during a burst.
"""

import asyncio
import threading
import time
from collections.abc import Callable

import anyio
import anyio.to_thread
import httpx2 as httpx  # the pinned test client (requirements-dev.txt)
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select

from app.core.config import Settings
from app.main import create_app
from app.modules.audit.models import AuditEvent
from app.modules.auth import service
from app.modules.auth.gate import LoginBusy, LoginGate
from tests.conftest import FakeClock

PASSWORD = "chai-and-biscuits"
BUSY = {"error": {"code": "LOGIN_BUSY", "message": "Too many sign-ins at once. Try again in a moment.", "details": {}}}


class HeldChecks:
    """Replaces the password check: each one is counted, and waits until `release` is set."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, *, released: bool = False, delay: float = 0.0) -> None:
        self.release = threading.Event()
        if released:
            self.release.set()
        self.running = self.peak = self.calls = 0
        self._lock = threading.Lock()
        real = service.verify_password

        def held(password: str, stored: str) -> bool:
            with self._lock:
                self.running += 1
                self.calls += 1
                self.peak = max(self.peak, self.running)
            try:
                assert self.release.wait(30), "the test never released the password checks"
                time.sleep(delay)
                return real(password, stored)
            finally:
                with self._lock:
                    self.running -= 1

        monkeypatch.setattr(service, "verify_password", held)


def _owner(app: FastAPI, username: str = "ramesh") -> None:
    with app.state.session_factory() as db:
        service.create_user(db, shop_id=1, username=username, password=PASSWORD, now=app.state.clock(), scrypt_n=2**10)


def _client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver")


async def _login(client: httpx.AsyncClient, username: str = "ramesh", password: str = PASSWORD) -> httpx.Response:
    return await client.post("/api/auth/login", json={"username": username, "password": password})


async def _until(condition: Callable[[], bool], timeout: float = 20) -> None:
    with anyio.fail_after(timeout):
        while not condition():
            await anyio.sleep(0.01)


def _audit(app: FastAPI, action: str) -> int:
    with app.state.session_factory() as db:
        return db.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.action == action)) or 0


def _idle(gate: LoginGate) -> bool:
    s = gate.stats()
    return (s["admitted"], s["active"], s["waiting"]) == (0, 0, 0)


def _shared_pool_in_use() -> int:
    return int(anyio.to_thread.current_default_thread_limiter().borrowed_tokens)


@pytest.fixture
def small_app(migrated_settings: Settings, clock: FakeClock) -> FastAPI:
    """1 running and 2 waiting: capacity 3."""
    app = create_app(migrated_settings.model_copy(update={"auth_login_concurrency": 1, "auth_login_queue": 2}))
    app.state.clock = clock
    return app


def test_the_defaults_are_four_running_and_sixty_four_waiting(app: FastAPI) -> None:
    gate = app.state.login_gate
    assert (gate.max_active, gate.max_waiting, gate.capacity) == (4, 64, 68)


# API: admission, overflow, release ------------------------------------------------------------


def test_at_most_68_are_admitted_and_every_other_login_gets_503_at_once(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    _owner(app)
    held = HeldChecks(monkeypatch)
    gate: LoginGate = app.state.login_gate
    results: list[httpx.Response] = []

    async def main() -> None:
        async with _client(app) as c:
            async def one() -> None:
                results.append(await _login(c))

            async with anyio.create_task_group() as tg:
                for _ in range(100):  # 100 correct logins at the same moment
                    tg.start_soon(one)
                await _until(lambda: len(results) == 32 and held.running == 4)
                s = gate.stats()
                assert (s["admitted"], s["active"], s["waiting"], s["refused"]) == (68, 4, 64, 32)
                assert _shared_pool_in_use() == 0  # 64 waiting logins hold no shared worker thread
                held.release.set()

    anyio.run(main)
    busy = [r for r in results if r.status_code == 503]
    assert len(busy) == 32 and all(r.json() == BUSY and r.headers["Retry-After"] == "2" for r in busy)
    assert sum(r.status_code == 200 for r in results) == 68  # every admitted correct login succeeded
    assert held.peak == 4 and held.calls == 68  # never more than 4 checks at once; none for refused logins
    assert gate.stats()["peak_admitted"] == 68 and gate.stats()["peak_active"] == 4
    assert _idle(gate) and _audit(app, "auth.login") == 68


def test_overflow_never_touches_the_lockout_or_the_audit_log_and_a_later_login_succeeds(
    small_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = small_app
    _owner(app)
    held = HeldChecks(monkeypatch)
    gate: LoginGate = app.state.login_gate
    admitted: list[httpx.Response] = []

    async def main() -> None:
        async with _client(app) as c:
            async def one() -> None:
                admitted.append(await _login(c))

            async with anyio.create_task_group() as tg:
                for _ in range(3):
                    tg.start_soon(one)
                await _until(lambda: gate.stats()["admitted"] == 3 and held.running == 1)
                # Twelve refused attempts: wrong passwords, an unknown user and a malformed name.
                refused = [await _login(c, "ramesh", f"wrong-{i}") for i in range(10)]
                refused += [await _login(c, "nobody"), await _login(c, "x")]
                for r in refused:
                    assert r.status_code == 503 and r.json() == BUSY
                    assert r.headers["Retry-After"] == "2"  # exactly two seconds
                    assert "set-cookie" not in r.headers
                assert app.state.login_throttle.tracked() == 0  # no failure recorded
                assert _audit(app, "auth.login_failed") == 0 and held.calls == 1  # no event, no hash
                held.release.set()
            assert [r.status_code for r in admitted] == [200, 200, 200]
            assert _idle(gate)
            later = await _login(c)  # capacity is free again: a legitimate login just works
            assert later.status_code == 200 and later.json()["username"] == "ramesh"
            # The ten refused wrong passwords never counted: four real failures still do not lock.
            for i in range(4):
                assert (await _login(c, "ramesh", f"real-wrong-{i}")).status_code == 401
            assert (await _login(c)).status_code == 200

    anyio.run(main)
    assert gate.stats()["refused"] == 12 and _idle(gate)


def test_places_are_given_back_after_every_kind_of_outcome(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    _owner(app)
    gate: LoginGate = app.state.login_gate

    async def main() -> None:
        async with _client(app) as c:
            for username, password, status in [
                ("ramesh", PASSWORD, 200),  # success
                ("ramesh", "wrong-password", 401),  # wrong password
                ("nobody", PASSWORD, 401),  # unknown user (dummy hash)
                ("x", PASSWORD, 401),  # impossible username (no hash)
            ]:
                assert (await _login(c, username, password)).status_code == status
                assert _idle(gate), (username, gate.stats())
            for i in range(4):
                await _login(c, "ramesh", f"wrong-{i}")
            assert (await _login(c)).status_code == 429  # locked
            assert _idle(gate)

            def boom(_password: str, _stored: str) -> bool:
                raise RuntimeError("unexpected")

            monkeypatch.setattr(service, "verify_password", boom)
            with pytest.raises(RuntimeError):
                await _login(c, "nobody")
            assert _idle(gate)

    anyio.run(main)


def test_business_endpoints_keep_answering_during_a_login_burst(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    _owner(app)
    gate: LoginGate = app.state.login_gate

    async def main() -> None:
        async with _client(app) as shopkeeper, _client(app) as burst:
            assert (await _login(shopkeeper)).status_code == 200  # signed in before the burst
            held = HeldChecks(monkeypatch)
            async with anyio.create_task_group() as tg:
                for _ in range(80):
                    tg.start_soon(_login, burst)
                await _until(lambda: gate.stats()["admitted"] == 68 and held.running == 4)
                assert _shared_pool_in_use() == 0
                # Twenty synchronous business requests at once still get the shared pool's threads.
                answers: list[int] = []

                async def business(path: str) -> None:
                    answers.append((await shopkeeper.get(path)).status_code)

                with anyio.fail_after(10):
                    async with anyio.create_task_group() as inner:
                        for path in ["/api/customers", "/api/reports/daily", "/api/auth/me", "/api/products"] * 5:
                            inner.start_soon(business, path)
                assert answers == [200] * 20
                assert gate.stats()["admitted"] == 68  # the burst is still held meanwhile
                held.release.set()
            assert _idle(gate)

    anyio.run(main)


def test_unknown_usernames_and_correct_logins_never_hash_more_than_four_at_once(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    _owner(app)
    held = HeldChecks(monkeypatch, released=True, delay=0.02)

    async def main() -> list[int]:
        async with _client(app) as c:
            codes: list[int] = []

            async def one(username: str) -> None:
                codes.append((await _login(c, username)).status_code)

            async with anyio.create_task_group() as tg:
                for i in range(30):
                    tg.start_soon(one, "ramesh")
                    tg.start_soon(one, f"sprayed{i}")  # password spraying over unknown names
            return codes

    codes = anyio.run(main)
    assert sorted(codes) == [200] * 30 + [401] * 30
    assert held.peak <= 4 and held.calls == 60
    assert _idle(app.state.login_gate)


# The gate itself: cancellation, timeouts, errors and races -------------------------------------


def test_cancelled_or_timed_out_waiters_give_their_place_back() -> None:
    async def main() -> None:
        gate = LoginGate(1, 2)
        release = threading.Event()
        async with anyio.create_task_group() as tg:
            tg.start_soon(gate.run, release.wait)  # holds the only running place
            await _until(lambda: gate.stats()["active"] == 1)
            with anyio.move_on_after(0.05):  # cancelled while waiting
                await gate.run(lambda: "never")
            assert gate.stats()["admitted"] == 1 and gate.stats()["waiting"] == 0
            with pytest.raises(TimeoutError), anyio.fail_after(0.05):  # timed out while waiting
                await gate.run(lambda: "never")
            assert gate.stats()["admitted"] == 1 and gate.stats()["waiting"] == 0
            # Both places in the queue are free again: two can wait, a third is refused.
            ran: list[str] = []

            async def wait_and_run() -> None:
                ran.append(await gate.run(lambda: "ran"))

            tg.start_soon(wait_and_run)
            tg.start_soon(wait_and_run)
            await _until(lambda: gate.stats()["waiting"] == 2)
            with pytest.raises(LoginBusy):
                await gate.run(lambda: "refused")
            release.set()
        assert ran == ["ran", "ran"] and _idle(gate)

    anyio.run(main)


def test_a_failed_check_and_a_cancelled_running_check_give_their_place_back_only_when_done() -> None:
    async def main() -> None:
        gate = LoginGate(1, 0)

        def boom() -> None:
            raise RuntimeError("check failed")

        with pytest.raises(RuntimeError):
            await gate.run(boom)
        assert _idle(gate)

        release, finished = threading.Event(), threading.Event()

        def slow() -> None:
            release.wait(10)
            finished.set()

        scope = anyio.CancelScope()

        async def cancelled_run() -> None:
            with scope:
                await gate.run(slow)

        async with anyio.create_task_group() as tg:
            tg.start_soon(cancelled_run)
            await _until(lambda: gate.stats()["active"] == 1)
            scope.cancel()
            await anyio.sleep(0.05)
            # The check is still running in its thread, so its place is still taken: no fifth hash.
            assert gate.stats()["active"] == 1 and not finished.is_set()
            with pytest.raises(LoginBusy):
                await gate.run(lambda: None)
            release.set()
        assert finished.is_set() and _idle(gate)

    anyio.run(main)


@pytest.mark.parametrize("hand_off_lands_first", [False, True])
def test_a_place_handed_to_a_waiter_that_is_cancelled_at_that_moment_is_not_lost(hand_off_lands_first: bool) -> None:
    async def main() -> None:
        gate = LoginGate(1, 1)
        with gate._lock:  # a running login, simulated
            gate._admitted, gate._active = 1, 1
        scope = anyio.CancelScope()
        done = anyio.Event()

        async def waiter() -> None:
            with scope:
                await gate.run(lambda: "ran")
            done.set()

        async with anyio.create_task_group() as tg:
            tg.start_soon(waiter)
            await _until(lambda: gate.stats()["waiting"] == 1)
            gate._release()  # the running login finishes: its place is handed to the waiter...
            if hand_off_lands_first:
                await asyncio.sleep(0)  # ...and the hand-off lands before the cancellation
            scope.cancel()  # ...while the waiter is being cancelled
            await done.wait()
        s = gate.stats()
        assert (s["active"], s["waiting"], s["admitted"]) == (0, 0, 1)  # only the simulated login is left

    anyio.run(main)


def test_admission_holds_under_many_threads_and_event_loops_at_once() -> None:
    gate = LoginGate(2, 3)
    running = peak = 0
    counter = threading.Lock()
    outcomes: list[str] = []

    def work() -> str:
        nonlocal running, peak
        with counter:
            running += 1
            peak = max(peak, running)
        time.sleep(0.001)
        with counter:
            running -= 1
        return "ran"

    def loop_thread() -> None:
        async def main() -> None:
            async def one() -> None:
                try:
                    outcomes.append(await gate.run(work))
                except LoginBusy:
                    outcomes.append("busy")

            async with anyio.create_task_group() as tg:
                for _ in range(25):
                    tg.start_soon(one)

        anyio.run(main)

    threads = [threading.Thread(target=loop_thread) for _ in range(8)]  # 8 event loops, 200 logins
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(outcomes) == 200 and outcomes.count("ran") >= 5
    assert gate.stats()["peak_admitted"] <= 5 and gate.stats()["peak_active"] <= 2 and peak <= 2
    assert outcomes.count("busy") == gate.stats()["refused"] and _idle(gate)


def test_the_gate_refuses_impossible_limits() -> None:
    for active, waiting in [(0, 64), (4, -1)]:
        with pytest.raises(ValueError):
            LoginGate(active, waiting)

