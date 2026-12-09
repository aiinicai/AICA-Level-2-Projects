from django.apps import AppConfig


class StandupConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "standup"
    verbose_name = "Stand-up import"

    def ready(self):
        from core.audit import track
        from . import models as m
        for model in (m.PosterAlias, m.Discrepancy, m.ExceptionCase, m.StandupMark):
            track(model)
