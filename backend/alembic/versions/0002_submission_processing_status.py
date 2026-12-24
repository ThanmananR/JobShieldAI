"""Add explicit processing state and future agent risk level."""
from alembic import op
import sqlalchemy as sa

revision = "0002_processing_status"
down_revision = "0001_phase1_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("verification_records", sa.Column("processing_status", sa.String(length=32), server_default="stored", nullable=False))
    op.add_column("agent_findings", sa.Column("risk_level", sa.String(length=24), nullable=True))


def downgrade() -> None:
    op.drop_column("agent_findings", "risk_level")
    op.drop_column("verification_records", "processing_status")
