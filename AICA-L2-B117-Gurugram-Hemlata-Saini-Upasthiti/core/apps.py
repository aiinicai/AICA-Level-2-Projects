from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"
    verbose_name = "Upasthiti core"

    def ready(self):
        from . import audit
        from .models import AppSetting, UserCompanyAccess
        audit.track(AppSetting)
        audit.track(UserCompanyAccess)
