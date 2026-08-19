from datetime import datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from app.models.product import ProductStatus


class InventoryCreateRequest(BaseModel):
    product_id: int = Field(
        gt=0,
        examples=[1],
    )

    current_stock: int = Field(
        default=0,
        ge=0,
        examples=[50],
    )

    minimum_stock_level: int = Field(
        default=5,
        ge=0,
        examples=[10],
    )

    maximum_stock_level: int = Field(
        default=100,
        gt=0,
        examples=[200],
    )

    @model_validator(mode="after")
    def validate_stock_levels(
        self,
    ) -> "InventoryCreateRequest":
        if self.maximum_stock_level < self.minimum_stock_level:
            raise ValueError(
                "Maximum stock level must be greater than or "
                "equal to minimum stock level"
            )

        if self.current_stock > self.maximum_stock_level:
            raise ValueError(
                "Current stock cannot be greater than "
                "maximum stock level"
            )

        return self


class InventoryUpdateRequest(BaseModel):
    current_stock: int | None = Field(
        default=None,
        ge=0,
    )

    minimum_stock_level: int | None = Field(
        default=None,
        ge=0,
    )

    maximum_stock_level: int | None = Field(
        default=None,
        gt=0,
    )


class StockChangeRequest(BaseModel):
    quantity: int = Field(
        gt=0,
        examples=[10],
    )


class InventoryProductResponse(BaseModel):
    id: int
    name: str
    sku: str
    status: ProductStatus
    product_image: str | None

    model_config = ConfigDict(
        from_attributes=True,
    )


class InventoryResponse(BaseModel):
    id: int
    product_id: int
    current_stock: int
    minimum_stock_level: int
    maximum_stock_level: int
    last_updated_at: datetime
    is_low_stock: bool = False
    product: InventoryProductResponse

    model_config = ConfigDict(
        from_attributes=True,
    )

class InventoryListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[InventoryResponse]