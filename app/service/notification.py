from sqlalchemy import select

from app.core.database import SessionLocal
from app.models.auth import User, UserRole
from app.models.notification import (
    Notification,
    NotificationType,
)
from app.service.email import send_bulk_email


def create_notification(
    user_id: int,
    notification_type: NotificationType,
    title: str,
    message: str,
    order_id: int | None = None,
    product_id: int | None = None,
) -> None:
    with SessionLocal() as db:
        notification = Notification(
            user_id=user_id,
            notification_type=notification_type,
            title=title,
            message=message,
            order_id=order_id,
            product_id=product_id,
        )

        db.add(notification)
        db.commit()


def create_management_notifications(
    notification_type: NotificationType,
    title: str,
    message: str,
    order_id: int | None = None,
    product_id: int | None = None,
) -> None:
    with SessionLocal() as db:
        user_ids = list(
            db.scalars(
                select(User.id).where(
                    User.role.in_(
                        [
                            UserRole.admin,
                            UserRole.staff,
                        ]
                    ),
                    User.is_active.is_(True),
                    User.is_deleted.is_(False),
                )
            ).all()
        )

        notifications = [
            Notification(
                user_id=user_id,
                notification_type=notification_type,
                title=title,
                message=message,
                order_id=order_id,
                product_id=product_id,
            )
            for user_id in user_ids
        ]

        if notifications:
            db.add_all(notifications)
            db.commit()


def send_management_email(
    subject: str,
    body: str,
) -> None:
    with SessionLocal() as db:
        recipients = list(
            db.scalars(
                select(User.email).where(
                    User.role.in_(
                        [
                            UserRole.admin,
                            UserRole.staff,
                        ]
                    ),
                    User.is_active.is_(True),
                    User.is_deleted.is_(False),
                )
            ).all()
        )

    send_bulk_email(
        recipients=recipients,
        subject=subject,
        body=body,
    )
