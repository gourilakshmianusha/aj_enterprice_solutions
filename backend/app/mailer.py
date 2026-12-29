"""Optional e-mail notifications (runs in FastAPI background tasks)."""
import logging
import smtplib
import ssl
from email.message import EmailMessage

from .config import get_settings

log = logging.getLogger("ajes.mail")


def send_mail(to: str, subject: str, body: str, reply_to: str | None = None) -> None:
    s = get_settings()
    if not s.smtp_host or not to:
        log.info("Mail disabled – would send to %s: %s", to, subject)
        return
    msg = EmailMessage()
    msg["From"] = s.smtp_from
    msg["To"] = to
    msg["Subject"] = subject.replace("\n", " ")[:200]
    if reply_to:
        msg["Reply-To"] = reply_to
    msg.set_content(body)
    try:
        if s.smtp_port == 465:
            with smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, context=ssl.create_default_context(),
                                  timeout=20) as smtp:
                if s.smtp_user:
                    smtp.login(s.smtp_user, s.smtp_password)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as smtp:
                if s.smtp_starttls:
                    smtp.starttls(context=ssl.create_default_context())
                if s.smtp_user:
                    smtp.login(s.smtp_user, s.smtp_password)
                smtp.send_message(msg)
    except Exception:  # never let mail failure break a form submission
        log.exception("Failed to send mail to %s", to)


def notify_team(subject: str, body: str, reply_to: str | None = None) -> None:
    send_mail(get_settings().notify_email, subject, body, reply_to)


def acknowledge(to: str, name: str, what: str) -> None:
    s = get_settings()
    if not s.send_acknowledgements:
        return
    send_mail(to, f"We received your {what} – {s.app_name}",
              f"Hello {name},\n\nThank you for reaching out to {s.app_name}. "
              f"We have received your {what} and our team will get back to you shortly.\n\n"
              f"Regards,\n{s.app_name}\n{s.site_url}\n")
