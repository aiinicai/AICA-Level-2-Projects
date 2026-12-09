"""EL is the only leave type whose unused balance moves to the next financial year."""
from django.db import migrations


def forwards(apps, schema_editor):
    apps.get_model("leave", "LeaveType").objects.filter(code="EL").update(carry_forward=True)


class Migration(migrations.Migration):
    dependencies = [("leave", "0003_carry_forward")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
