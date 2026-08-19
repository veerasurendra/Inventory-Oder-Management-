from datetime import date, datetime, time, timezone
from decimal import Decimal
import csv
from io import StringIO
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.dependencies.auth import get_current_user, require_roles
from app.models.auth import User, UserRole
from app.models.category import CategoryStatus
from app.models.coupon import Coupon, DiscountType
from app.models.inventory import Inventory
from app.models.order import Order, OrderItem, OrderStatus
from app.models.product import Product, ProductStatus
from app.schemas import order
from app.schemas.order import (
    OrderCreateRequest,
    OrderListResponse,
    OrderResponse,
)
from app.schemas.auth import MessageResponse
from fastapi import BackgroundTasks
from app.models.notification import NotificationType
from app.service.notification import (
    create_management_notifications,
    create_notification,
    send_management_email,
)
from app.service.cache import delete_pattern
from app.service.email import send_email

router = APIRouter(
    prefix="/orders",
    tags=["Orders"],
)


order_management_roles = require_roles(
    UserRole.admin,
    UserRole.staff,
)


def generate_order_number() -> str:
    unique_part = uuid4().hex[:10].upper()

    return f"ORD-{unique_part}"


def get_order_statement():
    return select(Order).options(
        selectinload(Order.customer),
        selectinload(Order.items).selectinload(
            OrderItem.product
        ),
    )


def get_accessible_order(
    order_id: int,
    current_user: User,
    db: Session,
) -> Order:
    conditions = [
        Order.id == order_id,
        Order.is_deleted.is_(False),
    ]

    if current_user.role == UserRole.customer:
        conditions.append(
            Order.customer_id == current_user.id
        )

    order = db.scalar(
        get_order_statement().where(*conditions)
    )

    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found",
        )

    return order


def synchronize_product_stock(
    product: Product,
    current_stock: int,
) -> None:
    product.stock_quantity = current_stock

    if current_stock == 0:
        product.status = ProductStatus.out_of_stock

    elif product.status == ProductStatus.out_of_stock:
        product.status = ProductStatus.active


def restore_order_stock(
    order: Order,
    db: Session,
) -> None:
    for item in order.items:
        inventory = db.scalar(
            select(Inventory)
            .where(
                Inventory.product_id == item.product_id
            )
            .with_for_update()
        )

        if inventory is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Inventory record is missing for product "
                    f"{item.product_id}"
                ),
            )

        product = db.get(
            Product,
            item.product_id,
        )

        inventory.current_stock += item.quantity

        if product:
            synchronize_product_stock(
                product=product,
                current_stock=inventory.current_stock,
            )


def calculate_coupon_discount(
    coupon: Coupon,
    order_subtotal: Decimal,
) -> Decimal:
    if coupon.discount_type == DiscountType.percentage:
        discount = (
            order_subtotal
            * coupon.discount_value
            / Decimal("100")
        )
    else:
        discount = coupon.discount_value

    return min(
        discount.quantize(Decimal("0.01")),
        order_subtotal,
    )


def get_valid_coupon(
    coupon_code: str,
    order_subtotal: Decimal,
    db: Session,
) -> Coupon:
    coupon = db.scalar(
        select(Coupon)
        .where(
            Coupon.code == coupon_code.strip().upper(),
            Coupon.is_deleted.is_(False),
        )
        .with_for_update()
    )

    if coupon is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Coupon not found",
        )

    now = datetime.now(timezone.utc)

    if not coupon.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Coupon is inactive",
        )

    if coupon.valid_from and coupon.valid_from > now:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Coupon is not active yet",
        )

    if coupon.valid_until and coupon.valid_until < now:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Coupon has expired",
        )

    if (
        coupon.usage_limit is not None
        and coupon.used_count >= coupon.usage_limit
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Coupon usage limit has been reached",
        )

    if order_subtotal < coupon.minimum_order_amount:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Order amount does not meet coupon minimum "
                "order amount"
            ),
        )

    return coupon


@router.post(
    "",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_order(
    data: OrderCreateRequest,
    background_tasks: BackgroundTasks,
    current_customer: User = Depends(
        require_roles(UserRole.customer)
    ),
    db: Session = Depends(get_db),
) -> Order:
    product_ids = sorted(
        item.product_id
        for item in data.items
    )

    inventory_statement = (
        select(Inventory)
        .options(
            selectinload(Inventory.product).selectinload(
                Product.category
            )
        )
        .where(
            Inventory.product_id.in_(product_ids)
        )
        .order_by(Inventory.product_id)
        .with_for_update()
    )

    inventory_records = list(
        db.scalars(inventory_statement).all()
    )

    inventory_by_product_id = {
        inventory.product_id: inventory
        for inventory in inventory_records
    }

    order = Order(
        order_number=generate_order_number(),
        customer_id=current_customer.id,
        status=OrderStatus.pending,
        total_amount=Decimal("0.00"),
        discount_amount=Decimal("0.00"),
    )

    total_amount = Decimal("0.00")

    for requested_item in data.items:
        inventory = inventory_by_product_id.get(
            requested_item.product_id
        )

        if inventory is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Inventory is unavailable for product "
                    f"{requested_item.product_id}"
                ),
            )

        product = inventory.product

        if product.is_deleted:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Product {product.name} is unavailable",
            )

        if product.status != ProductStatus.active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Product {product.name} is not active",
            )

        if (
            product.category.is_deleted
            or product.category.status
            != CategoryStatus.active
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"The category of product {product.name} "
                    f"is inactive"
                ),
            )

        if inventory.current_stock < requested_item.quantity:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Insufficient stock for {product.name}. "
                    f"Requested: {requested_item.quantity}, "
                    f"available: {inventory.current_stock}"
                ),
            )

        unit_price = product.price

        subtotal = (
            unit_price
            * requested_item.quantity
        ).quantize(Decimal("0.01"))

        previous_stock = inventory.current_stock
        inventory.current_stock -= requested_item.quantity

        synchronize_product_stock(
            product=product,
            current_stock=inventory.current_stock,
        )

        if (
            previous_stock > inventory.minimum_stock_level
            and inventory.current_stock
            <= inventory.minimum_stock_level
        ):
            background_tasks.add_task(
                create_management_notifications,
                NotificationType.low_stock,
                "Low stock warning",
                (
                    f"Product {product.name} ({product.sku}) "
                    f"has only {inventory.current_stock} "
                    "units remaining."
                ),
                None,
                product.id,
            )
            background_tasks.add_task(
                send_management_email,
                "Low stock warning",
                (
                    f"Product {product.name} ({product.sku}) "
                    f"has only {inventory.current_stock} "
                    f"units remaining. Minimum stock level is "
                    f"{inventory.minimum_stock_level}."
                ),
            )

        order.items.append(
            OrderItem(
                product_id=product.id,
                quantity=requested_item.quantity,
                unit_price=unit_price,
                subtotal=subtotal,
            )
        )

        total_amount += subtotal

    order_subtotal = total_amount.quantize(
        Decimal("0.01")
    )

    if data.coupon_code:
        coupon = get_valid_coupon(
            coupon_code=data.coupon_code,
            order_subtotal=order_subtotal,
            db=db,
        )
        discount_amount = calculate_coupon_discount(
            coupon=coupon,
            order_subtotal=order_subtotal,
        )
        coupon.used_count += 1
        order.coupon_id = coupon.id
        order.discount_amount = discount_amount
    else:
        discount_amount = Decimal("0.00")

    order.total_amount = (
        order_subtotal - discount_amount
    ).quantize(Decimal("0.01"))

    db.add(order)
    db.commit()
    delete_pattern("products:*")
    delete_pattern("dashboard:*")

    background_tasks.add_task(
        create_notification,
        current_customer.id,
        NotificationType.order_created,
        "Order created",
        (
            f"Your order {order.order_number} was created "
            f"successfully."
        ),
        order.id,
        None,
    )

    background_tasks.add_task(
        create_management_notifications,
        NotificationType.order_created,
        "New order received",
        (
            f"A new order {order.order_number} was placed "
            f"by {current_customer.full_name}."
        ),
        order.id,
        None,
    )

    background_tasks.add_task(
        send_email,
        current_customer.email,
        "Order created",
        (
            f"Your order {order.order_number} was created "
            f"successfully. Total amount: {order.total_amount}."
        ),
    )

    saved_order = db.scalar(
        get_order_statement().where(
            Order.id == order.id
        )
    )

    if saved_order is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve saved order",
        )

    return saved_order


@router.get(
    "",
    response_model=OrderListResponse,
)
def get_orders(
    order_status: OrderStatus | None = Query(
        default=None,
        alias="status",
    ),
    page: int = Query(
        default=1,
        ge=1,
    ),
    page_size: int = Query(
        default=10,
        ge=1,
        le=100,
    ),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderListResponse:
    conditions = [
        Order.is_deleted.is_(False),
    ]

    if current_user.role == UserRole.customer:
        conditions.append(
            Order.customer_id == current_user.id
        )

    if order_status is not None:
        conditions.append(
            Order.status == order_status
        )

    total = db.scalar(
        select(func.count(Order.id)).where(
            *conditions
        )
    ) or 0

    statement = (
        get_order_statement()
        .where(*conditions)
        .order_by(Order.order_date.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )

    orders = list(
        db.scalars(statement).all()
    )

    return OrderListResponse(
        total=total,
        page=page,
        page_size=page_size,
        items=[
            OrderResponse.model_validate(order)
            for order in orders
        ],
    )


@router.get(
    "/export.csv",
    response_class=StreamingResponse,
)
def export_orders_csv(
    order_status: OrderStatus | None = Query(
        default=None,
        alias="status",
    ),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    conditions = [
        Order.is_deleted.is_(False),
    ]

    if current_user.role == UserRole.customer:
        conditions.append(
            Order.customer_id == current_user.id
        )

    if order_status is not None:
        conditions.append(
            Order.status == order_status
        )

    if date_from is not None:
        conditions.append(
            Order.order_date >= datetime.combine(
                date_from,
                time.min,
                tzinfo=timezone.utc,
            )
        )

    if date_to is not None:
        conditions.append(
            Order.order_date <= datetime.combine(
                date_to,
                time.max,
                tzinfo=timezone.utc,
            )
        )

    orders = list(
        db.scalars(
            get_order_statement()
            .where(*conditions)
            .order_by(Order.order_date.desc())
        ).all()
    )

    csv_buffer = StringIO()
    writer = csv.writer(csv_buffer)
    writer.writerow(
        [
            "id",
            "order_number",
            "customer_id",
            "customer_name",
            "customer_email",
            "status",
            "discount_amount",
            "total_amount",
            "order_date",
            "items",
        ]
    )

    for saved_order in orders:
        writer.writerow(
            [
                saved_order.id,
                saved_order.order_number,
                saved_order.customer_id,
                saved_order.customer.full_name,
                saved_order.customer.email,
                saved_order.status.value,
                saved_order.discount_amount,
                saved_order.total_amount,
                saved_order.order_date.isoformat(),
                "; ".join(
                    (
                        f"{item.product.name} "
                        f"x {item.quantity}"
                    )
                    for item in saved_order.items
                ),
            ]
        )

    csv_buffer.seek(0)

    return StreamingResponse(
        iter([csv_buffer.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition": (
                "attachment; filename=orders.csv"
            )
        },
    )


@router.get(
    "/{order_id}",
    response_model=OrderResponse,
)
def get_order(
    order_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Order:
    return get_accessible_order(
        order_id=order_id,
        current_user=current_user,
        db=db,
    )


@router.delete(
    "/{order_id}",
    response_model=MessageResponse,
)
def delete_order(
    order_id: int,
    current_admin: User = Depends(
        require_roles(UserRole.admin)
    ),
    db: Session = Depends(get_db),
) -> MessageResponse:
    order = db.scalar(
        select(Order).where(
            Order.id == order_id,
            Order.is_deleted.is_(False),
        )
    )

    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found",
        )

    if order.status not in {
        OrderStatus.cancelled,
        OrderStatus.delivered,
    }:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Only cancelled or delivered orders can be "
                "soft deleted"
            ),
        )

    order.is_deleted = True
    db.commit()
    delete_pattern("dashboard:*")

    return MessageResponse(
        message="Order deleted successfully"
    )


@router.put(
    "/{order_id}/confirm",
    response_model=OrderResponse,
)
def confirm_order(
    order_id: int,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(order_management_roles),
    db: Session = Depends(get_db),
) -> Order:
    order = get_accessible_order(
        order_id=order_id,
        current_user=current_user,
        db=db,
    )

    if order.status != OrderStatus.pending:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Only a pending order can be confirmed. "
                f"Current status: {order.status.value}"
            ),
        )

    order.status = OrderStatus.confirmed
    order.confirmed_at = datetime.now(timezone.utc)

    db.commit()
    delete_pattern("dashboard:*")
    background_tasks.add_task(
    create_notification,
    order.customer_id,
    NotificationType.order_confirmed,
    "Order confirmed",
    f"Your order {order.order_number} has been confirmed.",
    order.id,
    None,
    )
    background_tasks.add_task(
        send_email,
        order.customer.email,
        "Order confirmed",
        f"Your order {order.order_number} has been confirmed.",
    )
    return get_accessible_order(
        order_id=order_id,
        current_user=current_user,
        db=db,
    )


@router.put(
    "/{order_id}/ship",
    response_model=OrderResponse,
)
def ship_order(
    order_id: int,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(order_management_roles),
    db: Session = Depends(get_db),
) -> Order:
    order = get_accessible_order(
        order_id=order_id,
        current_user=current_user,
        db=db,
    )

    if order.status != OrderStatus.confirmed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Only a confirmed order can be shipped. "
                f"Current status: {order.status.value}"
            ),
        )

    order.status = OrderStatus.shipped
    order.shipped_at = datetime.now(timezone.utc)

    db.commit()
    delete_pattern("dashboard:*")

    background_tasks.add_task(
    create_notification,
    order.customer_id,
    NotificationType.order_shipped,
    "Order shipped",
    f"Your order {order.order_number} has been shipped.",
    order.id,
    None,
)
    background_tasks.add_task(
        send_email,
        order.customer.email,
        "Order shipped",
        f"Your order {order.order_number} has been shipped.",
    )
    return get_accessible_order(
        order_id=order_id,
        current_user=current_user,
        db=db,
    )


@router.put(
    "/{order_id}/deliver",
    response_model=OrderResponse,
)
def deliver_order(
    order_id: int,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(order_management_roles),
    db: Session = Depends(get_db),
) -> Order:
    order = get_accessible_order(
        order_id=order_id,
        current_user=current_user,
        db=db,
    )

    if order.status != OrderStatus.shipped:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Only a shipped order can be delivered. "
                f"Current status: {order.status.value}"
            ),
        )

    order.status = OrderStatus.delivered
    order.delivered_at = datetime.now(timezone.utc)

    db.commit()
    delete_pattern("dashboard:*")

    background_tasks.add_task(
    create_notification,
    order.customer_id,
    NotificationType.order_delivered,
    "Order delivered",
    f"Your order {order.order_number} has been delivered.",
    order.id,
    None,
    )
    background_tasks.add_task(
        send_email,
        order.customer.email,
        "Order delivered",
        f"Your order {order.order_number} has been delivered.",
    )
    return get_accessible_order(
        order_id=order_id,
        current_user=current_user,
        db=db,
    )


@router.put(
    "/{order_id}/cancel",
    response_model=OrderResponse,
)
def cancel_order(
    order_id: int,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Order:
    order = get_accessible_order(
        order_id=order_id,
        current_user=current_user,
        db=db,
    )

    if current_user.role == UserRole.customer:
        allowed_statuses = {
            OrderStatus.pending,
        }
    else:
        allowed_statuses = {
            OrderStatus.pending,
            OrderStatus.confirmed,
        }

    if order.status not in allowed_statuses:
        allowed_values = ", ".join(
            item.value
            for item in allowed_statuses
        )

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"An order with status '{order.status.value}' "
                f"cannot be cancelled. Allowed statuses: "
                f"{allowed_values}"
            ),
        )

    restore_order_stock(
        order=order,
        db=db,
    )

    order.status = OrderStatus.cancelled
    order.cancelled_at = datetime.now(timezone.utc)

    db.commit()
    delete_pattern("products:*")
    delete_pattern("dashboard:*")

    background_tasks.add_task(
        create_notification,
        order.customer_id,
        NotificationType.order_cancelled,
        "Order cancelled",
        f"Your order {order.order_number} has been cancelled.",
        order.id,
        None,
    )

    if current_user.role == UserRole.customer:
        background_tasks.add_task(
            create_management_notifications,
            NotificationType.order_cancelled,
            "Order cancelled by customer",
            (
                f"Order {order.order_number} was cancelled "
                f"by the customer."
            ),
            order.id,
            None,
        )

    background_tasks.add_task(
        send_email,
        order.customer.email,
        "Order cancelled",
        f"Your order {order.order_number} has been cancelled.",
    )

    return get_accessible_order(
        order_id=order_id,
        current_user=current_user,
        db=db,
    )
