from email.message import EmailMessage
import logging
import smtplib

from app.core.config import settings


logger = logging.getLogger(__name__)


def is_email_configured() -> bool:
    return bool(
        settings.SMTP_HOST
        and settings.SMTP_FROM_EMAIL
    )


def send_email(
    recipient: str,
    subject: str,
    body: str,
) -> bool:
    smtp_host = settings.SMTP_HOST
    smtp_from_email = settings.SMTP_FROM_EMAIL

    if not smtp_host or not smtp_from_email:
        logger.info(
            "Email skipped because SMTP is not configured: %s",
            subject,
        )
        return False

    message = EmailMessage()
    message["From"] = smtp_from_email
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)

    try:
        with smtplib.SMTP(
            smtp_host,
            settings.SMTP_PORT,
            timeout=10,
        ) as smtp:
            if settings.SMTP_USE_TLS:
                smtp.starttls()

            if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                smtp.login(
                    settings.SMTP_USERNAME,
                    settings.SMTP_PASSWORD,
                )

            smtp.send_message(message)

    except Exception:
        logger.exception(
            "Failed to send email to %s",
            recipient,
        )
        return False

    return True


def send_bulk_email(
    recipients: list[str],
    subject: str,
    body: str,
) -> None:
    for recipient in recipients:
        send_email(
            recipient=recipient,
            subject=subject,
            body=body,
        )
