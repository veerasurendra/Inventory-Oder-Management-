from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.dependencies.auth import get_current_user, require_roles
from app.models.auth import User, UserRole
from app.models.order import Order, OrderStatus
from app.models.payment import (
    Payment,
    PaymentMethod,
    PaymentStatus,
)
from app.schemas.payment import (
    PaymentCreateRequest,
    PaymentResponse,
)
from app.schemas.auth import MessageResponse
from fastapi import BackgroundTasks

from app.models.notification import NotificationType
from app.service.notification import create_notification
from app.service.cache import delete_pattern
from app.service.email import send_email

router = APIRouter(
    prefix="/payments",
    tags=["Payments"],
)


refund_roles = require_roles(
    UserRole.admin,
    UserRole.staff,
)


def get_payment_statement():
    return select(Payment).options(
        selectinload(Payment.order)
    )


def get_accessible_payment(
    payment_id: int,
    current_user: User,
    db: Session,
) -> Payment:
    statement = get_payment_statement().where(
        Payment.id == payment_id,
        Payment.is_deleted.is_(False),
    )

    if current_user.role == UserRole.customer:
        statement = statement.join(
            Payment.order
        ).where(
            Order.customer_id == current_user.id
        )

    payment = db.scalar(statement)

    if payment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Payment not found",
        )

    return payment


@router.post(
    "",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_payment(
    data: PaymentCreateRequest,
    background_tasks: BackgroundTasks,
    current_customer: User = Depends(
        require_roles(UserRole.customer)
    ),
    db: Session = Depends(get_db),
) -> Payment:
    order = db.scalar(
        select(Order)
        .where(
            Order.id == data.order_id,
            Order.customer_id == current_customer.id,
        )
        .with_for_update()
    )

    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found",
        )

    if order.status in {
        OrderStatus.cancelled,
        OrderStatus.delivered,
    }:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Payment cannot be created for an order with "
                f"status '{order.status.value}'"
            ),
        )

    existing_payment = db.scalar(
        select(Payment)
        .where(
            Payment.order_id == order.id,
            Payment.is_deleted.is_(False),
        )
        .with_for_update()
    )

    if existing_payment and existing_payment.status in {
        PaymentStatus.paid,
        PaymentStatus.pending,
        PaymentStatus.refunded,
    }:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"This order already has a payment with status "
                f"'{existing_payment.status.value}'"
            ),
        )

    current_time = datetime.now(timezone.utc)

    if data.payment_method == PaymentMethod.cash_on_delivery:
        payment_status = PaymentStatus.pending
        paid_at = None

    elif data.simulate_failure:
        payment_status = PaymentStatus.failed
        paid_at = None

    else:
        payment_status = PaymentStatus.paid
        paid_at = current_time

    if existing_payment:
        existing_payment.amount = order.total_amount
        existing_payment.payment_method = data.payment_method
        existing_payment.status = payment_status
        existing_payment.payment_date = current_time
        existing_payment.paid_at = paid_at
        existing_payment.refunded_at = None

        payment = existing_payment

    else:
        payment = Payment(
            order_id=order.id,
            amount=order.total_amount,
            payment_method=data.payment_method,
            status=payment_status,
            paid_at=paid_at,
        )

        db.add(payment)

    db.commit()
    delete_pattern("dashboard:*")

    if payment.status == PaymentStatus.paid:
        background_tasks.add_task(
            create_notification,
            current_customer.id,
            NotificationType.payment_completed,
            "Payment completed",
            (
                f"Payment of {payment.amount} for order "
                f"{order.order_number} was completed successfully."
            ),
            order.id,
            None,
        )
        background_tasks.add_task(
            send_email,
            current_customer.email,
            "Payment completed",
            (
                f"Payment of {payment.amount} for order "
                f"{order.order_number} was completed successfully."
            ),
        )

    saved_payment = db.scalar(
        get_payment_statement().where(
            Payment.id == payment.id
        )
    )

    if saved_payment is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Payment could not be created",
        )

    return saved_payment


@router.get(
    "/{payment_id}",
    response_model=PaymentResponse,
)
def get_payment(
    payment_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Payment:
    return get_accessible_payment(
        payment_id=payment_id,
        current_user=current_user,
        db=db,
    )


@router.delete(
    "/{payment_id}",
    response_model=MessageResponse,
)
def delete_payment(
    payment_id: int,
    current_user: User = Depends(refund_roles),
    db: Session = Depends(get_db),
) -> MessageResponse:
    payment = db.scalar(
        select(Payment).where(
            Payment.id == payment_id,
            Payment.is_deleted.is_(False),
        )
    )

    if payment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Payment not found",
        )

    if payment.status not in {
        PaymentStatus.failed,
        PaymentStatus.refunded,
    }:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Only failed or refunded payments can be "
                "soft deleted"
            ),
        )

    payment.is_deleted = True
    db.commit()
    delete_pattern("dashboard:*")

    return MessageResponse(
        message="Payment deleted successfully"
    )


@router.post(
    "/{payment_id}/refund",
    response_model=PaymentResponse,
)
def refund_payment(
    payment_id: int,
    current_user: User = Depends(refund_roles),
    db: Session = Depends(get_db),
) -> Payment:
    payment = db.scalar(
        select(Payment)
        .where(
            Payment.id == payment_id,
            Payment.is_deleted.is_(False),
        )
        .with_for_update()
    )

    if payment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Payment not found",
        )

    if payment.status != PaymentStatus.paid:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Only a paid payment can be refunded. "
                f"Current status: {payment.status.value}"
            ),
        )

    payment.status = PaymentStatus.refunded
    payment.refunded_at = datetime.now(timezone.utc)

    db.commit()
    delete_pattern("dashboard:*")

    return get_accessible_payment(
        payment_id=payment_id,
        current_user=current_user,
        db=db,
    )
