from django.db import migrations


def forwards(apps, schema_editor):
    from apps.masters.workflow_defaults import install

    install(apps.get_model("masters", "Workflow"), apps.get_model("masters", "WorkflowState"),
            apps.get_model("masters", "WorkflowTransition"))


class Migration(migrations.Migration):
    dependencies = [("masters", "0001_initial")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
