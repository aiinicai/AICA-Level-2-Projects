from django.urls import path

from . import views

urlpatterns = [
    path("", views.case_list, name="case_list"),
    path("new/", views.case_edit, name="case_new"),
    path("import/", views.case_import, name="case_import"),
    path("import/template/", views.case_import_template, name="case_import_template"),
    path("import/<int:pk>/", views.case_import_preview, name="case_import_preview"),
    path("import/<int:pk>/errors/", views.case_import_errors, name="case_import_errors"),
    path("import/<int:pk>/commit/", views.case_import_commit, name="case_import_commit"),
    path("import/<int:pk>/cancel/", views.case_import_cancel, name="case_import_cancel"),
    path("assessee-options/", views.assessee_options, name="assessee_options"),
    path("<int:pk>/", views.case_detail, name="case_detail"),
    path("<int:pk>/edit/", views.case_edit, name="case_edit"),
    path("<int:case_pk>/notices/new/", views.notice_edit, name="notice_new"),
    path("<int:case_pk>/notices/<int:pk>/edit/", views.notice_edit, name="notice_edit"),
    path("notices/<int:pk>/", views.notice_detail, name="notice_detail"),
    path("notices/<int:pk>/questions/", views.notice_questions, name="notice_questions"),
]
