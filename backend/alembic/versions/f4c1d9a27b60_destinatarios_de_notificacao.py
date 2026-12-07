"""destinatarios de notificacao por mesa
Revision ID: f4c1d9a27b60
Revises: e3a8f6c05d1b
Create Date: 2026-12-07 07:00:00
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "f4c1d9a27b60"
down_revision = "e3a8f6c05d1b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Mesas existentes ficam em TODOS: o comportamento de hoje (todos os atendentes recebem).
    op.add_column("tables", sa.Column(
        "notify_mode",
        sa.Enum("TODOS", "ATENDENTE", "NENHUM", name="table_notify_mode", native_enum=False,
                create_constraint=True, length=32),
        nullable=False, server_default="TODOS",
    ))
    op.add_column("tables", sa.Column("notify_attendant_id", sa.UUID(), nullable=True))
    op.create_foreign_key(op.f("fk_tables_notify_attendant_id_users"), "tables", "users",
                          ["notify_attendant_id"], ["id"])
    op.create_check_constraint(op.f("ck_tables_notify_attendant_required"), "tables",
                               "notify_mode <> 'ATENDENTE' OR notify_attendant_id IS NOT NULL")


def downgrade() -> None:
    op.drop_constraint(op.f("ck_tables_notify_attendant_required"), "tables", type_="check")
    op.drop_constraint(op.f("fk_tables_notify_attendant_id_users"), "tables", type_="foreignkey")
    op.drop_column("tables", "notify_attendant_id")
    op.drop_column("tables", "notify_mode")
