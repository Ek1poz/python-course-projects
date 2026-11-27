from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView


class IsOwnerOrReadOnly(BasePermission):
    """
    Allow safe access to everyone and changes only to an object's owner.
    """

    def has_object_permission(
        self, request: Request, view: APIView, obj: object
    ) -> bool:
        """Check whether the requesting user owns the object."""
        if request.method in SAFE_METHODS:
            return True
        return getattr(obj, 'user_id', None) == request.user.pk
