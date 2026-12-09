from django.apps import AppConfig


class FeedsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "feeds"
    verbose_name = "Daily update, timesheet and comp off"

    def ready(self):
        from core.audit import track
        from . import models as m
        for model in (m.DailyUpdate, m.TimesheetDay, m.CompOffCredit):
            track(model)
