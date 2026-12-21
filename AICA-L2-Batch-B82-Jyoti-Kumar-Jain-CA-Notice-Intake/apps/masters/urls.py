from django.urls import path

from . import views

urlpatterns = [
    path("", views.master_index, name="master_index"),
    path("assessee/<int:pk>/detail/", views.assessee_detail, name="assessee_detail"),
    path("assessee/<int:pk>/<str:kind>/<int:item_id>/remove/", views.assessee_remove, name="assessee_remove"),
    path("upload/<int:pk>/", views.bulk_preview, name="bulk_preview"),
    path("upload/<int:pk>/errors/", views.bulk_errors, name="bulk_errors"),
    path("upload/<int:pk>/commit/", views.bulk_commit, name="bulk_commit"),
    path("upload/<int:pk>/cancel/", views.bulk_cancel, name="bulk_cancel"),
    path("<str:key>/", views.master_list, name="master_list"),
    path("<str:key>/new/", views.master_edit, name="master_new"),
    path("<str:key>/<int:pk>/", views.master_edit, name="master_edit"),
    path("<str:key>/template/", views.bulk_template, name="bulk_template"),
    path("<str:key>/upload/", views.bulk_upload, name="bulk_upload"),
]
