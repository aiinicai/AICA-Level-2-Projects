"""Creates the nine standard leave types with their chat keywords. Admin can edit them later."""
from django.db import migrations

TYPES = [
    # code, name, has_quota, paid, comp_off, colour, keywords
    ("EL", "Earned Leave", True, True, False, "#2563EB", ["earned leave", "EL", "privilege leave"]),
    ("CL", "Casual Leave", True, True, False, "#0891B2", ["casual leave", "CL"]),
    ("SL", "Sick Leave", True, True, False, "#DC2626", ["sick leave", "SL", "on sick", "medical leave"]),
    ("M", "Menstrual Leave", True, True, False, "#DB2777", ["menstrual leave", "menstrual", "period leave"]),
    ("CO", "Comp Off", False, True, True, "#7C3AED", ["comp off", "comp-off", "compoff", "compensatory off", "compensatory", "CO"]),
    ("BL", "Bereavement Leave", False, True, False, "#475569", ["bereavement leave", "bereavement", "BL"]),
    ("PL", "Paternity Leave", False, True, False, "#0D9488", ["paternity leave", "paternity", "PL"]),
    ("ML", "Maternity Leave", False, True, False, "#C026D3", ["maternity leave", "maternity", "ML"]),
    ("UL", "Unpaid Leave", False, False, False, "#B45309", ["unpaid leave", "unpaid", "LWP", "leave without pay", "loss of pay", "LOP", "UL"]),
]


def seed(apps, schema_editor):
    LeaveType = apps.get_model("leave", "LeaveType")
    for i, (code, name, quota, paid, co, color, kw) in enumerate(TYPES, start=1):
        LeaveType.objects.update_or_create(code=code, defaults={
            "name": name, "has_quota": quota, "is_paid": paid, "is_comp_off": co,
            "color": color, "keywords": "\n".join(kw), "sort_order": i * 10})


class Migration(migrations.Migration):
    dependencies = [("leave", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
