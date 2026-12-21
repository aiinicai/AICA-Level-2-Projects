from django.db import migrations

DEFAULTS = [
    ("@incometax.gov.in", "Income Tax Department e-filing / e-proceedings (covers sub-domains like cpc.)"),
    ("@incometaxindiaefiling.gov.in", "Older e-filing portal address"),
    ("@insight.gov.in", "Insight portal (compliance / e-verification)"),
]


def add(apps, schema_editor):
    SenderRule = apps.get_model("intake", "SenderRule")
    if SenderRule.objects.exists():
        return
    for p, note in DEFAULTS:
        SenderRule.objects.get_or_create(pattern=p, defaults={"note": note})


class Migration(migrations.Migration):
    dependencies = [("intake", "0003_gmail")]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
