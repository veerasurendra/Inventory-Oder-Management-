from datetime import datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


class ReviewCreateRequest(BaseModel):
    product_id: int = Field(
        gt=0,
        examples=[1],
    )

    order_id: int = Field(
        gt=0,
        examples=[1],
    )

    rating: int = Field(
        ge=1,
        le=5,
        examples=[5],
    )

    review: str | None = Field(
        default=None,
        max_length=2000,
        examples=["Excellent product and good quality."],
    )

    @field_validator("review")
    @classmethod
    def clean_review(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        cleaned_value = value.strip()

        return cleaned_value or None


class ReviewUpdateRequest(BaseModel):
    rating: int | None = Field(
        default=None,
        ge=1,
        le=5,
    )

    review: str | None = Field(
        default=None,
        max_length=2000,
    )

    @field_validator("review")
    @classmethod
    def clean_review(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        cleaned_value = value.strip()

        return cleaned_value or None


class ReviewCustomerResponse(BaseModel):
    id: int
    full_name: str

    model_config = ConfigDict(
        from_attributes=True,
    )


class ReviewResponse(BaseModel):
    id: int
    product_id: int
    customer_id: int
    order_id: int
    rating: int
    review: str | None
    created_at: datetime
    updated_at: datetime
    customer: ReviewCustomerResponse

    model_config = ConfigDict(
        from_attributes=True,
    )


class ProductReviewsResponse(BaseModel):
    product_id: int
    product_name: str
    average_rating: float
    total_reviews: int
    page: int
    page_size: int
    reviews: list[ReviewResponse]