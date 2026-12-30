"""Root URL configuration for the makerspace catalog."""

from django.contrib import admin
from django.urls import include, path

from makerspace import urls

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include(urls)),
]
