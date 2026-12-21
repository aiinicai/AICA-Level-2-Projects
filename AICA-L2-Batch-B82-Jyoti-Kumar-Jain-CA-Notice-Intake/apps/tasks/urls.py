from django.urls import path

from . import views

urlpatterns = [
    path("", views.task_list, name="task_list"),
    path("new/case/<int:case_pk>/", views.task_edit, name="task_new"),
    path("<int:parent_pk>/subtask/", views.task_edit, name="subtask_new"),
    path("<int:pk>/", views.task_detail, name="task_detail"),
    path("<int:pk>/edit/", views.task_edit, name="task_edit"),
    path("<int:pk>/transition/", views.task_transition, name="task_transition"),
    path("<int:pk>/partner-close/", views.task_partner_close, name="task_partner_close"),
    path("<int:pk>/quick/", views.task_quick_update, name="task_quick_update"),
    path("<int:pk>/allot/", views.task_allot, name="task_allot"),
    path("allot/notice/<int:notice_pk>/", views.notice_allot, name="notice_allot"),
    path("<int:pk>/limitation/", views.task_limitation, name="task_limitation"),
    path("<int:pk>/adjournment/", views.task_adjournment, name="task_adjournment"),
    path("<int:pk>/work/", views.task_work_update, name="task_work_update"),
    path("<int:pk>/evidence/", views.evidence_upload, name="evidence_upload"),
    path("evidence/<int:pk>/download/", views.evidence_download, name="evidence_download"),
]
