"""No-Read Zones and the notice gate (docs/SECURITY.md section 2).

Path checks normalise with realpath + normcase so '..', symlinks/junctions and
letter-case tricks cannot get a file out of a zone.
"""
import os

from .models import NoReadZone, Source

TEMP_PREFIXES = ("~$", ".")
TEMP_SUFFIXES = (".tmp", ".part", ".crdownload", ".partial", ".download")


def norm(path):
    return os.path.normcase(os.path.realpath(os.path.abspath(path)))


def is_inside(child, parent):
    c, p = norm(child), norm(parent)
    return c == p or c.startswith(p.rstrip(os.sep) + os.sep)


def zone_for_path(path):
    for z in NoReadZone.objects.filter(kind=NoReadZone.FOLDER):
        if is_inside(path, z.value):
            return z
    return None


def is_temp_name(name):
    low = name.lower()
    return name.startswith(TEMP_PREFIXES) or low.endswith(TEMP_SUFFIXES) or low in ("thumbs.db", "desktop.ini")


def validate_source_folder(path, recursive):
    """Return an error message, or None. The Incoming folder must not be inside a No-Read Zone,
    and with sub-folders on, no zone may sit inside it."""
    for z in NoReadZone.objects.filter(kind=NoReadZone.FOLDER):
        if is_inside(path, z.value):
            return f"This folder is inside the No-Read Zone '{z.value}'."
        if recursive and is_inside(z.value, path):
            return f"The No-Read Zone '{z.value}' is inside this folder. Turn off sub-folders or move the zone."
    return None


def validate_zone(path):
    for s in Source.objects.filter(kind=Source.FOLDER).exclude(folder_path=""):
        if is_inside(s.folder_path, path):
            return f"The Incoming folder '{s.folder_path}' is inside this zone. Change that folder first."
    return None
