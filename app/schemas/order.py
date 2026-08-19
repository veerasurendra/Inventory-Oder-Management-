from datetime import datetime
from decimal import Decimal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from app.models.order import OrderStatus


class OrderItemCreateRequest(BaseModel):
    product_id: int = Field(
        gt=0,
        examples=[1],
    )

    quantity: int = Field(
        gt=0,
        examples=[2],
    )


class OrderCreateRequest(BaseModel):
    items: list[OrderItemCreateRequest] = Field(
        min_length=1,
    )
    coupon_code: str | None = Field(
        default=None,
        min_length=2,
        max_length=50,
    )

    @model_validator(mode="after")
    def prevent_duplicate_products(
        self,
    ) -> "OrderCreateRequest":
        product_ids = [
            item.product_id
            for item in self.items
        ]

        if len(product_ids) != len(set(product_ids)):
            raise ValueError(
                "The same product cannot appear more than once "
                "in an order"
            )

        return self


class OrderProductResponse(BaseModel):
    id: int
    name: str
    sku: str
    product_image: str | None

    model_config = ConfigDict(
        from_attributes=True,
    )


class OrderItemResponse(BaseModel):
    id: int
    product_id: int
    quantity: int
    unit_price: Decimal
    subtotal: Decimal
    product: OrderProductResponse

    model_config = ConfigDict(
        from_attributes=True,
    )


class OrderCustomerResponse(BaseModel):
    id: int
    full_name: str
    email: str
    phone_number: str | None

    model_config = ConfigDict(
        from_attributes=True,
    )


class OrderResponse(BaseModel):
    id: int
    order_number: str
    customer_id: int
    coupon_id: int | None = None
    discount_amount: Decimal = Decimal("0.00")
    total_amount: Decimal
    status: OrderStatus
    order_date: datetime
    confirmed_at: datetime | None
    shipped_at: datetime | None
    delivered_at: datetime | None
    cancelled_at: datetime | None
    customer: OrderCustomerResponse
    items: list[OrderItemResponse]

    model_config = ConfigDict(
        from_attributes=True,
    )


class OrderListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[OrderResponse]
