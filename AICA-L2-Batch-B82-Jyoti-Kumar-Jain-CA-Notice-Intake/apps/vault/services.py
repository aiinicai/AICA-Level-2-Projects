"""Filing into the vault: Group / Assessee (PAN) / Period / Proceeding / Category. Write-once, never overwrite."""
import hashlib
import os
import re
from pathlib import Path

from django.core.exceptions import ValidationError

from apps.core.files import ensure_inside, safe_name
from apps.core.paths import staging_root, vault_root

from .models import DocumentVersion, VaultFolder

_PART = re.compile(r"[^A-Za-z0-9 ._()&-]+")


def _part(text, fallback):
    text = _PART.sub("_", (text or "").strip()).strip(" ._") or fallback
    return text[:60]


def staging_abs(rel):
    root = staging_root()
    return ensure_inside(root, root / rel)


def folder_for(case, category):
    a = case.assessee
    group = case.group.name if case.group_id else "No group"
    period = (f"AY {case.assessment_year}" if case.assessment_year else
              f"TY {case.tax_year}" if case.tax_year else
              f"Block {case.block_period}" if case.block_period else
              f"Search {case.search_date:%d-%m-%Y}" if case.search_date else "No period")
    parts = [_part(group, "No group"), _part(f"{a.name} {a.pan}", a.pan), _part(period, "No period"),
             _part(case.proceeding_type.code, "Proceeding"), _part(category, "Notices")]
    rel = "/".join(parts)
    folder, _ = VaultFolder.objects.get_or_create(
        rel_path=rel, defaults=dict(group=case.group, assessee=a, period=period,
                                    proceeding_type=case.proceeding_type, category=category))
    return folder


def suggested_folder_path(assessee, period_label, proceeding_code, category="Notices"):
    group = assessee.primary_group.name if assessee and assessee.primary_group_id else "No group"
    return "/".join([_part(group, "No group"), _part(f"{assessee.name} {assessee.pan}", "") if assessee else "Unclassified",
                     _part(period_label, "No period"), _part(proceeding_code, "Proceeding"), _part(category, "Notices")])


def file_name_for(notice_date, doc_type, section, din, ext):
    parts = [notice_date.strftime("%Y%m%d") if notice_date else "undated", doc_type or "Notice"]
    if section:
        parts.append(f"us{section}")
    if din:
        parts.append(din[-12:])
    return safe_name("_".join(parts) + ext, max_len=150)


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def file_document(document, case, category, file_name, user, document_type=None):
    """Copy the staged file into the vault (copy-and-verify, no overwrite) and record a version."""
    src = staging_abs(document.staging_path)
    if not src.exists():
        raise ValidationError("The staged copy of this file is missing; it cannot be filed.")
    if _sha256(src) != document.sha256:
        raise ValidationError("The staged copy no longer matches its hash; it cannot be filed.")
    folder = folder_for(case, category)
    root = vault_root()
    target_dir = ensure_inside(root, root / folder.rel_path)
    target_dir.mkdir(parents=True, exist_ok=True)
    stem, ext = os.path.splitext(file_name)
    version = DocumentVersion.objects.filter(folder=folder, file_name__startswith=stem).count() + 1
    name = file_name if version == 1 else f"{stem}_v{version}{ext}"
    while (target_dir / name).exists() or DocumentVersion.objects.filter(folder=folder, file_name=name).exists():
        version += 1
        name = f"{stem}_v{version}{ext}"
    target = ensure_inside(root, target_dir / name)
    with open(src, "rb") as fin, open(target, "xb") as fout:  # 'x' never overwrites
        for chunk in iter(lambda: fin.read(1 << 20), b""):
            fout.write(chunk)
    digest = _sha256(target)
    if digest != document.sha256:
        raise ValidationError("Vault copy failed hash verification.")
    return DocumentVersion.objects.create(document=document, folder=folder, file_name=name, version_no=version,
                                          sha256_verified=digest, document_type=document_type, case=case,
                                          filed_by=user)


def vault_abs(version):
    root = vault_root()
    return ensure_inside(root, root / version.folder.rel_path / version.file_name)
