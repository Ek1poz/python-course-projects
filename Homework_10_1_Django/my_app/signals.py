"""Cache invalidation handlers for catalog model changes."""

from django.core.cache import cache
from django.db import models, transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import Book, Category


@receiver(post_save, sender=Book)
@receiver(post_delete, sender=Book)
@receiver(post_save, sender=Category)
@receiver(post_delete, sender=Category)
def invalidate_catalog_cache(
    sender: type[models.Model], **kwargs: object
) -> None:
    """
    Clear cached catalog pages and book details after catalog changes.
    """
    transaction.on_commit(cache.clear)
