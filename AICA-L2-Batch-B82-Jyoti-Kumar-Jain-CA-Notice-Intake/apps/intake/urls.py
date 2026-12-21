from django.urls import path

from . import views

urlpatterns = [
    path("", views.inbox, name="intake_inbox"),
    path("add/", views.add_notice, name="intake_add"),
    path("status/", views.status, name="intake_status"),
    path("setup/", views.setup, name="intake_setup"),
    path("mail/", views.mail_settings, name="intake_mail"),
    path("ai/", views.ai_settings, name="intake_ai"),
    path("<int:pk>/ai/", views.ai_rerun, name="intake_ai_rerun"),
    path("mail/log/", views.mail_log, name="intake_mail_log"),
    path("mail/account/new/", views.mail_account_edit, name="intake_mail_new"),
    path("mail/account/<int:pk>/", views.mail_account_edit, name="intake_mail_edit"),
    path("mail/account/<int:pk>/<str:action>/", views.mail_account_action, name="intake_mail_action"),
    path("mail/sender/<int:pk>/delete/", views.sender_delete, name="intake_sender_delete"),
    path("settings/", views.settings_page, name="intake_settings"),
    path("settings/folder/new/", views.source_edit, name="intake_source_new"),
    path("settings/folder/<int:pk>/", views.source_edit, name="intake_source_edit"),
    path("settings/zone/new/", views.zone_edit, name="intake_zone_new"),
    path("settings/zone/<int:pk>/", views.zone_edit, name="intake_zone_edit"),
    path("settings/zone/<int:pk>/delete/", views.zone_delete, name="intake_zone_delete"),
    path("item/<int:pk>/", views.verify, name="intake_verify"),
    path("item/<int:pk>/page/<int:page>.png", views.preview, name="intake_preview"),
    path("item/<int:pk>/original/", views.original, name="intake_original"),
    path("item/<int:pk>/password/", views.password, name="intake_password"),
    path("item/<int:pk>/<str:action>/", views.decide, name="intake_decide"),
    path("receipt/<int:pk>/<str:action>/", views.receipt_action, name="intake_receipt_action"),
]
