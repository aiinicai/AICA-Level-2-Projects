from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views

urlpatterns = [
    path("login/", views.CALoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("password/", views.change_password, name="change_password"),
    path("users/", views.user_list, name="user_list"),
    path("users/new/", views.user_edit, name="user_new"),
    path("users/<int:pk>/", views.user_edit, name="user_edit"),
    path("users/<int:pk>/unlock/", views.user_unlock, name="user_unlock"),
    path("users/<int:pk>/grants/add/", views.grant_add, name="grant_add"),
    path("users/<int:pk>/grants/<int:grant_id>/remove/", views.grant_remove, name="grant_remove"),
    path("login-history/", views.login_history, name="login_history"),
    path("substitutes/", views.substitute_list, name="substitute_list"),
    path("substitutes/<int:pk>/delete/", views.substitute_delete, name="substitute_delete"),
]
