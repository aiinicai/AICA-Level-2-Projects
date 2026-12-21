from django.urls import path

from . import views

urlpatterns = [
    path("", views.search, name="vault_search"),
    path("browse/", views.browse, name="vault_browse"),
    path("file/<int:pk>/", views.open_version, name="vault_open"),
    path("file/<int:pk>/access/", views.access_log, name="vault_access"),
]
