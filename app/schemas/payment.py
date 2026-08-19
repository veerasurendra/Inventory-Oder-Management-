from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.order import OrderStatus
from app.models.payment import PaymentMethod, PaymentStatus


class PaymentCreateRequest(BaseModel):
    order_id: int = Field(
        gt=0,
        examples=[1],
    )

    payment_method: PaymentMethod = Field(
        examples=[PaymentMethod.upi],
    )

    simulate_failure: bool = Field(
        default=False,
        description=(
            "Use true only for testing a failed online payment"
        ),
    )


class PaymentOrderResponse(BaseModel):
    id: int
    order_number: str
    customer_id: int
    total_amount: Decimal
    status: OrderStatus

    model_config = ConfigDict(
        from_attributes=True,
    )


class PaymentResponse(BaseModel):
    id: int
    order_id: int
    amount: Decimal
    payment_method: PaymentMethod
    status: PaymentStatus
    payment_date: datetime
    paid_at: datetime | None
    refunded_at: datetime | None
    order: PaymentOrderResponse

    model_config = ConfigDict(
        from_attributes=True,
    )