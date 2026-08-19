from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends
from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.dependencies.auth import require_roles
from app.models.auth import User, UserRole
from app.models.category import Category
from app.models.inventory import Inventory
from app.models.order import Order, OrderStatus
from app.models.payment import Payment, PaymentStatus
from app.models.product import Product
from app.schemas.dashboard import (
    AdminDashboardResponse,
    CustomerDashboardResponse,
    StaffDashboardResponse,
)
from app.service.cache import get_json, set_json


router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard"],
)


@router.get(
    "/admin",
    response_model=AdminDashboardResponse,
)
def get_admin_dashboard(
    current_admin: User = Depends(
        require_roles(UserRole.admin)
    ),
    db: Session = Depends(get_db),
) -> AdminDashboardResponse:
    cache_key = "dashboard:admin"
    cached_response = get_json(cache_key)

    if cached_response is not None:
        return cached_response

    total_customers = db.scalar(
        select(func.count(User.id)).where(
            User.role == UserRole.customer,
            User.is_deleted.is_(False),
        )
    ) or 0

    total_staff = db.scalar(
        select(func.count(User.id)).where(
            User.role == UserRole.staff,
            User.is_deleted.is_(False),
        )
    ) or 0

    total_products = db.scalar(
        select(func.count(Product.id)).where(
            Product.is_deleted.is_(False)
        )
    ) or 0

    total_categories = db.scalar(
        select(func.count(Category.id)).where(
            Category.is_deleted.is_(False)
        )
    ) or 0

    total_orders = db.scalar(
        select(func.count(Order.id)).where(
            Order.is_deleted.is_(False)
        )
    ) or 0

    pending_orders = db.scalar(
        select(func.count(Order.id)).where(
            Order.status == OrderStatus.pending,
            Order.is_deleted.is_(False),
        )
    ) or 0

    completed_orders = db.scalar(
        select(func.count(Order.id)).where(
            Order.status == OrderStatus.delivered,
            Order.is_deleted.is_(False),
        )
    ) or 0

    cancelled_orders = db.scalar(
        select(func.count(Order.id)).where(
            Order.status == OrderStatus.cancelled,
            Order.is_deleted.is_(False),
        )
    ) or 0

    low_stock_products = db.scalar(
        select(func.count(Inventory.id))
        .join(Inventory.product)
        .where(
            Inventory.current_stock
            <= Inventory.minimum_stock_level,
            Inventory.is_deleted.is_(False),
            Product.is_deleted.is_(False),
        )
    ) or 0

    total_revenue = db.scalar(
        select(
            func.coalesce(
                func.sum(Payment.amount),
                Decimal("0.00"),
            )
        ).where(
            Payment.status == PaymentStatus.paid,
            Payment.is_deleted.is_(False),
        )
    )

    response = AdminDashboardResponse(
        total_customers=total_customers,
        total_staff=total_staff,
        total_products=total_products,
        total_categories=total_categories,
        total_orders=total_orders,
        pending_orders=pending_orders,
        completed_orders=completed_orders,
        cancelled_orders=cancelled_orders,
        low_stock_products=low_stock_products,
        total_revenue=Decimal(total_revenue or 0),
    )
    set_json(cache_key, jsonable_encoder(response))

    return response


@router.get(
    "/staff",
    response_model=StaffDashboardResponse,
)
def get_staff_dashboard(
    current_staff: User = Depends(
        require_roles(
            UserRole.admin,
            UserRole.staff,
        )
    ),
    db: Session = Depends(get_db),
) -> StaffDashboardResponse:
    cache_key = "dashboard:staff"
    cached_response = get_json(cache_key)

    if cached_response is not None:
        return cached_response

    total_products = db.scalar(
        select(func.count(Product.id)).where(
            Product.is_deleted.is_(False)
        )
    ) or 0

    low_stock_products = db.scalar(
        select(func.count(Inventory.id))
        .join(Inventory.product)
        .where(
            Inventory.current_stock
            <= Inventory.minimum_stock_level,
            Inventory.is_deleted.is_(False),
            Product.is_deleted.is_(False),
        )
    ) or 0

    todays_orders = db.scalar(
        select(func.count(Order.id)).where(
            func.date(Order.order_date) == date.today(),
            Order.is_deleted.is_(False),
        )
    ) or 0

    pending_orders = db.scalar(
        select(func.count(Order.id)).where(
            Order.status == OrderStatus.pending,
            Order.is_deleted.is_(False),
        )
    ) or 0

    completed_orders = db.scalar(
        select(func.count(Order.id)).where(
            Order.status == OrderStatus.delivered,
            Order.is_deleted.is_(False),
        )
    ) or 0

    response = StaffDashboardResponse(
        total_products=total_products,
        low_stock_products=low_stock_products,
        todays_orders=todays_orders,
        pending_orders=pending_orders,
        completed_orders=completed_orders,
    )
    set_json(cache_key, jsonable_encoder(response))

    return response


@router.get(
    "/customer",
    response_model=CustomerDashboardResponse,
)
def get_customer_dashboard(
    current_customer: User = Depends(
        require_roles(UserRole.customer)
    ),
    db: Session = Depends(get_db),
) -> CustomerDashboardResponse:
    cache_key = f"dashboard:customer:{current_customer.id}"
    cached_response = get_json(cache_key)

    if cached_response is not None:
        return cached_response

    customer_condition = (
        Order.customer_id == current_customer.id
    )

    total_orders = db.scalar(
        select(func.count(Order.id)).where(
            customer_condition,
            Order.is_deleted.is_(False),
        )
    ) or 0

    pending_orders = db.scalar(
        select(func.count(Order.id)).where(
            customer_condition,
            Order.status == OrderStatus.pending,
            Order.is_deleted.is_(False),
        )
    ) or 0

    completed_orders = db.scalar(
        select(func.count(Order.id)).where(
            customer_condition,
            Order.status == OrderStatus.delivered,
            Order.is_deleted.is_(False),
        )
    ) or 0

    cancelled_orders = db.scalar(
        select(func.count(Order.id)).where(
            customer_condition,
            Order.status == OrderStatus.cancelled,
            Order.is_deleted.is_(False),
        )
    ) or 0

    total_amount_spent = db.scalar(
        select(
            func.coalesce(
                func.sum(Payment.amount),
                Decimal("0.00"),
            )
        )
        .join(Payment.order)
        .where(
            Order.customer_id == current_customer.id,
            Payment.status == PaymentStatus.paid,
            Order.is_deleted.is_(False),
            Payment.is_deleted.is_(False),
        )
    )

    response = CustomerDashboardResponse(
        total_orders=total_orders,
        pending_orders=pending_orders,
        completed_orders=completed_orders,
        cancelled_orders=cancelled_orders,
        total_amount_spent=Decimal(total_amount_spent or 0),
    )
    set_json(cache_key, jsonable_encoder(response))

    return response
