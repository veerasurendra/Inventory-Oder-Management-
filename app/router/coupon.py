from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.dependencies.auth import require_roles
from app.models.auth import User, UserRole
from app.models.coupon import Coupon
from app.schemas.auth import MessageResponse
from app.schemas.coupon import (
    CouponCreateRequest,
    CouponListResponse,
    CouponResponse,
    CouponUpdateRequest,
)
from app.service.cache import delete_pattern


router = APIRouter(
    prefix="/coupons",
    tags=["Coupons"],
)


coupon_management_roles = require_roles(
    UserRole.admin,
    UserRole.staff,
)


def get_coupon_or_404(
    coupon_id: int,
    db: Session,
) -> Coupon:
    coupon = db.scalar(
        select(Coupon).where(
            Coupon.id == coupon_id,
            Coupon.is_deleted.is_(False),
        )
    )

    if coupon is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Coupon not found",
        )

    return coupon


@router.post(
    "",
    response_model=CouponResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_coupon(
    data: CouponCreateRequest,
    current_user: User = Depends(coupon_management_roles),
    db: Session = Depends(get_db),
) -> Coupon:
    existing_coupon = db.scalar(
        select(Coupon).where(
            func.lower(Coupon.code) == data.code.lower(),
            Coupon.is_deleted.is_(False),
        )
    )

    if existing_coupon:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A coupon with this code already exists",
        )

    coupon = Coupon(**data.model_dump())
    db.add(coupon)
    db.commit()
    db.refresh(coupon)
    delete_pattern("coupons:*")

    return coupon


@router.get(
    "",
    response_model=CouponListResponse,
)
def list_coupons(
    active_only: bool = Query(default=True),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
) -> CouponListResponse:
    now = datetime.now(timezone.utc)
    conditions = [Coupon.is_deleted.is_(False)]

    if active_only:
        conditions.extend(
            [
                Coupon.is_active.is_(True),
                (Coupon.valid_from.is_(None) | (Coupon.valid_from <= now)),
                (Coupon.valid_until.is_(None) | (Coupon.valid_until >= now)),
            ]
        )

    total = db.scalar(
        select(func.count(Coupon.id)).where(*conditions)
    ) or 0

    coupons = list(
        db.scalars(
            select(Coupon)
            .where(*conditions)
            .order_by(Coupon.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )

    return CouponListResponse(
        total=total,
        page=page,
        page_size=page_size,
        items=[
            CouponResponse.model_validate(coupon)
            for coupon in coupons
        ],
    )


@router.get(
    "/{coupon_id}",
    response_model=CouponResponse,
)
def get_coupon(
    coupon_id: int,
    db: Session = Depends(get_db),
) -> Coupon:
    return get_coupon_or_404(
        coupon_id=coupon_id,
        db=db,
    )


@router.put(
    "/{coupon_id}",
    response_model=CouponResponse,
)
def update_coupon(
    coupon_id: int,
    data: CouponUpdateRequest,
    current_user: User = Depends(coupon_management_roles),
    db: Session = Depends(get_db),
) -> Coupon:
    coupon = get_coupon_or_404(
        coupon_id=coupon_id,
        db=db,
    )

    update_data = data.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide at least one field to update",
        )

    for field_name, value in update_data.items():
        setattr(coupon, field_name, value)

    db.commit()
    db.refresh(coupon)
    delete_pattern("coupons:*")

    return coupon


@router.delete(
    "/{coupon_id}",
    response_model=MessageResponse,
)
def delete_coupon(
    coupon_id: int,
    current_user: User = Depends(coupon_management_roles),
    db: Session = Depends(get_db),
) -> MessageResponse:
    coupon = get_coupon_or_404(
        coupon_id=coupon_id,
        db=db,
    )

    coupon.is_deleted = True
    coupon.is_active = False
    db.commit()
    delete_pattern("coupons:*")

    return MessageResponse(
        message="Coupon deleted successfully"
    )
