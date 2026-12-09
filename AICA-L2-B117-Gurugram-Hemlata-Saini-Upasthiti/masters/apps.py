from django.apps import AppConfig


class MastersConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "masters"
    verbose_name = "Masters"

    def ready(self):
        from core.audit import track
        from . import models as m
        for model in (m.Company, m.Department, m.Project, m.Team, m.Designation, m.Employee, m.EmployeeAlias):
            track(model)
