from django.db.models import Count, QuerySet
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import (
    AllowAny,
    BasePermission,
    IsAdminUser,
    IsAuthenticated,
)
from rest_framework.request import Request
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema

from .api_filters import BookFilter
from .api_permissions import IsOwnerOrReadOnly
from .api_serializers import (
    BookSerializer,
    CartAddSerializer,
    CartRemoveSerializer,
    CartSerializer,
    CategorySerializer,
    OrderSerializer,
)
from .cart import Cart
from .models import Book, Category, Order


class AdminWriteViewSetMixin:
    """
    Keep catalog reads public and restrict writes to administrators.
    """

    def get_permissions(self) -> list[BasePermission]:
        """
        Choose permissions according to whether the request changes data.
        """
        permission_class = (
            AllowAny if self.request.method in ('GET', 'HEAD', 'OPTIONS')
            else IsAdminUser
        )
        return [permission_class()]


class BookViewSet(AdminWriteViewSetMixin, viewsets.ModelViewSet):
    """
    List and manage books with filtering, search, and ordering.
    """
    queryset = Book.objects.select_related('category').all()
    serializer_class = BookSerializer
    filterset_class = BookFilter
    filter_backends = (DjangoFilterBackend,
                       filters.SearchFilter, filters.OrderingFilter)
    search_fields = ('title', 'author', 'description')
    ordering_fields = ('title', 'author', 'price', 'stock')
    ordering = ('id',)


class CategoryViewSet(AdminWriteViewSetMixin, viewsets.ModelViewSet):
    """
    List and manage categories with their book counts.
    """
    serializer_class = CategorySerializer
    queryset = Category.objects.annotate(books_count=Count('book')).order_by('id')


class OrderViewSet(viewsets.ModelViewSet):
    """
    Create orders from the session cart and expose only owned orders.
    """
    serializer_class = OrderSerializer
    queryset = Order.objects.none()
    permission_classes = (IsAuthenticated, IsOwnerOrReadOnly)

    def get_queryset(self) -> QuerySet[Order, Order]:
        """
        Return the current user's orders, or all orders for an admin.
        """
        if getattr(self, 'swagger_fake_view', False):
            return self.queryset
        queryset = Order.objects.prefetch_related('items__book__category')
        if self.request.user.is_staff:
            return queryset
        return queryset.filter(user=self.request.user)


class CartViewSet(viewsets.ViewSet):
    """
    Manage the current user's session-based shopping cart.
    """
    permission_classes = (IsAuthenticated,)
    serializer_class = CartSerializer

    def list(self, request: Request) -> Response:
        """
        Return the current cart contents and total.
        """
        cart = Cart(request)
        items = list(cart)
        return Response(CartSerializer({
            'items': items,
            'total_price': cart.get_total_price(),
        }).data)

    @action(detail=False, methods=('post',))
    @extend_schema(request=CartAddSerializer, responses=CartSerializer)
    def add(self, request: Request) -> Response:
        """
        Add a book to the cart or replace its quantity.
        """
        serializer = CartAddSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        Cart(request).add(
            data['book'],
            data['quantity'],
            override_quantity=data['override'],
        )
        return self.list(request)

    @action(detail=False, methods=('post',))
    @extend_schema(request=CartRemoveSerializer, responses=CartSerializer)
    def remove(self, request: Request) -> Response:
        """
        Remove a book from the cart.
        """
        serializer = CartRemoveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        Cart(request).remove(serializer.validated_data['book'])
        return self.list(request)

    @action(detail=False, methods=('delete', 'post'))
    @extend_schema(request=None, responses={204: None})
    def clear(self, request: Request) -> Response:
        """
        Remove every item from the cart.
        """
        Cart(request).clear()
        return Response(status=status.HTTP_204_NO_CONTENT)
