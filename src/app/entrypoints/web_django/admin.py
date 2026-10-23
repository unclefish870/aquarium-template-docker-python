"""Django's admin (UI-04): the accounts, and in the dev container the reference data.

Only administrators (`is_staff`) open it; its site is admin_site.py.
"""

from typing import TYPE_CHECKING  # aquarium:block reference-db

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.http import HttpRequest  # aquarium:block reference-db

from app.entrypoints.web_django.models import (
    Account,
    MediaType,  # aquarium:block reference-db
)
from app.entrypoints.web_django.site import site  # aquarium:block reference-db

admin.site.register(Account, UserAdmin)


# aquarium:begin block reference-db
# The admin's classes are generic only in django-stubs; at runtime they take no type.
if TYPE_CHECKING:
    _MediaTypeAdmin = admin.ModelAdmin[MediaType]
else:
    _MediaTypeAdmin = admin.ModelAdmin


@admin.register(MediaType)
class MediaTypeAdmin(_MediaTypeAdmin):
    """The reference data: read-only, writable in the dev container only (DAT-09)."""

    list_display = ("extension", "media_type")
    search_fields = ("extension", "media_type")

    def has_add_permission(self, request: HttpRequest) -> bool:
        """Only in the dev container."""
        return _development(request)

    def has_change_permission(self, request: HttpRequest, obj: MediaType | None = None) -> bool:  # noqa: ARG002
        """Only in the dev container."""
        return _development(request)

    def has_delete_permission(self, request: HttpRequest, obj: MediaType | None = None) -> bool:  # noqa: ARG002
        """Only in the dev container."""
        return _development(request)


def _development(request: HttpRequest) -> bool:
    return site(request).app.paths.development


# aquarium:end block reference-db
