"""Support HMAC-bound TextBee registration and phone-change OTP challenges."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0015_textbee_phone_otp"
down_revision = "0014_cargo_csv_provenance"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "registration_otps",
        sa.Column("purpose", sa.String(length=30), server_default="registration", nullable=False),
    )
    op.alter_column("registration_otps", "purpose", server_default=None)
    op.add_column(
        "registration_otps",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("app_users.id", ondelete="CASCADE"),
            nullable=True,
        ),
    )
    op.add_column(
        "registration_otps",
        sa.Column("organization_id", postgresql.UUID(as_uuid=False), nullable=True),
    )
    op.add_column(
        "registration_otps",
        sa.Column("verifier_version", sa.Integer(), server_default="1", nullable=False),
    )
    op.alter_column("registration_otps", "verifier_version", server_default=None)
    op.add_column(
        "registration_otps",
        sa.Column("sms_batch_id", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "registration_otps",
        sa.Column("delivery_status", sa.String(length=24), server_default="pending", nullable=False),
    )
    op.alter_column("registration_otps", "delivery_status", server_default=None)
    op.create_index("ix_registration_otps_user_id", "registration_otps", ["user_id"])
    op.create_index(
        "ix_registration_otps_organization_id",
        "registration_otps",
        ["organization_id"],
    )
    op.create_index(
        "ix_registration_otps_purpose_phone_created",
        "registration_otps",
        ["purpose", "phone", "created_at"],
    )
    op.create_index(
        "ix_registration_otps_user_purpose_created",
        "registration_otps",
        ["user_id", "purpose", "created_at"],
    )


def downgrade():
    op.drop_index("ix_registration_otps_user_purpose_created", table_name="registration_otps")
    op.drop_index("ix_registration_otps_purpose_phone_created", table_name="registration_otps")
    op.drop_index("ix_registration_otps_organization_id", table_name="registration_otps")
    op.drop_index("ix_registration_otps_user_id", table_name="registration_otps")
    op.drop_column("registration_otps", "delivery_status")
    op.drop_column("registration_otps", "sms_batch_id")
    op.drop_column("registration_otps", "verifier_version")
    op.drop_column("registration_otps", "organization_id")
    op.drop_column("registration_otps", "user_id")
    op.drop_column("registration_otps", "purpose")
