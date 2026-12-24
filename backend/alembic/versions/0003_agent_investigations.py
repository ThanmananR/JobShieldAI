"""Persist investigations, agent execution monitoring, and evidence."""
from alembic import op
import sqlalchemy as sa

revision = "0003_agent_investigations"
down_revision = "0002_processing_status"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("verification_records", sa.Column("related_verification_id", sa.Integer(), sa.ForeignKey("verification_records.id", ondelete="SET NULL"), nullable=True))
    op.create_index("ix_verification_records_related_verification_id", "verification_records", ["related_verification_id"])
    op.create_table("investigations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("verification_id", sa.Integer(), sa.ForeignKey("verification_records.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="queued"),
        sa.Column("risk_score", sa.Integer(), nullable=True),
        sa.Column("risk_category", sa.String(length=32), nullable=False, server_default="insufficient_evidence"),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("evidence_coverage", sa.Float(), nullable=False, server_default="0"),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("recommendations", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_investigations_user_id", "investigations", ["user_id"])
    op.create_index("ix_investigations_verification_id", "investigations", ["verification_id"])
    op.create_index("ix_investigations_status", "investigations", ["status"])
    op.create_index("ix_investigation_user_created", "investigations", ["user_id", "created_at"])
    op.create_table("agent_executions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("investigation_id", sa.Integer(), sa.ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agent_name", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="queued"),
        sa.Column("stage", sa.String(length=100), nullable=False, server_default="Queued"),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True))
    op.create_index("ix_agent_executions_investigation_id", "agent_executions", ["investigation_id"])
    op.create_index("ix_agent_executions_status", "agent_executions", ["status"])
    op.create_index("ix_agent_execution_run_name", "agent_executions", ["investigation_id", "agent_name"], unique=True)
    op.create_table("investigation_evidence",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("investigation_id", sa.Integer(), sa.ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agent_name", sa.String(length=80), nullable=False),
        sa.Column("evidence_type", sa.String(length=32), nullable=False),
        sa.Column("statement", sa.Text(), nullable=False),
        sa.Column("source_title", sa.String(length=500), nullable=True),
        sa.Column("source_url", sa.String(length=2048), nullable=True),
        sa.Column("source_excerpt", sa.Text(), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("is_verified_fact", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index("ix_investigation_evidence_investigation_id", "investigation_evidence", ["investigation_id"])
    op.add_column("agent_findings", sa.Column("investigation_id", sa.Integer(), sa.ForeignKey("investigations.id", ondelete="CASCADE"), nullable=True))
    op.create_index("ix_agent_findings_investigation_id", "agent_findings", ["investigation_id"])


def downgrade() -> None:
    op.drop_index("ix_agent_findings_investigation_id", table_name="agent_findings")
    op.drop_column("agent_findings", "investigation_id")
    op.drop_table("investigation_evidence")
    op.drop_table("agent_executions")
    op.drop_table("investigations")
    op.drop_index("ix_verification_records_related_verification_id", table_name="verification_records")
    op.drop_column("verification_records", "related_verification_id")
