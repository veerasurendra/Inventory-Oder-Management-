from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)

from app.models.category import CategoryStatus
from app.models.product import ProductStatus


class ProductCreateRequest(BaseModel):
    name: str = Field(
        min_length=2,
        max_length=150,
        examples=["Dell Laptop"],
    )

    description: str | None = Field(
        default=None,
        max_length=3000,
    )

    category_id: int = Field(
        gt=0,
        examples=[1],
    )

    price: Decimal = Field(
        ge=0,
        max_digits=12,
        decimal_places=2,
        examples=[59999.99],
    )

    sku: str = Field(
        min_length=2,
        max_length=100,
        examples=["LAP-DELL-001"],
    )

    stock_quantity: int = Field(
        default=0,
        ge=0,
        examples=[25],
    )

    status: ProductStatus = ProductStatus.active

    product_image: str | None = Field(
        default=None,
        max_length=500,
        examples=["https://example.com/images/dell-laptop.jpg"],
    )

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        return " ".join(value.strip().split())

    @field_validator("sku")
    @classmethod
    def normalize_sku(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("description", "product_image")
    @classmethod
    def clean_optional_text(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        cleaned_value = value.strip()

        return cleaned_value or None


class ProductUpdateRequest(BaseModel):
    name: str | None = Field(
        default=None,
        min_length=2,
        max_length=150,
    )

    description: str | None = Field(
        default=None,
        max_length=3000,
    )

    category_id: int | None = Field(
        default=None,
        gt=0,
    )

    price: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=12,
        decimal_places=2,
    )

    sku: str | None = Field(
        default=None,
        min_length=2,
        max_length=100,
    )

    stock_quantity: int | None = Field(
        default=None,
        ge=0,
    )

    status: ProductStatus | None = None

    product_image: str | None = Field(
        default=None,
        max_length=500,
    )

    @field_validator("name")
    @classmethod
    def clean_name(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        return " ".join(value.strip().split())

    @field_validator("sku")
    @classmethod
    def normalize_sku(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        return value.strip().upper()

    @field_validator("description", "product_image")
    @classmethod
    def clean_optional_text(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        cleaned_value = value.strip()

        return cleaned_value or None


class ProductCategoryResponse(BaseModel):
    id: int
    name: str
    status: CategoryStatus

    model_config = ConfigDict(
        from_attributes=True,
    )


class ProductResponse(BaseModel):
    id: int
    name: str
    description: str | None
    category_id: int
    price: Decimal
    sku: str
    stock_quantity: int
    status: ProductStatus
    product_image: str | None
    created_at: datetime
    updated_at: datetime
    category: ProductCategoryResponse

    model_config = ConfigDict(
        from_attributes=True,
    )


class ProductListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[ProductResponse]

    