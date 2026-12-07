"""intervalo_entre_pedidos

Guarda, por aparelho (token do cliente), o horário do último pedido aceito. É a base do intervalo
mínimo entre pedidos do mesmo aparelho (ADR-0009).

Revision ID: e3a8f6c05d1b
Revises: b7d2e4a91c3f
Create Date: 2026-12-07 12:05:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "e3a8f6c05d1b"
down_revision = "b7d2e4a91c3f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("customer_tokens", sa.Column("last_order_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("customer_tokens", "last_order_at")
