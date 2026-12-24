"""Create Phase 1 identity and submission tables."""
from alembic import op
import sqlalchemy as sa

revision = "0001_phase1_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_table("verification_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("input_type", sa.String(length=24), nullable=False),
        sa.Column("original_input", sa.Text(), nullable=False),
        sa.Column("extracted_content", sa.Text(), nullable=True),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index("ix_verification_records_user_id", "verification_records", ["user_id"])
    op.create_index("ix_verification_user_created", "verification_records", ["user_id", "created_at"])
    op.create_table("uploaded_files",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("verification_id", sa.Integer(), sa.ForeignKey("verification_records.id", ondelete="CASCADE"), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("stored_filename", sa.String(length=255), nullable=False),
        sa.Column("file_type", sa.String(length=100), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index("ix_uploaded_files_user_id", "uploaded_files", ["user_id"])
    op.create_index("ix_uploaded_files_verification_id", "uploaded_files", ["verification_id"])
    op.create_index("ix_uploaded_files_stored_filename", "uploaded_files", ["stored_filename"], unique=True)
    op.create_table("agent_findings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("verification_id", sa.Integer(), sa.ForeignKey("verification_records.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agent_name", sa.String(length=100), nullable=False),
        sa.Column("execution_status", sa.String(length=32), nullable=False),
        sa.Column("findings", sa.Text(), nullable=True),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index("ix_agent_findings_verification_id", "agent_findings", ["verification_id"])


def downgrade() -> None:
    op.drop_table("agent_findings")
    op.drop_table("uploaded_files")
    op.drop_table("verification_records")
    op.drop_table("users")
