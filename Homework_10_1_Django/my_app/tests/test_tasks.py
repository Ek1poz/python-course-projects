"""Tests for asynchronous application tasks."""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.utils import timezone

from my_app.tasks import (
    clear_expired_sessions,
    generate_reports,
    send_order_confirmation,
)
from my_app.tests.factories import BookFactory, CategoryFactory

pytestmark = pytest.mark.django_db


def test_send_order_confirmation_sends_email() -> None:
    """
    Send an order confirmation using the Django email backend.
    """
    with patch('my_app.tasks.send_mail') as send_mail:
        send_order_confirmation.run(
            'reader@example.com',
            'Order received',
            'Your order was received.',
            'store@example.com',
        )

    send_mail.assert_called_once_with(
        subject='Order received',
        message='Your order was received.',
        from_email='store@example.com',
        recipient_list=['reader@example.com'],
        fail_silently=False,
    )


def test_generate_reports_caches_report_data() -> None:
    """
    Cache generated books and category reports for later use.
    """
    category = CategoryFactory(name='Science')
    book = BookFactory(
        category=category,
        price=Decimal('12.50'),
        stock=2,
    )

    reports = generate_reports.run()

    assert reports['books'][0]['id'] == book.pk
    assert reports['books'][0]['total_value'] == '25'
    assert reports['categories'][0]['books_count'] == 1
    assert cache.get('reports:catalog') == reports


def test_clear_expired_sessions_removes_expired_rows() -> None:
    """
    Remove sessions whose expiration time has passed.
    """
    session = Session.objects.create(
        session_key='expired-session',
        session_data='',
        expire_date=timezone.now() - timedelta(days=1),
    )

    clear_expired_sessions.run()

    assert not Session.objects.filter(pk=session.pk).exists()
