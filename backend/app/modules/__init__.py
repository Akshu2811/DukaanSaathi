"""Business-domain modules.

Each domain is a package here with its own models, schemas, service and router:
- Round 2 (Phase 1+): customers, ledger, reports
- Round 3: expenses, inventory, suppliers, insights

When a module adds ORM models, import them in alembic/env.py so autogenerate sees them.
"""
