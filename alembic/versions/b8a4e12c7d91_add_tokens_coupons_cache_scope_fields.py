"""add tokens coupons and scope fields

Revision ID: b8a4e12c7d91
Revises: 7543dfb8f533
Create Date: 2026-08-19 11:05:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b8a4e12c7d91"
down_revision: Union[str, Sequence[str], None] = "7543dfb8f533"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "coupons",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column(
            "discount_type",
            sa.Enum("percentage", "fixed", name="discount_type"),
            nullable=False,
        ),
        sa.Column("discount_value", sa.Numeric(12, 2), nullable=False),
        sa.Column(
            "minimum_order_amount",
            sa.Numeric(12, 2),
            server_default="0.00",
            nullable=False,
        ),
        sa.Column("usage_limit", sa.Integer(), nullable=True),
        sa.Column(
            "used_count",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.true(),
            nullable=False,
        ),
        sa.Column(
            "is_deleted",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_coupons_code"), "coupons", ["code"], unique=True)
    op.create_index(op.f("ix_coupons_id"), "coupons", ["id"], unique=False)
    op.create_index(
        op.f("ix_coupons_is_active"),
        "coupons",
        ["is_active"],
        unique=False,
    )
    op.create_index(
        op.f("ix_coupons_is_deleted"),
        "coupons",
        ["is_deleted"],
        unique=False,
    )

    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(length=255), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_refresh_tokens_id"),
        "refresh_tokens",
        ["id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_refresh_tokens_user_id"),
        "refresh_tokens",
        ["user_id"],
        unique=False,
    )

    op.add_column(
        "orders",
        sa.Column("coupon_id", sa.Integer(), nullable=True),
    )
    op.add_column(
        "orders",
        sa.Column(
            "discount_amount",
            sa.Numeric(12, 2),
            server_default="0.00",
            nullable=False,
        ),
    )
    op.add_column(
        "orders",
        sa.Column(
            "is_deleted",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )
    op.create_foreign_key(
        "fk_orders_coupon_id_coupons",
        "orders",
        "coupons",
        ["coupon_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        op.f("ix_orders_coupon_id"),
        "orders",
        ["coupon_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_orders_is_deleted"),
        "orders",
        ["is_deleted"],
        unique=False,
    )

    op.add_column(
        "payments",
        sa.Column(
            "is_deleted",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )
    op.create_index(
        op.f("ix_payments_is_deleted"),
        "payments",
        ["is_deleted"],
        unique=False,
    )

    op.add_column(
        "inventory",
        sa.Column(
            "is_deleted",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )
    op.create_index(
        op.f("ix_inventory_is_deleted"),
        "inventory",
        ["is_deleted"],
        unique=False,
    )

    op.add_column(
        "notifications",
        sa.Column(
            "is_deleted",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )
    op.create_index(
        op.f("ix_notifications_is_deleted"),
        "notifications",
        ["is_deleted"],
        unique=False,
    )

    op.add_column(
        "uploaded_files",
        sa.Column(
            "is_deleted",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )
    op.create_index(
        op.f("ix_uploaded_files_is_deleted"),
        "uploaded_files",
        ["is_deleted"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_uploaded_files_is_deleted"),
        table_name="uploaded_files",
    )
    op.drop_column("uploaded_files", "is_deleted")

    op.drop_index(
        op.f("ix_notifications_is_deleted"),
        table_name="notifications",
    )
    op.drop_column("notifications", "is_deleted")

    op.drop_index(
        op.f("ix_inventory_is_deleted"),
        table_name="inventory",
    )
    op.drop_column("inventory", "is_deleted")

    op.drop_index(
        op.f("ix_payments_is_deleted"),
        table_name="payments",
    )
    op.drop_column("payments", "is_deleted")

    op.drop_index(op.f("ix_orders_is_deleted"), table_name="orders")
    op.drop_index(op.f("ix_orders_coupon_id"), table_name="orders")
    op.drop_constraint(
        "fk_orders_coupon_id_coupons",
        "orders",
        type_="foreignkey",
    )
    op.drop_column("orders", "is_deleted")
    op.drop_column("orders", "discount_amount")
    op.drop_column("orders", "coupon_id")

    op.drop_index(
        op.f("ix_refresh_tokens_user_id"),
        table_name="refresh_tokens",
    )
    op.drop_index(
        op.f("ix_refresh_tokens_id"),
        table_name="refresh_tokens",
    )
    op.drop_table("refresh_tokens")

    op.drop_index(op.f("ix_coupons_is_deleted"), table_name="coupons")
    op.drop_index(op.f("ix_coupons_is_active"), table_name="coupons")
    op.drop_index(op.f("ix_coupons_id"), table_name="coupons")
    op.drop_index(op.f("ix_coupons_code"), table_name="coupons")
    op.drop_table("coupons")

    sa.Enum(name="discount_type").drop(op.get_bind(), checkfirst=True)
