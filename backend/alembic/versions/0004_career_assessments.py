"""Persist user scoped resume and career assessments."""
from alembic import op
import sqlalchemy as sa

revision = "0004_career_assessments"
down_revision = "0003_agent_investigations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("career_assessments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("resume_verification_id", sa.Integer(), sa.ForeignKey("verification_records.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role_title", sa.String(200), nullable=False, server_default="Target role"),
        sa.Column("assessment", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index("ix_career_assessments_user_id", "career_assessments", ["user_id"])
    op.create_index("ix_career_assessments_resume_verification_id", "career_assessments", ["resume_verification_id"])
    op.create_index("ix_career_assessment_user_created", "career_assessments", ["user_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_career_assessment_user_created", table_name="career_assessments")
    op.drop_index("ix_career_assessments_resume_verification_id", table_name="career_assessments")
    op.drop_index("ix_career_assessments_user_id", table_name="career_assessments")
    op.drop_table("career_assessments")
