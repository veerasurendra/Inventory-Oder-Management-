from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    hash_token,
    verify_token,
    decode_refresh_token,
    verify_password,
)
from app.dependencies.auth import get_current_user, require_roles
from app.models.auth import User, UserRole
from app.models.token import RefreshToken
from app.schemas.auth import (
    AdminCreateUserRequest,
    ChangePasswordRequest,
    LogoutRequest,
    MessageResponse,
    ProfileUpdateRequest,
    RefreshTokenRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.service.email import send_email


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


def issue_token_pair(
    user: User,
    db: Session,
) -> TokenResponse:
    access_token = create_access_token(
        subject=str(user.id),
        role=user.role.value,
    )

    refresh_token = create_refresh_token(
        subject=str(user.id),
    )

    refresh_token_record = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(refresh_token),
        expires_at=datetime.now(timezone.utc)
        + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )

    db.add(refresh_token_record)
    db.commit()

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
    )


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    data: RegisterRequest,
    db: Session = Depends(get_db),
) -> User:
    conditions = [User.email == data.email]
    if data.phone_number:
        conditions.append(User.phone_number == data.phone_number)

    existing_user_statement = select(User).where(or_(*conditions))

    existing_user = db.scalar(existing_user_statement)

    if existing_user:
        if existing_user.email == data.email:
            detail = "An account with this email already exists"
        else:
            detail = "An account with this phone number already exists"

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=detail,
        )

    user = User(
        full_name=data.full_name,
        email=data.email,
        phone_number=data.phone_number,
        hashed_password=hash_password(data.password),
        role=UserRole.customer,
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    send_email(
        recipient=user.email,
        subject="Welcome to Inventory & Order Management",
        body=(
            f"Hello {user.full_name},\n\n"
            "Your account was created successfully."
        ),
    )

    return user

@router.post(
    "/users",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_privileged_user(
    data: AdminCreateUserRequest,
    current_admin: User = Depends(
        require_roles(UserRole.admin)
    ),
    db: Session = Depends(get_db),
) -> User:
    conditions = [User.email == data.email]

    if data.phone_number:
        conditions.append(
            User.phone_number == data.phone_number
        )

    statement = select(User).where(
        or_(*conditions)
    )

    existing_user = db.scalar(statement)

    if existing_user:
        if existing_user.email == data.email:
            detail = "An account with this email already exists"
        else:
            detail = (
                "An account with this phone number already exists"
            )

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=detail,
        )

    user = User(
        full_name=data.full_name,
        email=data.email,
        phone_number=data.phone_number,
        hashed_password=hash_password(data.password),
        role=data.role,
        is_active=True,
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    return user

@router.post(
    "/login",
    response_model=TokenResponse,
) 
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> TokenResponse:
    email = form_data.username.strip().lower()

    statement = select(User).where(
        User.email == email,
        User.is_deleted.is_(False),
    )

    user = db.scalar(statement)

    if user is None or not verify_password(
        form_data.password,
        user.hashed_password,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is inactive",
        )

    return issue_token_pair(
        user=user,
        db=db,
    )


@router.post(
    "/refresh",
    response_model=TokenResponse,
)
def refresh_access_token(
    data: RefreshTokenRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    authentication_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid refresh token",
    )

    payload = decode_refresh_token(data.refresh_token)

    if payload is None:
        raise authentication_error

    user_id = payload.get("sub")

    try:
        user_id_integer = int(user_id)
    except (TypeError, ValueError):
        raise authentication_error from None

    user = db.get(User, user_id_integer)

    if (
        user is None
        or user.is_deleted
        or not user.is_active
    ):
        raise authentication_error

    now = datetime.now(timezone.utc)

    refresh_tokens = list(
        db.scalars(
            select(RefreshToken).where(
                RefreshToken.user_id == user.id,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > now,
            )
        ).all()
    )

    matching_token = next(
        (
            token_record
            for token_record in refresh_tokens
            if verify_token(
                data.refresh_token,
                token_record.token_hash,
            )
        ),
        None,
    )

    if matching_token is None:
        raise authentication_error

    matching_token.revoked_at = now

    return issue_token_pair(
        user=user,
        db=db,
    )


@router.post(
    "/logout",
    response_model=MessageResponse,
)
def logout(
    data: LogoutRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    now = datetime.now(timezone.utc)

    statement = select(RefreshToken).where(
        RefreshToken.user_id == current_user.id,
        RefreshToken.revoked_at.is_(None),
    )

    if data.refresh_token:
        refresh_tokens = list(
            db.scalars(statement).all()
        )

        for refresh_token_record in refresh_tokens:
            if verify_token(
                data.refresh_token,
                refresh_token_record.token_hash,
            ):
                refresh_token_record.revoked_at = now
                break
    else:
        db.execute(
            RefreshToken.__table__.update()
            .where(
                RefreshToken.user_id == current_user.id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )

    db.commit()

    return MessageResponse(
        message="Logged out successfully"
    )


@router.get(
    "/profile",
    response_model=UserResponse,
)
def get_profile(
    current_user: User = Depends(get_current_user),
) -> User:
    return current_user


@router.put(
    "/profile",
    response_model=UserResponse,
)
def update_profile(
    data: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    update_data = data.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide at least one field to update",
        )

    new_email = update_data.get("email")
    new_phone_number = update_data.get("phone_number")

    conflict_conditions = []

    if new_email and new_email != current_user.email:
        conflict_conditions.append(User.email == new_email)

    if (
        new_phone_number
        and new_phone_number != current_user.phone_number
    ):
        conflict_conditions.append(
            User.phone_number == new_phone_number
        )

    if conflict_conditions:
        statement = select(User).where(
            User.id != current_user.id,
            or_(*conflict_conditions),
        )

        existing_user = db.scalar(statement)

        if existing_user:
            if new_email and existing_user.email == new_email:
                detail = "An account with this email already exists"
            else:
                detail = "An account with this phone number already exists"

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=detail,
            )

    for field_name, value in update_data.items():
        setattr(current_user, field_name, value)

    db.commit()
    db.refresh(current_user)

    return current_user


@router.put(
    "/change-password",
    response_model=MessageResponse,
)
def change_password(
    data: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    if not verify_password(
        data.current_password,
        current_user.hashed_password,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )

    if data.current_password == data.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from the current password",
        )

    current_user.hashed_password = hash_password(
        data.new_password
    )

    db.commit()

    return MessageResponse(
        message="Password changed successfully"
    )
