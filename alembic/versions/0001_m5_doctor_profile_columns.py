"""Add nullable doctor profile columns for M5.

This revision supports both fresh databases and unversioned M4 databases:
- Fresh database: creates the full M5 ``doctors`` table.
- Existing M4 database: adds the six nullable profile columns in place.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_m5_doctor_profiles"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PROFILE_COLUMNS: tuple[tuple[str, sa.types.TypeEngine], ...] = (
    ("clinic_address", sa.String(length=255)),
    ("clinic_phone", sa.String(length=32)),
    ("clinic_email", sa.String(length=255)),
    ("clinic_website", sa.String(length=255)),
    ("biography", sa.Text()),
    ("languages", sa.String(length=255)),
)


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "doctors" not in inspector.get_table_names():
        op.create_table(
            "doctors",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("full_name", sa.String(length=255), nullable=False),
            sa.Column("specialization", sa.String(length=150), nullable=False),
            sa.Column("clinic_name", sa.String(length=255), nullable=False),
            sa.Column("city", sa.String(length=120), nullable=False),
            sa.Column(
                "consultation_fee",
                sa.Numeric(precision=10, scale=2),
                nullable=False,
            ),
            sa.Column("years_of_experience", sa.Integer(), nullable=False),
            *[
                sa.Column(column_name, column_type, nullable=True)
                for column_name, column_type in PROFILE_COLUMNS
            ],
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.PrimaryKeyConstraint("id", name="pk_doctors"),
        )
        return

    existing_columns = {
        column["name"] for column in inspector.get_columns("doctors")
    }
    for column_name, column_type in PROFILE_COLUMNS:
        if column_name not in existing_columns:
            op.add_column(
                "doctors",
                sa.Column(column_name, column_type, nullable=True),
            )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "doctors" not in inspector.get_table_names():
        return

    existing_columns = {
        column["name"] for column in inspector.get_columns("doctors")
    }
    for column_name, _ in reversed(PROFILE_COLUMNS):
        if column_name in existing_columns:
            op.drop_column("doctors", column_name)
