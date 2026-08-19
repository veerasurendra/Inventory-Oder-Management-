from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.auth import UserRole


class RegisterRequest(BaseModel):
    full_name: str = Field(
        min_length=2,
        max_length=100,
        examples=["Surendra Kumar"],
    )

    email: EmailStr = Field(
        examples=["surendra@example.com"],
    )

    phone_number: str | None = Field(
        default=None,
        min_length=10,
        max_length=20,
        examples=["9876543210"],
    )

    password: str = Field(
        min_length=8,
        max_length=72,
        examples=["Password@123"],
    )

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, value: str) -> str:
        return " ".join(value.strip().split())

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()

    @field_validator("phone_number")
    @classmethod
    def clean_phone_number(cls, value: str | None) -> str | None:
        if value is None:
            return None

        cleaned_value = value.strip()

        if not cleaned_value:
            return None

        allowed_value = cleaned_value.replace("+", "").replace("-", "").replace(" ", "")

        if not allowed_value.isdigit():
            raise ValueError(
                "Phone number can contain only digits, spaces, hyphens, and +"
            )

        return cleaned_value


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(
        default=None,
        min_length=2,
        max_length=100,
    )

    email: EmailStr | None = None

    phone_number: str | None = Field(
        default=None,
        min_length=10,
        max_length=20,
    )

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, value: str | None) -> str | None:
        if value is None:
            return None

        return " ".join(value.strip().split())

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr | None) -> str | None:
        if value is None:
            return None

        return str(value).strip().lower()

    @field_validator("phone_number")
    @classmethod
    def clean_phone_number(cls, value: str | None) -> str | None:
        if value is None:
            return None

        cleaned_value = value.strip()

        if not cleaned_value:
            return None

        allowed_value = cleaned_value.replace("+", "").replace("-", "").replace(" ", "")

        if not allowed_value.isdigit():
            raise ValueError(
                "Phone number can contain only digits, spaces, hyphens, and +"
            )

        return cleaned_value


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(
        min_length=8,
        max_length=72,
    )

    new_password: str = Field(
        min_length=8,
        max_length=72,
    )

    confirm_password: str = Field(
        min_length=8,
        max_length=72,
    )

    @field_validator("confirm_password")
    @classmethod
    def passwords_must_match(
        cls,
        confirm_password: str,
        info,
    ) -> str:
        new_password = info.data.get("new_password")

        if new_password and confirm_password != new_password:
            raise ValueError(
                "New password and confirm password do not match"
            )

        return confirm_password


class UserResponse(BaseModel):
    id: int
    full_name: str
    email: EmailStr
    phone_number: str | None
    role: UserRole
    profile_image: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

class AdminCreateUserRequest(BaseModel):
    full_name: str = Field(
        min_length=2,
        max_length=100,
    )

    email: EmailStr

    phone_number: str | None = Field(
        default=None,
        min_length=10,
        max_length=20,
    )

    password: str = Field(
        min_length=8,
        max_length=72,
    )

    role: UserRole

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, value: str) -> str:
        return " ".join(value.strip().split())

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()

    @field_validator("role")
    @classmethod
    def validate_role(cls, value: UserRole) -> UserRole:
        if value not in {UserRole.admin, UserRole.staff}:
            raise ValueError(
                "The role must be either admin or staff"
            )

        return value

class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str | None = None
    token_type: str = "bearer"


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(
        min_length=20,
    )


class LogoutRequest(BaseModel):
    refresh_token: str | None = None


class MessageResponse(BaseModel):
    message: str
