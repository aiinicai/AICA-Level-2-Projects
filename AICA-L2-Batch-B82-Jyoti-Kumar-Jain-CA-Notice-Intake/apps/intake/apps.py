from django.apps import AppConfig


class IntakeConfig(AppConfig):
    name = "apps.intake"
    label = "intake"

    def ready(self):
        from . import ai, pipeline  # noqa: F401  (registers job handlers)
