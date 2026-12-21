from django.urls import include, path

urlpatterns = [
    path("", include("apps.dashboard.urls")),
    path("accounts/", include("apps.accounts.urls")),
    path("audit/", include("apps.audit.urls")),
    path("masters/", include("apps.masters.urls")),
    path("cases/", include("apps.cases.urls")),
    path("tasks/", include("apps.tasks.urls")),
    path("intake/", include("apps.intake.urls")),
    path("vault/", include("apps.vault.urls")),
]
