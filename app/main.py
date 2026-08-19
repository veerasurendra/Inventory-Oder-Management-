import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastapi import APIRouter, FastAPI
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.router.auth import router as auth_router
from app.router.category import router as category_router
from app.router.coupon import router as coupon_router
from app.router.inventory import router as inventory_router
from app.router.notification import router as notification_router
from app.router.order import router as order_router
from app.router.payment import router as payment_router
from app.router.product import router as product_router
from app.router.review import router as review_router
from app.router.upload import router as upload_router
from app.router.dashboard import router as dashboard_router



Path(settings.UPLOAD_DIR).mkdir(
    parents=True,
    exist_ok=True,
)

app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description=(
        "Backend API for the Inventory & Order Management System"
    ),
)

app.mount(
    "/uploads",
    StaticFiles(directory=settings.UPLOAD_DIR),
    name="uploads",
)

app.include_router(auth_router)
app.include_router(category_router)
app.include_router(coupon_router)
app.include_router(product_router)
app.include_router(inventory_router)
app.include_router(order_router)
app.include_router(payment_router)
app.include_router(review_router)
app.include_router(notification_router)
app.include_router(dashboard_router)
app.include_router(upload_router)


@app.get(
    "/",
    tags=["Health"],
)
def root() -> dict[str, str]:
    return {
        "message": "Inventory & Order Management API is running"
    }


@app.get(
    "/health",
    tags=["Health"],
)
def health_check() -> dict[str, str]:
    return {
        "status": "healthy"
    }
