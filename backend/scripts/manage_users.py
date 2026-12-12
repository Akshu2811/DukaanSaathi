"""Create and manage shop owners (Round 3, Module 4). Shops and owners are created only here.

Passwords are typed at a hidden prompt (twice): that is the default and the way to use it
interactively. --password-stdin reads one line from standard input instead; it is meant for
PIPING a password from another program or a secrets manager. It does not hide what you type: if
you use it at an interactive terminal, the password is shown on screen as you type it. Passwords
are never accepted as a command-line argument (that would leave them in the shell history and the
process list), never printed and never stored in plain text.

create-shop refuses a shop name that already exists (ignoring case and spacing), so running it
twice does not make a second shop; --allow-duplicate-name overrides that when two shops really
share a name. The shop and its owner are saved together or not at all.

    cd backend
    .\\.venv\\Scripts\\python.exe scripts\\manage_users.py create-owner --shop-id 1 --username ramesh
    .\\.venv\\Scripts\\python.exe scripts\\manage_users.py create-shop --shop-name "Lakshmi Stores" --username lakshmi
    .\\.venv\\Scripts\\python.exe scripts\\manage_users.py create-shop --shop-name "Lakshmi Stores" --username lakshmi2 --allow-duplicate-name
    .\\.venv\\Scripts\\python.exe scripts\\manage_users.py reset-password --username ramesh
    .\\.venv\\Scripts\\python.exe scripts\\manage_users.py deactivate --username ramesh
    .\\.venv\\Scripts\\python.exe scripts\\manage_users.py activate --username ramesh
    .\\.venv\\Scripts\\python.exe scripts\\manage_users.py list

In Docker: docker compose exec backend python scripts/manage_users.py create-owner --shop-id 1 --username ramesh

Uses DATABASE_URL from the environment or .env, like the app. Run `alembic upgrade head` first.
"""

import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import inspect, select  # noqa: E402

from app.core.clock import utc_now  # noqa: E402
from app.core.config import Settings, get_settings  # noqa: E402
from app.core.db import create_db_engine, create_session_factory  # noqa: E402
from app.core.errors import DomainError  # noqa: E402
from app.modules.auth import service  # noqa: E402
from app.modules.auth.models import User  # noqa: E402
from app.modules.shops.models import Shop  # noqa: E402


STDIN_HELP = ("Read the password from standard input (for piping only: typed at a terminal it is NOT "
              "hidden). Without it, a hidden prompt asks twice.")


def _read_password(from_stdin: bool) -> str:
    if from_stdin:
        if sys.stdin.isatty():
            print("Warning: --password-stdin does not hide typing; it is meant for piping. "
                  "Leave it out to get a hidden prompt.", file=sys.stderr)
        return sys.stdin.readline().rstrip("\r\n")
    first = getpass.getpass("New password (hidden): ")
    second = getpass.getpass("Type it again: ")
    if first != second:
        raise SystemExit("The two passwords differ. Nothing was changed.")
    return first


def run(argv: list[str], settings: Settings | None = None) -> int:
    parser = argparse.ArgumentParser(description="Manage DukaanSaathi shop owners.")
    commands = parser.add_subparsers(dest="command", required=True)
    owner = commands.add_parser("create-owner", help="Add an owner to an existing shop (for example shop 1).")
    owner.add_argument("--shop-id", type=int, required=True)
    owner.add_argument("--username", required=True)
    owner.add_argument("--password-stdin", action="store_true", help=STDIN_HELP)
    shop = commands.add_parser("create-shop", help="Create a new shop and its owner.")
    shop.add_argument("--shop-name", required=True)
    shop.add_argument("--username", required=True)
    shop.add_argument("--allow-duplicate-name", action="store_true",
                      help="Create the shop even if another shop already has this name.")
    shop.add_argument("--password-stdin", action="store_true", help=STDIN_HELP)
    reset = commands.add_parser("reset-password", help="Set a new password and sign the user out everywhere.")
    reset.add_argument("--username", required=True)
    reset.add_argument("--password-stdin", action="store_true", help=STDIN_HELP)
    for name, help_text in (("deactivate", "Block sign-in and end every session."), ("activate", "Allow sign-in again.")):
        commands.add_parser(name, help=help_text).add_argument("--username", required=True)
    commands.add_parser("list", help="List users (never passwords or hashes).")
    args = parser.parse_args(argv)

    settings = settings or get_settings()
    engine = create_db_engine(settings.database_url)
    try:
        if not inspect(engine).has_table("users"):
            print("The database has no users table. Run `alembic upgrade head` first.", file=sys.stderr)
            return 2
        factory = create_session_factory(engine)
        with factory() as db:
            now = utc_now()
            n = settings.auth_scrypt_n
            if args.command == "create-owner":
                user = service.create_user(db, shop_id=args.shop_id, username=args.username,
                                           password=_read_password(args.password_stdin), now=now, scrypt_n=n)
                print(f"Created owner '{user.username}' for shop {user.shop_id}.")
            elif args.command == "create-shop":
                new_shop, user = service.create_shop_with_owner(
                    db, shop_name=args.shop_name, username=args.username,
                    password=_read_password(args.password_stdin), now=now, scrypt_n=n,
                    allow_duplicate_name=args.allow_duplicate_name)
                print(f"Created shop {new_shop.id} ('{new_shop.name}') with owner '{user.username}'.")
            elif args.command == "reset-password":
                user = service.reset_password(db, username=args.username,
                                              password=_read_password(args.password_stdin), now=now, scrypt_n=n)
                print(f"Password changed for '{user.username}'; their sessions were ended.")
            elif args.command in ("deactivate", "activate"):
                user = service.set_active(db, username=args.username, active=args.command == "activate", now=now)
                print(f"'{user.username}' is now {'active' if user.is_active else 'deactivated'}.")
            else:
                for user, shop_name in db.execute(
                    select(User, Shop.name).join(Shop, Shop.id == User.shop_id).order_by(User.id)
                ):
                    state = "active" if user.is_active else "deactivated"
                    print(f"{user.id}\t{user.username}\tshop {user.shop_id} ({shop_name})\t{state}")
    except DomainError as exc:
        print(f"{exc.code}: {exc.message} Nothing was changed.", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1:]))
