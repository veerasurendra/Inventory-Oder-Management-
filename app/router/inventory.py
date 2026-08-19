from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.sql.elements import ColumnElement

from app.core.database import get_db
from app.dependencies.auth import require_roles
from app.models.auth import User, UserRole
from app.models.inventory import Inventory
from app.models.product import Product, ProductStatus
from app.schemas.inventory import (
    InventoryCreateRequest,
    InventoryListResponse,
    InventoryResponse,
    InventoryUpdateRequest,
    StockChangeRequest,
)
from fastapi import BackgroundTasks

from app.models.notification import NotificationType
from app.service.notification import (
    create_management_notifications,
    send_management_email,
)
from app.service.cache import delete_pattern

router = APIRouter(
    prefix="/inventory",
    tags=["Inventory"],
)


inventory_roles = require_roles(
    UserRole.admin,
    UserRole.staff,
)


def synchronize_product_stock(
    product: Product,
    current_stock: int,
) -> None:
    product.stock_quantity = current_stock

    if current_stock == 0:
        product.status = ProductStatus.out_of_stock

    elif product.status == ProductStatus.out_of_stock:
        product.status = ProductStatus.active

def queue_low_stock_notification( 
    background_tasks: BackgroundTasks, 
    inventory: Inventory, 
    previous_stock: int, 
) -> None: 
    became_low_stock = ( 
        previous_stock > inventory.minimum_stock_level 
        and inventory.current_stock 
        <= inventory.minimum_stock_level 
    ) 
 
    if became_low_stock: 
        background_tasks.add_task( 
            create_management_notifications, 
            NotificationType.low_stock, 
            "Low stock warning", 
            ( 
                f"Product {inventory.product.name} " 
                f"({inventory.product.sku}) has only " 
                f"{inventory.current_stock} units remaining." 
            ), 
            None, 
            inventory.product_id, 
        )
        background_tasks.add_task(
            send_management_email,
            "Low stock warning",
            (
                f"Product {inventory.product.name} "
                f"({inventory.product.sku}) has only "
                f"{inventory.current_stock} units remaining. "
                f"Minimum stock level is "
                f"{inventory.minimum_stock_level}."
            ),
        )

def build_inventory_response(
    inventory: Inventory,
) -> InventoryResponse:
    response = InventoryResponse.model_validate(
        inventory,
        from_attributes=True,
    )

    return response.model_copy(
        update={
            "is_low_stock": (
                inventory.current_stock
                <= inventory.minimum_stock_level
            )
        }
    )


def get_inventory_record(
    product_id: int,
    db: Session,
    lock: bool = False,
) -> Inventory:
    statement = (
        select(Inventory)
        .options(selectinload(Inventory.product))
        .where(
            Inventory.product_id == product_id,
            Inventory.is_deleted.is_(False),
        )
    )

    if lock:
        statement = statement.with_for_update()

    inventory = db.scalar(statement)

    if inventory is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inventory record not found for this product",
        )

    return inventory


@router.post(
    "/{product_id}/remove-stock",
    response_model=InventoryResponse,
)
def remove_stock(
    product_id: int,
    data: StockChangeRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(inventory_roles),
    db: Session = Depends(get_db),
) -> InventoryResponse:
    inventory = get_inventory_record(
        product_id=product_id,
        db=db,
        lock=True,
    )

    if data.quantity > inventory.current_stock:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Cannot remove {data.quantity} units. "
                f"Only {inventory.current_stock} units are available"
            ),
        )

    # Store the stock before reducing it
    previous_stock = inventory.current_stock

    new_stock = (
        inventory.current_stock
        - data.quantity
    )

    inventory.current_stock = new_stock

    synchronize_product_stock(
        product=inventory.product,
        current_stock=new_stock,
    )

    db.commit()
    delete_pattern("products:*")
    delete_pattern("dashboard:*")

    # Generate background notification if stock became low
    queue_low_stock_notification(
        background_tasks=background_tasks,
        inventory=inventory,
        previous_stock=previous_stock,
    )

    inventory = get_inventory_record(
        product_id=product_id,
        db=db,
    )

    return build_inventory_response(inventory)

@router.get(
    "",
    response_model=InventoryListResponse,
)
def get_inventory(
    search: str | None = Query(
        default=None,
        min_length=1,
        max_length=150,
    ),
    low_stock: bool | None = Query(
        default=None,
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
    current_user: User = Depends(inventory_roles),
    db: Session = Depends(get_db),
) -> InventoryListResponse:
    conditions: list[ColumnElement[bool]] = [
        Product.is_deleted.is_(False),
        Inventory.is_deleted.is_(False),
    ]

    if search:
        search_value = f"%{search.strip()}%"

        conditions.append(
            or_(
                Product.name.ilike(search_value),
                Product.sku.ilike(search_value),
            )
        )

    if low_stock is True:
        conditions.append(
            Inventory.current_stock
            <= Inventory.minimum_stock_level
        )

    elif low_stock is False:
        conditions.append(
            Inventory.current_stock
            > Inventory.minimum_stock_level
        )

    total_statement = (
        select(func.count(Inventory.id))
        .join(Inventory.product)
        .where(*conditions)
    )

    total = db.scalar(total_statement) or 0

    statement = (
        select(Inventory)
        .join(Inventory.product)
        .options(selectinload(Inventory.product))
        .where(*conditions)
        .order_by(Inventory.last_updated_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )

    inventory_records = list(
        db.scalars(statement).all()
    )

    return InventoryListResponse(
        total=total,
        page=page,
        page_size=page_size,
        items=[
            build_inventory_response(inventory)
            for inventory in inventory_records
        ],
    )


@router.get(
    "/{product_id}",
    response_model=InventoryResponse,
)
def get_product_inventory(
    product_id: int,
    current_user: User = Depends(inventory_roles),
    db: Session = Depends(get_db),
) -> InventoryResponse:
    inventory = get_inventory_record(
        product_id=product_id,
        db=db,
    )

    return build_inventory_response(inventory)


@router.put(
    "/{product_id}",
    response_model=InventoryResponse,
)
def update_inventory(
    product_id: int,
    data: InventoryUpdateRequest,
    current_user: User = Depends(inventory_roles),
    db: Session = Depends(get_db),
) -> InventoryResponse:
    inventory = get_inventory_record(
        product_id=product_id,
        db=db,
        lock=True,
    )

    update_data = data.model_dump(
        exclude_unset=True,
    )

    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide at least one field to update",
        )

    current_stock = update_data.get(
        "current_stock",
        inventory.current_stock,
    )

    minimum_stock = update_data.get(
        "minimum_stock_level",
        inventory.minimum_stock_level,
    )

    maximum_stock = update_data.get(
        "maximum_stock_level",
        inventory.maximum_stock_level,
    )

    if maximum_stock < minimum_stock:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Maximum stock level must be greater than or "
                "equal to minimum stock level"
            ),
        )

    if current_stock > maximum_stock:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Current stock cannot be greater than "
                "maximum stock level"
            ),
        )

    for field_name, value in update_data.items():
        setattr(inventory, field_name, value)

    synchronize_product_stock(
        product=inventory.product,
        current_stock=inventory.current_stock,
    )

    db.commit()
    delete_pattern("products:*")
    delete_pattern("dashboard:*")

    inventory = get_inventory_record(
        product_id=product_id,
        db=db,
    )

    return build_inventory_response(inventory)


@router.post(
    "/{product_id}/add-stock",
    response_model=InventoryResponse,
)
def add_stock(
    product_id: int,
    data: StockChangeRequest,
    current_user: User = Depends(inventory_roles),
    db: Session = Depends(get_db),
) -> InventoryResponse:
    inventory = get_inventory_record(
        product_id=product_id,
        db=db,
        lock=True,
    )

    new_stock = inventory.current_stock + data.quantity

    if new_stock > inventory.maximum_stock_level:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Stock cannot exceed maximum stock level "
                f"of {inventory.maximum_stock_level}"
            ),
        )

    inventory.current_stock = new_stock

    synchronize_product_stock(
        product=inventory.product,
        current_stock=new_stock,
    )

    db.commit()
    delete_pattern("products:*")
    delete_pattern("dashboard:*")

    inventory = get_inventory_record(
        product_id=product_id,
        db=db,
    )

    return build_inventory_response(inventory)


