from decimal import Decimal

from rest_framework import serializers

from .models import Book, Category, Order, OrderItem


class CategorySerializer(serializers.ModelSerializer):
    """
    Serialize category details and book count.
    """
    books_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Category
        fields = ('id', 'name', 'slug', 'books_count')
        read_only_fields = ('id', 'books_count')


class BookSerializer(serializers.ModelSerializer):
    """
    Serialize a book with its category.
    """
    category = CategorySerializer(read_only=True)
    category_id = serializers.PrimaryKeyRelatedField(
        source='category', queryset=Category.objects.all(), write_only=True
    )

    class Meta:
        model = Book
        fields = (
            'id', 'category', 'category_id', 'title', 'author', 'price',
            'description', 'stock',
        )
        read_only_fields = ('id',)


class OrderItemSerializer(serializers.ModelSerializer):
    """
    Serialize an order item with its book details.
    """
    book = BookSerializer(read_only=True)
    cost = serializers.SerializerMethodField()

    class Meta:
        model = OrderItem
        fields = ('id', 'book', 'price', 'quantity', 'cost')
        read_only_fields = fields

    def get_cost(self, item: OrderItem) -> Decimal:
        """Return the extended price for an order item."""
        return item.get_cost()


class OrderSerializer(serializers.ModelSerializer):
    """
    Serialize an order and its nested items; create from the session cart.
    """
    items = OrderItemSerializer(many=True, read_only=True)
    total_cost = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = (
            'id', 'first_name', 'last_name', 'email', 'created_at', 'paid',
            'items', 'total_cost',
        )
        read_only_fields = ('id', 'created_at', 'paid', 'items', 'total_cost')

    def get_total_cost(self, order: Order) -> Decimal:
        """
        Return the total cost of the order's items.
        """
        return order.get_total_cost()

    def create(self, validated_data: dict) -> Order:
        """
        Create an order and items from the authenticated user's cart.
        """
        from django.db import transaction

        from .cart import Cart

        request = self.context['request']
        cart = Cart(request)
        cart_data = cart.cart.copy()
        if not cart_data:
            raise serializers.ValidationError({'cart': 'The cart is empty.'})

        try:
            quantities = {
                int(book_id): item['quantity']
                for book_id, item in cart_data.items()
                if isinstance(item, dict)
            }
        except (KeyError, TypeError, ValueError) as error:
            raise serializers.ValidationError(
                {'cart': 'The cart contains invalid items.'}
            ) from error

        if len(quantities) != len(cart_data) or any(
            isinstance(quantity, bool)
            or not isinstance(quantity, int)
            or quantity < 1
            for quantity in quantities.values()
        ):
            raise serializers.ValidationError(
                {'cart': 'The cart contains invalid items.'}
            )

        books = Book.objects.in_bulk(quantities)
        if len(books) != len(quantities):
            raise serializers.ValidationError(
                {'cart': 'A book in the cart is no longer available.'}
            )

        with transaction.atomic():
            order = Order.objects.create(user=request.user, **validated_data)
            OrderItem.objects.bulk_create([
                OrderItem(
                    order=order,
                    book=books[book_id],
                    price=books[book_id].price,
                    quantity=quantity,
                )
                for book_id, quantity in quantities.items()
            ])
        cart.clear()
        return order


class CartItemSerializer(serializers.Serializer):
    """
    Serialize a session cart item with nested book details.
    """
    book = BookSerializer(read_only=True)
    quantity = serializers.IntegerField(read_only=True)
    price = serializers.DecimalField(max_digits=8, decimal_places=2, read_only=True)
    total_price = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True
    )


class CartSerializer(serializers.Serializer):
    """
    Serialize the session cart and its items.
    """
    items = CartItemSerializer(many=True, read_only=True)
    total_price = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True
    )


class CartAddSerializer(serializers.Serializer):
    """
    Validate adding or updating an item in the cart.
    """
    book_id = serializers.PrimaryKeyRelatedField(
        source='book', queryset=Book.objects.all()
    )
    quantity = serializers.IntegerField(min_value=1, required=False, default=1)
    override = serializers.BooleanField(required=False, default=False)


class CartRemoveSerializer(serializers.Serializer):
    """
    Validate a book ID for removal from the cart.
    """
    book_id = serializers.PrimaryKeyRelatedField(
        source='book', queryset=Book.objects.all()
    )
