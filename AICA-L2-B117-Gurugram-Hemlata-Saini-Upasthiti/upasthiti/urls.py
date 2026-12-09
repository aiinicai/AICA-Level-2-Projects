from django.urls import path, re_path
from django.views.generic import RedirectView

from core import views as cv
from attendance import views as av
from leave import views as lv
from masters import views as mv
from standup import views as sv
from feeds import views as fv
from reports import views as rv

urlpatterns = [
    path("login/", cv.LoginView.as_view(), name="login"),
    path("logout/", cv.auth_views.LogoutView.as_view(), name="logout"),
    path("favicon.ico", RedirectView.as_view(url="/static/core/img/upasthiti-icon.svg")),
    path("", cv.dashboard, name="dashboard"),
    path("company/select/", cv.select_company, name="select_company"),
    path("password/", cv.PasswordChange.as_view(), name="password_change"),
    re_path(r"^media/(?P<path>.+)$", cv.media, name="media"),

    # admin area
    path("admin/users/", cv.user_list, name="user_list"),
    path("admin/users/add/", cv.user_edit, name="user_add"),
    path("admin/users/<int:pk>/", cv.user_edit, name="user_edit"),
    path("admin/rights/", cv.permissions_matrix, name="permissions"),
    path("admin/audit/", cv.audit_log, name="audit_log"),
    path("admin/settings/", cv.settings_view, name="settings"),
    path("admin/backups/", cv.backups, name="backups"),
    path("admin/backups/now/", cv.backup_now, name="backup_now"),
    path("admin/backups/restore/<str:name>/", cv.restore_view, name="restore"),

    # masters
    path("masters/companies/", mv.company_list, name="company_list"),
    path("masters/companies/add/", mv.company_edit, name="company_add"),
    path("masters/companies/<int:pk>/", mv.company_detail, name="company_detail"),
    path("masters/companies/<int:pk>/edit/", mv.company_edit, name="company_edit"),
    path("masters/employees/", mv.employee_list, name="employee_list"),
    path("masters/employees/add/", mv.employee_edit, name="employee_add"),
    path("masters/employees/<int:pk>/", mv.employee_detail, name="employee_detail"),
    path("masters/employees/<int:pk>/edit/", mv.employee_edit, name="employee_edit"),
    path("masters/aliases/", mv.alias_list, name="alias_list"),
    path("masters/aliases/add/", mv.alias_add, name="alias_add"),
    path("masters/aliases/<int:pk>/delete/", mv.alias_delete, name="alias_delete"),
    path("masters/lists/<str:kind>/", mv.lookup_list, name="lookup_list"),
    path("masters/lists/<str:kind>/add/", mv.lookup_edit, name="lookup_add"),
    path("masters/lists/<str:kind>/<int:pk>/", mv.lookup_edit, name="lookup_edit"),
    path("masters/lists/<str:kind>/<int:pk>/delete/", mv.lookup_delete, name="lookup_delete"),
    # leave set-up
    path("leave/types/", lv.leave_types, name="leave_types"),
    path("leave/types/add/", lv.leave_type_edit, name="leave_type_add"),
    path("leave/types/<int:pk>/", lv.leave_type_edit, name="leave_type_edit"),
    path("leave/holidays/", lv.holiday_list, name="holiday_list"),
    path("leave/holidays/add/", lv.holiday_edit, name="holiday_add"),
    path("leave/holidays/<int:pk>/", lv.holiday_edit, name="holiday_edit"),
    path("leave/holidays/<int:pk>/delete/", lv.holiday_delete, name="holiday_delete"),
    path("leave/quotas/", lv.quotas, name="quotas"),
    path("leave/quotas/override/", lv.override_save, name="override_save"),
    path("leave/quotas/override/<int:pk>/delete/", lv.override_delete, name="override_delete"),
    path("leave/additions/", lv.additions, name="additions"),
    path("leave/additions/<int:pk>/", lv.addition_edit, name="addition_edit"),
    path("leave/opening/", lv.opening_list, name="opening_list"),
    path("leave/opening/<int:emp_pk>/", lv.opening_edit, name="opening_edit"),
    path("leave/balances/", lv.balance_list, name="balance_list"),

    # attendance
    path("attendance/", av.grid, name="attendance"),
    path("attendance/cell/<int:emp_pk>/<str:day>/", av.cell, name="attendance_cell"),
    path("attendance/bulk/", av.bulk, name="bulk_mark"),
    path("attendance/locks/", av.locks, name="locks"),
    path("attendance/locks/<int:year>/<int:month>/", av.lock_toggle, name="lock_toggle"),
    path("attendance/exceptions/", sv.exceptions, name="exceptions"),
    path("attendance/discrepancies/", sv.discrepancies, name="discrepancies"),
    path("attendance/unmarked/", sv.unmarked, name="unmarked"),
    # stand-up import
    path("imports/standup/", sv.standup_list, name="standup_list"),
    path("standup/grid/", sv.standup_grid, name="standup_grid"),
    path("standup/delete-day/", sv.standup_delete_day, name="standup_delete_day"),
    path("imports/standup/<int:pk>/", sv.standup_review, name="standup_review"),
    path("imports/standup/<int:pk>/cancel/", sv.standup_cancel, name="standup_cancel"),
    # daily update, timesheet, comp off
    path("imports/daily/", fv.daily_list, name="daily_list"),
    path("imports/daily/<int:pk>/", fv.daily_review, name="daily_review"),
    path("imports/timesheet/", fv.timesheet_list, name="timesheet_list"),
    path("imports/timesheet/<int:pk>/", fv.timesheet_review, name="timesheet_review"),
    path("comp-off/", fv.comp_off, name="comp_off"),
    # reports
    path("reports/", rv.index, name="reports"),
    path("reports/register/", rv.register, name="register"),
    path("reports/compliance-pptx/", rv.compliance_pptx, name="compliance_pptx"),
    path("reports/<str:code>/", rv.report, name="report"),
    path("masters/learnt-names/<int:pk>/delete/", sv.poster_alias_delete, name="poster_alias_delete"),

    path("import/<str:kind>/template/", mv.template_download, name="template_download"),
    path("import/<str:kind>/", mv.import_upload, name="import_upload"),
    path("import/<str:kind>/preview/", mv.import_preview, name="import_preview"),
    path("import/<str:kind>/confirm/", mv.import_confirm, name="import_confirm"),
]

handler403 = "core.views.forbidden"
