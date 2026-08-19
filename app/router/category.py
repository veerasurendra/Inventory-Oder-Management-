from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.dependencies.auth import require_roles
from app.models.auth import User, UserRole
from app.models.category import Category, CategoryStatus
from app.models.product import Product
from app.schemas.auth import MessageResponse
from app.schemas.category import (
    CategoryCreateRequest,
    CategoryListResponse,
    CategoryResponse,
    CategoryUpdateRequest,
)
from app.service.cache import get_json, invalidate_catalog_cache, set_json


router = APIRouter(
    prefix="/categories",
    tags=["Categories"],
)


@router.post(
    "",
    response_model=CategoryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_category(
    data: CategoryCreateRequest,
    current_admin: User = Depends(
        require_roles(UserRole.admin)
    ),
    db: Session = Depends(get_db),
) -> Category:
    existing_category = db.scalar(
        select(Category).where(
            func.lower(Category.name) == data.name.lower(),
            Category.is_deleted.is_(False),
        )
    )

    if existing_category:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A category with this name already exists",
        )

    category = Category(
        name=data.name,
        description=data.description,
        status=data.status,
    )

    db.add(category)
    db.commit()
    db.refresh(category)
    invalidate_catalog_cache()

    return category


@router.get(
    "",
    response_model=CategoryListResponse,
)
def get_categories(
    search: str | None = Query(
        default=None,
        min_length=1,
        max_length=100,
    ),
    category_status: CategoryStatus | None = Query(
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
) -> CategoryListResponse:
    cache_key = (
        "categories:list:"
        f"{search}:{category_status}:{page}:{page_size}"
    )
    cached_response = get_json(cache_key)

    if cached_response is not None:
        return cached_response

    conditions = [
        Category.is_deleted == False,
    ]

    if search:
        search_value = f"%{search.strip()}%"

        conditions.append(
            Category.name.ilike(search_value)
        )

    if category_status:
        conditions.append(
            Category.status == category_status
        )
    else:
        conditions.append(
            Category.status == CategoryStatus.active
        )

    total_statement = select(
        func.count(Category.id)
    ).where(*conditions)

    total = db.scalar(total_statement) or 0

    statement = (
        select(Category)
        .where(*conditions)
        .order_by(Category.name.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )

    categories = list(
        db.scalars(statement).all()
    )

    response = CategoryListResponse(
        total=total,
        page=page,
        page_size=page_size,
        items=[
            CategoryResponse.model_validate(category)
            for category in categories
        ],
    )
    set_json(cache_key, jsonable_encoder(response))

    return response


@router.get(
    "/{category_id}",
    response_model=CategoryResponse,
)
def get_category(
    category_id: int,
    db: Session = Depends(get_db),
) -> Category:
    cache_key = f"categories:detail:{category_id}"
    cached_response = get_json(cache_key)

    if cached_response is not None:
        return cached_response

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
            detail="Category not found",
        )

    response = CategoryResponse.model_validate(category)
    set_json(cache_key, jsonable_encoder(response))

    return category


@router.put(
    "/{category_id}",
    response_model=CategoryResponse,
)
def update_category(
    category_id: int,
    data: CategoryUpdateRequest,
    current_admin: User = Depends(
        require_roles(UserRole.admin)
    ),
    db: Session = Depends(get_db),
) -> Category:
    category = db.scalar(
        select(Category).where(
            Category.id == category_id,
            Category.is_deleted.is_(False),
        )
    )

    if category is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found",
        )

    update_data = data.model_dump(
        exclude_unset=True,
    )

    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide at least one field to update",
        )

    new_name = update_data.get("name")

    if new_name and new_name.lower() != category.name.lower():
        duplicate_category = db.scalar(
            select(Category).where(
                Category.id != category.id,
                func.lower(Category.name) == new_name.lower(),
                Category.is_deleted.is_(False),
            )
        )

        if duplicate_category:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A category with this name already exists",
            )

    for field_name, value in update_data.items():
        setattr(category, field_name, value)

    db.commit()
    db.refresh(category)
    invalidate_catalog_cache()

    return category


@router.delete(
    "/{category_id}",
    response_model=MessageResponse,
)
def delete_category(
    category_id: int,
    current_admin: User = Depends(
        require_roles(UserRole.admin)
    ),
    db: Session = Depends(get_db),
) -> MessageResponse:
    category = db.scalar(
        select(Category).where(
            Category.id == category_id,
            Category.is_deleted.is_(False),
        )
    )

    if category is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found",
        )

    product_count = db.scalar(
        select(func.count(Product.id)).where(
            Product.category_id == category.id,
            Product.is_deleted.is_(False),
        )
    ) or 0

    if product_count > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Cannot delete this category because it contains "
                "active product records"
            ),
        )

    category.is_deleted = True
    category.status = CategoryStatus.inactive

    db.commit()
    invalidate_catalog_cache()

    return MessageResponse(
        message="Category deleted successfully"
    )
