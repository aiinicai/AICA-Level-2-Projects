from django.apps import AppConfig


class AttendanceConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "attendance"
    verbose_name = "Attendance"

    def ready(self):
        from core.audit import track
        from . import models as m
        track(m.AttendanceDay)
        track(m.MonthLock)
