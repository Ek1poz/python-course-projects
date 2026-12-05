"""Background tasks for email, reports, and session maintenance."""

from typing import Any

from celery import shared_task
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.core.mail import send_mail
from django.db.models import Count, F, Q
from django.utils import timezone

from .models import Book, Category


@shared_task
def send_order_confirmation(
    recipient_email: str,
    subject: str,
    message: str,
    from_email: str,
) -> None:
    """
    Send an order confirmation email in the background.
    """
    send_mail(
        subject=subject,
        message=message,
        from_email=from_email,
        recipient_list=[recipient_email],
        fail_silently=False,
    )


@shared_task
def generate_reports() -> dict[str, list[dict[str, Any]]]:
    """
    Generate and cache the current book and category report data.
    """
    books = list(
        Book.objects.annotate(total_value=F('price') * F('stock'))
        .filter(Q(stock__lt=5) | Q(price__gt=1000))
        .values('id', 'title', 'category__name', 'total_value')
    )
    for book in books:
        book['total_value'] = str(book['total_value'])

    categories = list(
        Category.objects.annotate(books_count=Count('book'))
        .values('id', 'name', 'books_count')
    )
    reports = {'books': books, 'categories': categories}
    cache.set('reports:catalog', reports, timeout=60 * 60 * 24)
    return reports


@shared_task
def clear_expired_sessions() -> None:
    """
    Remove expired Django sessions from the database.
    """
    Session.objects.filter(expire_date__lt=timezone.now()).delete()
