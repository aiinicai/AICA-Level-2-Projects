from django.apps import AppConfig


class LeaveConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "leave"
    verbose_name = "Leave"

    def ready(self):
        from core.audit import track
        from . import models as m
        for model in (m.LeaveType, m.Holiday, m.QuotaDefault, m.QuotaOverride, m.InternAccrualRule,
                      m.LeaveAccrual, m.OpeningBalance, m.OpeningCompOff):
            track(model)
