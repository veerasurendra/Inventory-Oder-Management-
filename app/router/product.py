from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.dependencies.auth import require_roles
from app.models import inventory
from app.models.auth import User, UserRole
from app.models.category import Category, CategoryStatus
from app.models.product import Product, ProductStatus
from app.schemas import product
from app.schemas.auth import MessageResponse
from app.schemas.product import (
    ProductCreateRequest,
    ProductListResponse,
    ProductResponse,
    ProductUpdateRequest,
)
from app.service.cache import get_json, invalidate_catalog_cache, set_json


router = APIRouter(
    prefix="/products",
    tags=["Products"],
)


def get_available_category(
    category_id: int,
    db: Session,
) -> Category:
    category = db.scalar(
        select(Category).where(
            Category.id == category_id,
            Category.is_deleted.is_(False),
            Category.status == CategoryStatus.active,
        )
    )

    if category is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active category not found",
        )

    return category


def get_product_with_category(
    product_id: int,
    db: Session,
    active_only: bool = False,
) -> Product:
    conditions = [
        Product.id == product_id,
        Product.is_deleted.is_(False),
    ]

    if active_only:
        conditions.extend(
            [
                Product.status == ProductStatus.active,
                Category.status == CategoryStatus.active,
                Category.is_deleted.is_(False),
            ]
        )

    statement = (
        select(Product)
        .join(Product.category)
        .options(selectinload(Product.category))
        .where(*conditions)
    )

    product = db.scalar(statement)

    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found",
        )

    return product


@router.post(
    "",
    response_model=ProductResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_product(
    data: ProductCreateRequest,
    current_user: User = Depends(
        require_roles(
            UserRole.admin,
            UserRole.staff,
        )
    ),
    db: Session = Depends(get_db),
) -> Product:
    get_available_category(
        category_id=data.category_id,
        db=db,
    )

    existing_product = db.scalar(
        select(Product).where(
            func.lower(Product.sku) == data.sku.lower(),
            Product.is_deleted.is_(False),
        )
    )

    if existing_product:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A product with this SKU already exists",
        )

    product_status = data.status

    if data.stock_quantity == 0:
        product_status = ProductStatus.out_of_stock

    product = Product(
        name=data.name,
        description=data.description,
        category_id=data.category_id,
        price=data.price,
        sku=data.sku,
        stock_quantity=data.stock_quantity,
        status=product_status,
        product_image=data.product_image,
    )

    db.add(product)
    db.flush()

    inventory_record = inventory.Inventory(
        product_id=product.id,
        current_stock=data.stock_quantity,
        minimum_stock_level=5,
        maximum_stock_level=max(
            100,
            data.stock_quantity,
        ),
    )

    db.add(inventory_record)
    db.commit()
    invalidate_catalog_cache()

    return get_product_with_category(
       product_id=product.id,
       db=db,
    )


@router.get(
    "",
    response_model=ProductListResponse,
)
def get_products(
    search: str | None = Query(
        default=None,
        min_length=1,
        max_length=150,
    ),
    category_id: int | None = Query(
        default=None,
        gt=0,
    ),
    min_price: Decimal | None = Query(
        default=None,
        ge=0,
    ),
    max_price: Decimal | None = Query(
        default=None,
        ge=0,
    ),
    product_status: ProductStatus | None = Query(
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
    db: Session = Depends(get_db),
) -> ProductListResponse:
    cache_key = (
        "products:list:"
        f"{search}:{category_id}:{min_price}:{max_price}:"
        f"{product_status}:{page}:{page_size}"
    )
    cached_response = get_json(cache_key)

    if cached_response is not None:
        return cached_response

    if (
        min_price is not None
        and max_price is not None
        and min_price > max_price
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Minimum price cannot be greater than maximum price",
        )

    conditions = [
        Product.is_deleted.is_(False),
        Category.is_deleted.is_(False),
        Category.status == CategoryStatus.active,
    ]

    if search:
        search_value = f"%{search.strip()}%"

        conditions.append(
            or_(
                Product.name.ilike(search_value),
                Product.description.ilike(search_value),
                Product.sku.ilike(search_value),
            )
        )

    if category_id is not None:
        conditions.append(
            Product.category_id == category_id
        )

    if min_price is not None:
        conditions.append(
            Product.price >= min_price
        )

    if max_price is not None:
        conditions.append(
            Product.price <= max_price
        )

    if product_status is not None:
        conditions.append(
            Product.status == product_status
        )
    else:
        conditions.append(
            Product.status == ProductStatus.active
        )

    total_statement = (
        select(func.count(Product.id))
        .join(Product.category)
        .where(*conditions)
    )

    total = db.scalar(total_statement) or 0

    statement = (
        select(Product)
        .join(Product.category)
        .options(selectinload(Product.category))
        .where(*conditions)
        .order_by(Product.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )

    products = list(
        db.scalars(statement).all()
    )

    response = ProductListResponse(
        total=total,
        page=page,
        page_size=page_size,
        items=[
            ProductResponse.model_validate(product)
            for product in products
        ],
    )
    set_json(cache_key, jsonable_encoder(response))

    return response


@router.get(
    "/{product_id}",
    response_model=ProductResponse,
)
def get_product(
    product_id: int,
    db: Session = Depends(get_db),
) -> Product:
    cache_key = f"products:detail:{product_id}"
    cached_response = get_json(cache_key)

    if cached_response is not None:
        return cached_response

    product_record = get_product_with_category(
        product_id=product_id,
        db=db,
        active_only=True,
    )
    response = ProductResponse.model_validate(product_record)
    set_json(cache_key, jsonable_encoder(response))

    return product_record


@router.put(
    "/{product_id}",
    response_model=ProductResponse,
)
def update_product(
    product_id: int,
    data: ProductUpdateRequest,
    current_user: User = Depends(
        require_roles(
            UserRole.admin,
            UserRole.staff,
        )
    ),
    db: Session = Depends(get_db),
) -> Product:
    product = get_product_with_category(
        product_id=product_id,
        db=db,
    )

    update_data = data.model_dump(
        exclude_unset=True,
    )

    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide at least one field to update",
        )

    new_category_id = update_data.get("category_id")

    if new_category_id is not None:
        get_available_category(
            category_id=new_category_id,
            db=db,
        )

    new_sku = update_data.get("sku")

    if new_sku and new_sku.lower() != product.sku.lower():
        duplicate_product = db.scalar(
            select(Product).where(
                Product.id != product.id,
                func.lower(Product.sku) == new_sku.lower(),
                Product.is_deleted.is_(False),
            )
        )

        if duplicate_product:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A product with this SKU already exists",
            )

    for field_name, value in update_data.items():
        setattr(product, field_name, value)

    if (
        "stock_quantity" in update_data
        and product.stock_quantity == 0
    ):
        product.status = ProductStatus.out_of_stock

    elif (
        "stock_quantity" in update_data
        and product.stock_quantity > 0
        and product.status == ProductStatus.out_of_stock
        and "status" not in update_data
    ):
        product.status = ProductStatus.active

    db.commit()
    invalidate_catalog_cache()

    return get_product_with_category(
        product_id=product.id,
        db=db,
    )


@router.delete(
    "/{product_id}",
    response_model=MessageResponse,
)
def delete_product(
    product_id: int,
    current_user: User = Depends(
        require_roles(
            UserRole.admin,
            UserRole.staff,
        )
    ),
    db: Session = Depends(get_db),
) -> MessageResponse:
    product = get_product_with_category(
        product_id=product_id,
        db=db,
    )

    product.is_deleted = True
    product.status = ProductStatus.inactive

    db.commit()
    invalidate_catalog_cache()

    return MessageResponse(
        message="Product deleted successfully"
    )
