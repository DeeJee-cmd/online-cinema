import logging
import os
import smtplib
from email.message import EmailMessage
from urllib.parse import quote

logger = logging.getLogger(__name__)

SMTP_HOST = os.getenv("SMTP_HOST")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")
EMAIL_FROM = os.getenv("EMAIL_FROM", "noreply@example.com")
APP_URL = os.getenv("APP_URL", "http://127.0.0.1:8000")


def send_email(to_email: str, subject: str, body: str) -> None:
    if not SMTP_HOST:
        logger.warning("Email to %s | %s\n%s", to_email, subject, body)
        return

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = EMAIL_FROM
    message["To"] = to_email
    message.set_content(body)

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as server:
            if SMTP_USER:
                server.starttls()
                server.login(SMTP_USER, SMTP_PASSWORD or "")
            server.send_message(message)
    except (smtplib.SMTPException, OSError):
        logger.exception("Failed to send email to %s", to_email)


def send_activation_email(email: str, token: str) -> None:
    link = f"{APP_URL}/activate?email={quote(email)}&token={quote(token)}"
    send_email(
        email,
        "Account activation",
        f"Activate your account: {link}\n\nToken: {token}",
    )


def send_password_reset_email(email: str, token: str) -> None:
    link = (
        f"{APP_URL}/reset-password?email={quote(email)}&token={quote(token)}"
    )
    send_email(
        email,
        "Password reset",
        f"Reset your password: {link}\n\nToken: {token}",
    )
