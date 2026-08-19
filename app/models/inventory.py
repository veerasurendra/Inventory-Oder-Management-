from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.product import Product


class Inventory(Base):
    __tablename__ = "inventory"

    __table_args__ = (
        CheckConstraint(
            "current_stock >= 0",
            name="ck_inventory_current_stock_non_negative",
        ),
        CheckConstraint(
            "minimum_stock_level >= 0",
            name="ck_inventory_minimum_stock_non_negative",
        ),
        CheckConstraint(
            "maximum_stock_level > 0",
            name="ck_inventory_maximum_stock_positive",
        ),
        CheckConstraint(
            "maximum_stock_level >= minimum_stock_level",
            name="ck_inventory_maximum_greater_than_minimum",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
        index=True,
    )

    product_id: Mapped[int] = mapped_column(
        ForeignKey(
            "products.id",
            ondelete="CASCADE",
        ),
        unique=True,
        index=True,
        nullable=False,
    )

    current_stock: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    minimum_stock_level: Mapped[int] = mapped_column(
        Integer,
        default=5,
        nullable=False,
    )

    maximum_stock_level: Mapped[int] = mapped_column(
        Integer,
        default=100,
        nullable=False,
    )

    last_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    is_deleted: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
        index=True,
    )

    product: Mapped["Product"] = relationship(
        back_populates="inventory",
    )
