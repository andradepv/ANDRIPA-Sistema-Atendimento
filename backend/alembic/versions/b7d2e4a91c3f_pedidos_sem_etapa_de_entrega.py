"""pedidos_sem_etapa_de_entrega

Pedidos deixam de ter a etapa "entregue": "Repassado à cozinha" já conclui a solicitação (ADR-0009).
Pedidos que ficaram parados em EM_ATENDIMENTO (já repassados à cozinha) passam a CONCLUIDA,
com o horário da última atualização como horário de conclusão. O valor EM_ATENDIMENTO continua
aceito pelo banco para não invalidar o histórico.

Revision ID: b7d2e4a91c3f
Revises: 664b5c74a493
Create Date: 2026-12-07 12:00:00.000000
"""

from __future__ import annotations

from alembic import op

revision = "b7d2e4a91c3f"
down_revision = "664b5c74a493"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE service_requests
           SET status = 'CONCLUIDA',
               completed_at = COALESCE(completed_at, updated_at),
               version = version + 1
         WHERE type = 'NOVO_PEDIDO'
           AND status = 'EM_ATENDIMENTO'
        """
    )


def downgrade() -> None:
    # Irreversível de propósito: depois da migração não há como saber quais pedidos estavam
    # "na cozinha". Voltar o código não exige voltar os dados (CONCLUIDA continua válido).
    pass
