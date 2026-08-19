from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.coupon import DiscountType


class CouponCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=50)
    description: str | None = Field(default=None, max_length=500)
    discount_type: DiscountType
    discount_value: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    minimum_order_amount: Decimal = Field(
        default=Decimal("0.00"),
        ge=0,
        max_digits=12,
        decimal_places=2,
    )
    usage_limit: int | None = Field(default=None, gt=0)
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    is_active: bool = True

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        return value.strip().upper()

    @model_validator(mode="after")
    def validate_coupon(self) -> "CouponCreateRequest":
        if (
            self.discount_type == DiscountType.percentage
            and self.discount_value > 100
        ):
            raise ValueError(
                "Percentage discount cannot be greater than 100"
            )

        if (
            self.valid_from
            and self.valid_until
            and self.valid_from >= self.valid_until
        ):
            raise ValueError("valid_from must be before valid_until")

        return self


class CouponUpdateRequest(BaseModel):
    description: str | None = Field(default=None, max_length=500)
    discount_type: DiscountType | None = None
    discount_value: Decimal | None = Field(
        default=None,
        gt=0,
        max_digits=12,
        decimal_places=2,
    )
    minimum_order_amount: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=12,
        decimal_places=2,
    )
    usage_limit: int | None = Field(default=None, gt=0)
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def validate_coupon(self) -> "CouponUpdateRequest":
        if (
            self.discount_type == DiscountType.percentage
            and self.discount_value
            and self.discount_value > 100
        ):
            raise ValueError(
                "Percentage discount cannot be greater than 100"
            )

        if (
            self.valid_from
            and self.valid_until
            and self.valid_from >= self.valid_until
        ):
            raise ValueError("valid_from must be before valid_until")

        return self


class CouponResponse(BaseModel):
    id: int
    code: str
    description: str | None
    discount_type: DiscountType
    discount_value: Decimal
    minimum_order_amount: Decimal
    usage_limit: int | None
    used_count: int
    valid_from: datetime | None
    valid_until: datetime | None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CouponListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[CouponResponse]
