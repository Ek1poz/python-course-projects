from rest_framework.routers import DefaultRouter

from .api_views import BookViewSet, CartViewSet, CategoryViewSet, OrderViewSet

router = DefaultRouter()
router.register('books', BookViewSet, basename='api-book')
router.register('categories', CategoryViewSet, basename='api-category')
router.register('orders', OrderViewSet, basename='api-order')
router.register('cart', CartViewSet, basename='api-cart')

urlpatterns = router.urls
