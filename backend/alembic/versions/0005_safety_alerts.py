"""Persist actionable high and critical risk alerts."""
from alembic import op
import sqlalchemy as sa

revision = "0005_safety_alerts"
down_revision = "0004_career_assessments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("safety_alerts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("investigation_id", sa.Integer(), sa.ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("severity", sa.String(24), nullable=False), sa.Column("title", sa.String(200), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True), sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_safety_alerts_user_id", "safety_alerts", ["user_id"])
    op.create_index("ix_safety_alerts_investigation_id", "safety_alerts", ["investigation_id"])
    op.create_index("ix_safety_alert_user_created", "safety_alerts", ["user_id", "created_at"])
    op.create_index("uq_safety_alert_investigation", "safety_alerts", ["investigation_id"], unique=True)
    op.execute("""INSERT INTO safety_alerts (user_id, investigation_id, severity, title, explanation)
        SELECT i.user_id, i.id, i.risk_category, 'High risk recruitment investigation',
               COALESCE(i.summary, 'This investigation returned a high or critical risk assessment.')
        FROM investigations i WHERE i.status IN ('completed', 'partial')
          AND i.risk_category IN ('high_risk', 'critical_risk')""")


def downgrade() -> None:
    op.drop_index("uq_safety_alert_investigation", table_name="safety_alerts")
    op.drop_index("ix_safety_alert_user_created", table_name="safety_alerts")
    op.drop_index("ix_safety_alerts_investigation_id", table_name="safety_alerts")
    op.drop_index("ix_safety_alerts_user_id", table_name="safety_alerts")
    op.drop_table("safety_alerts")
