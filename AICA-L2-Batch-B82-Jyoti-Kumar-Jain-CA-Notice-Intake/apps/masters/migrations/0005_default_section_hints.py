"""Fill section hints for the office's standard proceeding codes (only where the hint is blank).
Hints only help the Verification Inbox suggest a proceeding; the verifier always decides."""
from django.db import migrations

HINTS = {
    "SR-05": "153A", "SR-06": "153C", "SR-04": "158BC, 158BD",
    "RA-01": "148A, 148A(b), 148A(d)", "RA-02": "148", "RA-03": "147, 144B",
    "SC-02": "143(2), 142(1), 143(3), 144",
    "PN-01": "270A, 274", "PN-02": "270AA", "PN-03": "271, 271A, 271AAB, 271AAC, 272A",
    "AP-01": "246A, 250", "AP-02": "253, 254",
    "RC-01": "154", "DM-02": "220(6)", "DM-01": "156", "DM-03": "244A",
}


def fill(apps, schema_editor):
    PT = apps.get_model("masters", "ProceedingType")
    for code, hint in HINTS.items():
        PT.objects.filter(code=code, section_hints="").update(section_hints=hint)


class Migration(migrations.Migration):
    dependencies = [("masters", "0004_proceedingtype_section_hints")]
    operations = [migrations.RunPython(fill, migrations.RunPython.noop)]
