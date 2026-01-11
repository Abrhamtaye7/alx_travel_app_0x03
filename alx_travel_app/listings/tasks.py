from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail

@shared_task
def send_booking_confirmation_email(to_email: str, booking_reference: str) -> None:
    """
    Sends a booking confirmation email to the guest asynchronously.

    Args:
        to_email: Recipient email address (guest).
        booking_reference: Any identifier you want to show (e.g., booking id/uuid).
    """
    subject = "Booking Confirmation"
    message = (
        "Your booking has been received and confirmed.\n\n"
        f"Booking reference: {booking_reference}\n\n"
        "Thank you for using ALX Travel App."
    )

    send_mail(
        subject=subject,
        message=message,
        from_email=getattr(settings, "DEFAULT_FROM_EMAIL", None),
        recipient_list=[to_email],
        fail_silently=False,
    )