from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.category import CategoryStatus


class CategoryCreateRequest(BaseModel):
    name: str = Field(
        min_length=2,
        max_length=100,
        examples=["Electronics"],
    )

    description: str | None = Field(
        default=None,
        max_length=1000,
        examples=["Electronic devices and accessories"],
    )

    status: CategoryStatus = CategoryStatus.active

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned_value = " ".join(value.strip().split())

        if len(cleaned_value) < 2:
            raise ValueError(
                "Category name must contain at least 2 characters"
            )

        return cleaned_value

    @field_validator("description")
    @classmethod
    def clean_description(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        cleaned_value = value.strip()

        return cleaned_value or None


class CategoryUpdateRequest(BaseModel):
    name: str | None = Field(
        default=None,
        min_length=2,
        max_length=100,
    )

    description: str | None = Field(
        default=None,
        max_length=1000,
    )

    status: CategoryStatus | None = None

    @field_validator("name")
    @classmethod
    def clean_name(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        cleaned_value = " ".join(value.strip().split())

        if len(cleaned_value) < 2:
            raise ValueError(
                "Category name must contain at least 2 characters"
            )

        return cleaned_value

    @field_validator("description")
    @classmethod
    def clean_description(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        cleaned_value = value.strip()

        return cleaned_value or None


class CategoryResponse(BaseModel):
    id: int
    name: str
    description: str | None
    status: CategoryStatus
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(
        from_attributes=True,
    )


class CategoryListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[CategoryResponse]