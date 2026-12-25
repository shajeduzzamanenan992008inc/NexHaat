"""Create the additive multi-address book table.

Revision ID: 20261224_01
Revises: 20261105_01
Create Date: 2026-12-24

Purely additive: creates ``customer_saved_addresses`` for the Smart Address
system. It never alters the legacy single ``addresses`` profile row or any
historical ``orders.address`` snapshot, so existing orders keep their original
delivery address.

Manual rollback (documented, not automatic):
1. Back up rows: ``COPY customer_saved_addresses TO STDOUT``.
2. ``DROP INDEX IF EXISTS ix_saved_addresses_user_default;``
3. ``DROP INDEX IF EXISTS ix_customer_saved_addresses_user_id;``
4. ``DROP TABLE IF EXISTS customer_saved_addresses;``
5. Re-run ``alembic upgrade 20261105_01``.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision = "20261224_01"
down_revision = "20261105_01"
branch_labels = None
depends_on = None


def upgrade():
    inspector = inspect(op.get_bind())
    if "customer_saved_addresses" in set(inspector.get_table_names()):
        return
    op.create_table(
        "customer_saved_addresses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=20), nullable=False, server_default="Home"),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("phone", sa.String(length=30), nullable=False),
        sa.Column("country", sa.String(length=80), nullable=False, server_default="Bangladesh"),
        sa.Column("division", sa.String(length=100), nullable=True),
        sa.Column("district", sa.String(length=100), nullable=True),
        sa.Column("upazila", sa.String(length=100), nullable=True),
        sa.Column("area", sa.String(length=200), nullable=True),
        sa.Column("address_line", sa.Text(), nullable=True),
        sa.Column("postal_code", sa.String(length=20), nullable=True),
        sa.Column("landmark", sa.String(length=200), nullable=True),
        sa.Column("delivery_instructions", sa.String(length=500), nullable=True),
        sa.Column("latitude", sa.Numeric(10, 7), nullable=True),
        sa.Column("longitude", sa.Numeric(10, 7), nullable=True),
        sa.Column("place_id", sa.String(length=255), nullable=True),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "label IN ('Home', 'Work', 'Other')", name="ck_saved_address_label_valid"
        ),
        sa.CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR (latitude IS NOT NULL AND longitude IS NOT NULL)",
            name="ck_saved_address_coords_paired",
        ),
        sa.CheckConstraint(
            "latitude IS NULL OR (latitude >= -90 AND latitude <= 90)",
            name="ck_saved_address_latitude_range",
        ),
        sa.CheckConstraint(
            "longitude IS NULL OR (longitude >= -180 AND longitude <= 180)",
            name="ck_saved_address_longitude_range",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_customer_saved_addresses_user_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_customer_saved_addresses"),
    )
    op.create_index("ix_customer_saved_addresses_user_id", "customer_saved_addresses", ["user_id"])
    op.create_index(
        "ix_saved_addresses_user_default", "customer_saved_addresses", ["user_id", "is_default"]
    )


def downgrade():
    raise RuntimeError(
        "Automatic downgrade of revision 20261224_01 is intentionally disabled so saved "
        "delivery addresses are never dropped silently. Back up customer_saved_addresses "
        "first, then drop its indexes and table and run `alembic upgrade 20261105_01`."
    )
