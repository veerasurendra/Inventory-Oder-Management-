from pathlib import Path
from uuid import uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    UploadFile,
    status,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.dependencies.auth import get_current_user, require_roles
from app.models.auth import User, UserRole
from app.models.product import Product
from app.models.upload import UploadedFile, UploadType
from app.schemas.upload import UploadedFileResponse
from app.service.cache import invalidate_catalog_cache


router = APIRouter(
    prefix="/uploads",
    tags=["File Uploads"],
)


ALLOWED_IMAGE_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}

IMAGE_SIGNATURES = {
    "image/jpeg": (
        lambda content: content.startswith(b"\xff\xd8\xff")
    ),
    "image/png": (
        lambda content: content.startswith(
            b"\x89PNG\r\n\x1a\n"
        )
    ),
    "image/webp": (
        lambda content: (
            len(content) >= 12
            and content[0:4] == b"RIFF"
            and content[8:12] == b"WEBP"
        )
    ),
}


def validate_image(
    file: UploadFile,
    content: bytes,
) -> str:
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File name is required",
        )

    if file.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only JPEG, PNG, and WebP images are allowed",
        )

    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty",
        )

    if len(content) > settings.MAX_UPLOAD_SIZE:
        maximum_mb = (
            settings.MAX_UPLOAD_SIZE
            / (1024 * 1024)
        )

        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File size cannot exceed {maximum_mb:.0f} MB",
        )

    signature_validator = IMAGE_SIGNATURES[
        file.content_type
    ]

    if not signature_validator(content):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded file content is not a valid image",
        )

    return ALLOWED_IMAGE_TYPES[file.content_type]


def save_image(
    content: bytes,
    folder_name: str,
    extension: str,
) -> tuple[str, str, str]:
    upload_directory = (
        Path(settings.UPLOAD_DIR)
        / folder_name
    )

    upload_directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    stored_filename = f"{uuid4().hex}{extension}"

    file_path = (
        upload_directory
        / stored_filename
    )

    file_path.write_bytes(content)

    normalized_path = file_path.as_posix()
    file_url = f"/{normalized_path}"

    return (
        stored_filename,
        normalized_path,
        file_url,
    )


@router.post(
    "/products/{product_id}/image",
    response_model=UploadedFileResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_product_image(
    product_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(
        require_roles(
            UserRole.admin,
            UserRole.staff,
        )
    ),
    db: Session = Depends(get_db),
) -> UploadedFile:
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

    content = await file.read(
        settings.MAX_UPLOAD_SIZE + 1
    )

    extension = validate_image(
        file=file,
        content=content,
    )

    stored_filename, file_path, file_url = save_image(
        content=content,
        folder_name="products",
        extension=extension,
    )

    upload_record = UploadedFile(
        upload_type=UploadType.product_image,
        original_filename=file.filename,
        stored_filename=stored_filename,
        file_path=file_path,
        file_url=file_url,
        content_type=file.content_type or "application/octet-stream",
        file_size=len(content),
        uploaded_by_id=current_user.id,
        product_id=product.id,
    )

    product.product_image = file_url

    db.add(upload_record)
    db.commit()
    db.refresh(upload_record)
    invalidate_catalog_cache()

    await file.close()

    return upload_record


@router.post(
    "/profile-image",
    response_model=UploadedFileResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_profile_image(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UploadedFile:
    content = await file.read(
        settings.MAX_UPLOAD_SIZE + 1
    )

    extension = validate_image(
        file=file,
        content=content,
    )

    stored_filename, file_path, file_url = save_image(
        content=content,
        folder_name="profiles",
        extension=extension,
    )

    upload_record = UploadedFile(
        upload_type=UploadType.profile_image,
        original_filename=file.filename,
        stored_filename=stored_filename,
        file_path=file_path,
        file_url=file_url,
        content_type=file.content_type or "application/octet-stream",
        file_size=len(content),
        uploaded_by_id=current_user.id,
        profile_user_id=current_user.id,
    )

    current_user.profile_image = file_url

    db.add(upload_record)
    db.commit()
    db.refresh(upload_record)

    await file.close()

    return upload_record
