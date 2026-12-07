"""
SMTP email dispatch for verification and password reset emails.
Uses aiosmtplib so sending doesn't block the event loop.
In DEBUG mode with no SMTP credentials configured, emails are logged instead
of sent, so local development / tests don't require a real mailbox.
"""
import logging
from email.message import EmailMessage

import aiosmtplib

from app.config import settings

logger = logging.getLogger(__name__)


async def _send_email(to_email: str, subject: str, html_body: str) -> None:
    if not settings.SMTP_USERNAME or not settings.SMTP_PASSWORD:
        logger.warning("SMTP not configured — logging email instead of sending.")
        logger.info("TO: %s | SUBJECT: %s | BODY: %s", to_email, subject, html_body)
        return

    message = EmailMessage()
    message["From"] = settings.SMTP_FROM_EMAIL or settings.SMTP_USERNAME
    message["To"] = to_email
    message["Subject"] = subject
    message.set_content("Please view this email in an HTML-capable client.")
    message.add_alternative(html_body, subtype="html")

    await aiosmtplib.send(
        message,
        hostname=settings.SMTP_HOST,
        port=settings.SMTP_PORT,
        username=settings.SMTP_USERNAME,
        password=settings.SMTP_PASSWORD,
        start_tls=settings.SMTP_USE_TLS,
    )


async def send_verification_email(to_email: str, name: str, token: str) -> None:
    link = f"{settings.FRONTEND_URL}/verify-email?token={token}"
    subject = "Verify your email — AI Student Scheme Portal"
    body = f"""
    <p>Hi {name},</p>
    <p>Thanks for registering on the AI Student Scheme Portal. Please verify your email
    by clicking the link below:</p>
    <p><a href="{link}">{link}</a></p>
    <p>This link expires in {settings.EMAIL_VERIFICATION_TOKEN_EXPIRE_MINUTES} minutes.</p>
    """
    await _send_email(to_email, subject, body)


async def send_password_reset_email(to_email: str, name: str, token: str) -> None:
    link = f"{settings.FRONTEND_URL}/reset-password?token={token}"
    subject = "Reset your password — AI Student Scheme Portal"
    body = f"""
    <p>Hi {name},</p>
    <p>We received a request to reset your password. Click the link below to proceed:</p>
    <p><a href="{link}">{link}</a></p>
    <p>If you didn't request this, you can safely ignore this email.
    This link expires in {settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES} minutes.</p>
    """
    await _send_email(to_email, subject, body)


async def send_deadline_reminder_email(
    to_email: str, name: str, scheme_title: str, days_left: int, deadline_str: str, application_link: str
) -> None:
    urgency = "today" if days_left == 0 else f"in {days_left} day{'s' if days_left != 1 else ''}"
    subject = f"Reminder: {scheme_title} application deadline is {urgency}"
    body = f"""
    <p>Hi {name},</p>
    <p>This is a reminder that the application deadline for <strong>{scheme_title}</strong>,
    a scheme you're eligible for, is <strong>{urgency}</strong> ({deadline_str}).</p>
    <p><a href="{application_link}">Apply now</a></p>
    <p>Don't miss out — applications typically cannot be submitted after the deadline.</p>
    """
    await _send_email(to_email, subject, body)
