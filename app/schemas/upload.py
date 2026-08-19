from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.upload import UploadType


class UploadedFileResponse(BaseModel):
    id: int
    upload_type: UploadType
    original_filename: str
    stored_filename: str
    file_url: str
    content_type: str
    file_size: int
    uploaded_by_id: int
    product_id: int | None
    profile_user_id: int | None
    created_at: datetime

    model_config = ConfigDict(
        from_attributes=True,
    )