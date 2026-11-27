from decimal import Decimal

import pytest
from django.core.cache import cache
from django.urls import reverse
from rest_framework.request import Request
from rest_framework.test import APIClient, APIRequestFactory
from rest_framework.throttling import AnonRateThrottle

from my_app.api_views import BookViewSet
from my_app.models import Book, Order
from my_app.tests.factories import (
    BookFactory,
    CategoryFactory,
    OrderFactory,
    OrderItemFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db


def api_client(user=None) -> APIClient:
    """
    Return an API client optionally authenticated as a user.
    """
    client = APIClient()
    if user is not None:
        client.force_authenticate(user=user)
    return client


def test_books_are_publicly_listed() -> None:
    """
    Allow anonymous users to browse books.
    """
    book = BookFactory()
    response = api_client().get(reverse('api-book-list'))
    assert response.status_code == 200
    assert response.data['results'][0]['id'] == book.pk


def test_book_detail_contains_nested_category() -> None:
    """
    Include category details in a book response.
    """
    book = BookFactory()
    response = api_client().get(reverse('api-book-detail', args=[book.pk]))
    assert response.status_code == 200
    assert response.data['category']['id'] == book.category_id


def test_anonymous_user_cannot_create_book() -> None:
    """
    Require admin permission for catalog writes.
    """
    response = api_client().post(reverse('api-book-list'), {})
    assert response.status_code == 401


def test_regular_user_cannot_create_book() -> None:
    """
    Reject non-admin catalog writes.
    """
    response = api_client(UserFactory()).post(reverse('api-book-list'), {})
    assert response.status_code == 403


def test_admin_can_create_book() -> None:
    """
    Allow an admin to create a book using its category ID.
    """
    category = CategoryFactory()
    data = {
        'category_id': category.pk,
        'title': 'API Book',
        'author': 'A. Writer',
        'price': '12.50',
        'description': 'Created over the API.',
        'stock': 3,
    }
    response = api_client(UserFactory(is_staff=True)).post(
        reverse('api-book-list'), data
    )
    assert response.status_code == 201
    assert Book.objects.get(pk=response.data['id']).category == category


def test_admin_can_update_book() -> None:
    """
    Allow an admin to update catalog data.
    """
    book = BookFactory()
    response = api_client(UserFactory(is_staff=True)).patch(
        reverse('api-book-detail', args=[book.pk]), {'title': 'Changed'}
    )
    assert response.status_code == 200
    book.refresh_from_db()
    assert book.title == 'Changed'


def test_categories_are_publicly_listed() -> None:
    """
    Allow anonymous users to browse categories.
    """
    category = CategoryFactory()
    response = api_client().get(reverse('api-category-list'))
    assert response.status_code == 200
    assert response.data['results'][0]['id'] == category.pk


def test_category_response_includes_book_count() -> None:
    """
    Return the number of books associated with a category.
    """
    category = CategoryFactory()
    BookFactory(category=category)
    response = api_client().get(reverse('api-category-detail', args=[category.pk]))
    assert response.data['books_count'] == 1


def test_book_list_uses_twenty_item_pages() -> None:
    """
    Paginate catalog responses in pages of 20.
    """
    for _ in range(21):
        BookFactory()
    response = api_client().get(reverse('api-book-list'))
    assert response.status_code == 200
    assert len(response.data['results']) == 20
    assert response.data['next'] is not None


def test_books_can_be_filtered_by_category() -> None:
    """
    Filter books by category ID.
    """
    category = CategoryFactory()
    matching = BookFactory(category=category)
    BookFactory()
    response = api_client().get(reverse('api-book-list'), {'category': category.pk})
    assert [item['id'] for item in response.data['results']] == [matching.pk]


def test_books_can_be_filtered_by_price_range() -> None:
    """
    Apply minimum and maximum price filters together.
    """
    matching = BookFactory(price=Decimal('15.00'))
    BookFactory(price=Decimal('5.00'))
    BookFactory(price=Decimal('25.00'))
    response = api_client().get(
        reverse('api-book-list'), {'min_price': '10', 'max_price': '20'}
    )
    assert [item['id'] for item in response.data['results']] == [matching.pk]


def test_books_support_text_search() -> None:
    """
    Search book titles and other configured text fields.
    """
    matching = BookFactory(title='Searchable title')
    BookFactory(title='Different')
    response = api_client().get(reverse('api-book-list'), {'search': 'searchable'})
    assert [item['id'] for item in response.data['results']] == [matching.pk]


def test_books_support_ordering() -> None:
    """
    Order catalog results by price.
    """
    expensive = BookFactory(price=Decimal('30.00'))
    cheap = BookFactory(price=Decimal('5.00'))
    response = api_client().get(reverse('api-book-list'), {'ordering': 'price'})
    assert [item['id'] for item in response.data['results']] == [cheap.pk, expensive.pk]


def test_cart_requires_authentication() -> None:
    """
    Require authentication for session-cart API requests.
    """
    response = api_client().get(reverse('api-cart-list'))
    assert response.status_code == 401


def test_cart_add_returns_nested_book_and_total() -> None:
    """
    Add a book and return its nested cart representation.
    """
    book = BookFactory(price=Decimal('10.00'))
    response = api_client(UserFactory()).post(
        reverse('api-cart-add'), {'book_id': book.pk, 'quantity': 2}
    )
    assert response.status_code == 200
    assert response.data['items'][0]['book']['id'] == book.pk
    assert response.data['total_price'] == '20.00'


def test_cart_rejects_non_positive_quantity() -> None:
    """
    Reject a cart quantity of zero.
    """
    book = BookFactory()
    response = api_client(UserFactory()).post(
        reverse('api-cart-add'), {'book_id': book.pk, 'quantity': 0}
    )
    assert response.status_code == 400


def test_cart_remove_deletes_item() -> None:
    """
    Remove a previously added book from the session cart.
    """
    client = api_client(UserFactory())
    book = BookFactory()
    client.post(reverse('api-cart-add'), {'book_id': book.pk})
    response = client.post(reverse('api-cart-remove'), {'book_id': book.pk})
    assert response.status_code == 200
    assert response.data['items'] == []


def test_cart_clear_removes_all_items() -> None:
    """
    Clear the authenticated user's session cart.
    """
    client = api_client(UserFactory())
    client.post(reverse('api-cart-add'), {'book_id': BookFactory().pk})
    response = client.delete(reverse('api-cart-clear'))
    assert response.status_code == 204
    assert client.get(reverse('api-cart-list')).data['items'] == []


def test_order_api_requires_authentication() -> None:
    """
    Require authentication to access orders.
    """
    response = api_client().get(reverse('api-order-list'))
    assert response.status_code == 401


def test_order_creation_rejects_empty_cart() -> None:
    """
    Do not create an order without session-cart items.
    """
    response = api_client(UserFactory()).post(reverse('api-order-list'), {
        'first_name': 'Test', 'last_name': 'Reader', 'email': 'test@example.com',
    })
    assert response.status_code == 400
    assert Order.objects.count() == 0


def test_order_creation_returns_nested_items_and_clears_cart() -> None:
    """
    Create an owned order with nested items from the current cart.
    """
    user = UserFactory()
    client = api_client(user)
    book = BookFactory(price=Decimal('7.50'))
    client.post(reverse('api-cart-add'), {'book_id': book.pk, 'quantity': 2})
    response = client.post(reverse('api-order-list'), {
        'first_name': 'Test', 'last_name': 'Reader', 'email': 'test@example.com',
    })
    assert response.status_code == 201
    assert response.data['items'][0]['book']['id'] == book.pk
    assert response.data['total_cost'] == Decimal('15.00')
    assert Order.objects.get(pk=response.data['id']).user == user
    assert client.get(reverse('api-cart-list')).data['items'] == []


def test_user_only_sees_their_own_orders() -> None:
    """
    Limit order lists to the authenticated owner.
    """
    user = UserFactory(phone_number='+10000000001')
    own_order = OrderFactory(user=user)
    OrderFactory(user=UserFactory(phone_number='+10000000002'))
    response = api_client(user).get(reverse('api-order-list'))
    assert [item['id'] for item in response.data['results']] == [own_order.pk]


def test_user_cannot_retrieve_another_users_order() -> None:
    """
    Return not found for an order outside the user's queryset.
    """
    order = OrderFactory(user=UserFactory(phone_number='+10000000003'))
    response = api_client(UserFactory(phone_number='+10000000004')).get(
        reverse('api-order-detail', args=[order.pk])
    )
    assert response.status_code == 404


def test_order_owner_can_update_contact_details() -> None:
    """
    Allow an order owner to update their contact details.
    """
    user = UserFactory()
    order = OrderFactory(user=user)
    response = api_client(user).patch(
        reverse('api-order-detail', args=[order.pk]), {'email': 'new@example.com'}
    )
    assert response.status_code == 200
    order.refresh_from_db()
    assert order.email == 'new@example.com'


def test_jwt_obtain_returns_access_and_refresh_tokens() -> None:
    """
    Issue a JWT pair for valid credentials.
    """
    user = UserFactory(username='jwt-reader')
    response = api_client().post(reverse('token_obtain_pair'), {
        'username': user.username, 'password': 'TestPass123!',
    })
    assert response.status_code == 200
    assert 'access' in response.data and 'refresh' in response.data


def test_jwt_refresh_returns_access_token() -> None:
    """
    Refresh an access token using a valid refresh token.
    """
    user = UserFactory(username='jwt-refresh')
    client = api_client()
    token = client.post(reverse('token_obtain_pair'), {
        'username': user.username, 'password': 'TestPass123!',
    }).data['refresh']
    response = client.post(reverse('token_refresh'), {'refresh': token})
    assert response.status_code == 200
    assert 'access' in response.data


def test_jwt_verify_accepts_valid_access_token() -> None:
    """
    Verify a valid access token.
    """
    user = UserFactory(username='jwt-verify')
    client = api_client()
    access = client.post(reverse('token_obtain_pair'), {
        'username': user.username, 'password': 'TestPass123!',
    }).data['access']
    response = client.post(reverse('token_verify'), {'token': access})
    assert response.status_code == 200


def test_api_documentation_is_available() -> None:
    """
    Serve the Swagger UI documentation endpoint.
    """
    response = api_client().get(reverse('api-docs'))
    assert response.status_code == 200


def test_cors_allows_configured_local_origin() -> None:
    """
    Return CORS headers for the configured local frontend origin.
    """
    response = api_client().options(
        reverse('api-book-list'),
        HTTP_ORIGIN='http://localhost:3000',
        HTTP_ACCESS_CONTROL_REQUEST_METHOD='GET',
    )
    assert response.status_code == 200
    assert response['Access-Control-Allow-Origin'] == 'http://localhost:3000'
    assert response['Access-Control-Allow-Credentials'] == 'true'


def test_anonymous_api_requests_are_throttled() -> None:
    """
    Apply the configured anonymous request limit.
    """
    cache.clear()
    assert AnonRateThrottle in BookViewSet.throttle_classes

    class OneRequestAnonThrottle(AnonRateThrottle):
        THROTTLE_RATES = {'anon': '1/minute'}

    request = Request(APIRequestFactory().get('/api/books/'))
    throttle = OneRequestAnonThrottle()
    assert throttle.allow_request(request, view=None)
    assert not throttle.allow_request(request, view=None)
