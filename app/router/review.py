from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.dependencies.auth import get_current_user, require_roles
from app.models.auth import User, UserRole
from app.models.order import Order, OrderItem, OrderStatus
from app.models.product import Product
from app.models.review import Review
from app.schemas.auth import MessageResponse
from app.schemas.review import (
    ProductReviewsResponse,
    ReviewCreateRequest,
    ReviewResponse,
    ReviewUpdateRequest,
)


router = APIRouter(
    prefix="/reviews",
    tags=["Reviews"],
)


def get_review_with_customer(
    review_id: int,
    db: Session,
) -> Review:
    review = db.scalar(
        select(Review)
        .options(selectinload(Review.customer))
        .where(
            Review.id == review_id,
            Review.is_deleted.is_(False),
        )
    )

    if review is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review not found",
        )

    return review


@router.post(
    "",
    response_model=ReviewResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_review(
    data: ReviewCreateRequest,
    current_customer: User = Depends(
        require_roles(UserRole.customer)
    ),
    db: Session = Depends(get_db),
) -> Review:
    product = db.scalar(
        select(Product).where(
            Product.id == data.product_id,
            Product.is_deleted.is_(False),
        )
    )

    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found",
        )

    order = db.scalar(
        select(Order).where(
            Order.id == data.order_id,
            Order.customer_id == current_customer.id,
        )
    )

    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found",
        )

    if order.status != OrderStatus.delivered:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "A review can be submitted only after the "
                "order has been delivered"
            ),
        )

    ordered_product = db.scalar(
        select(OrderItem).where(
            OrderItem.order_id == order.id,
            OrderItem.product_id == product.id,
        )
    )

    if ordered_product is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This product is not included in the selected order",
        )

    existing_review = db.scalar(
        select(Review).where(
            Review.customer_id == current_customer.id,
            Review.product_id == product.id,
            Review.order_id == order.id,
        )
    )

    if existing_review:
        if existing_review.is_deleted:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "A deleted review already exists for this "
                    "product and order"
                ),
            )

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "You have already reviewed this product "
                "for this order"
            ),
        )

    review = Review(
        product_id=product.id,
        customer_id=current_customer.id,
        order_id=order.id,
        rating=data.rating,
        review=data.review,
    )

    db.add(review)
    db.commit()

    return get_review_with_customer(
        review_id=review.id,
        db=db,
    )


@router.get(
    "/product/{product_id}",
    response_model=ProductReviewsResponse,
)
def get_product_reviews(
    product_id: int,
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
) -> ProductReviewsResponse:
    product = db.scalar(
        select(Product).where(
            Product.id == product_id,
            Product.is_deleted.is_(False),
        )
    )

    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found",
        )

    aggregate_result = db.execute(
        select(
            func.count(Review.id),
            func.coalesce(
                func.avg(Review.rating),
                0,
            ),
        ).where(
            Review.product_id == product_id,
            Review.is_deleted.is_(False),
        )
    ).one()

    total_reviews = int(aggregate_result[0])
    average_rating = round(
        float(aggregate_result[1]),
        2,
    )

    statement = (
        select(Review)
        .options(selectinload(Review.customer))
        .where(
            Review.product_id == product_id,
            Review.is_deleted.is_(False),
        )
        .order_by(Review.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )

    reviews = list(
        db.scalars(statement).all()
    )

    return ProductReviewsResponse(
        product_id=product.id,
        product_name=product.name,
        average_rating=average_rating,
        total_reviews=total_reviews,
        page=page,
        page_size=page_size,
        reviews=[
            ReviewResponse.model_validate(review)
            for review in reviews
        ],
    )


@router.put(
    "/{review_id}",
    response_model=ReviewResponse,
)
def update_review(
    review_id: int,
    data: ReviewUpdateRequest,
    current_customer: User = Depends(
        require_roles(UserRole.customer)
    ),
    db: Session = Depends(get_db),
) -> Review:
    review = db.scalar(
        select(Review)
        .where(
            Review.id == review_id,
            Review.is_deleted.is_(False),
        )
        .with_for_update()
    )

    if review is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review not found",
        )

    if review.customer_id != current_customer.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can update only your own review",
        )

    update_data = data.model_dump(
        exclude_unset=True,
    )

    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide at least one field to update",
        )

    for field_name, value in update_data.items():
        setattr(review, field_name, value)

    db.commit()

    return get_review_with_customer(
        review_id=review.id,
        db=db,
    )


@router.delete(
    "/{review_id}",
    response_model=MessageResponse,
)
def delete_review(
    review_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    review = db.scalar(
        select(Review)
        .where(
            Review.id == review_id,
            Review.is_deleted.is_(False),
        )
        .with_for_update()
    )

    if review is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review not found",
        )

    is_owner = review.customer_id == current_user.id
    is_admin = current_user.role == UserRole.admin

    if not is_owner and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to delete this review",
        )

    review.is_deleted = True

    db.commit()

    return MessageResponse(
        message="Review deleted successfully"
    )