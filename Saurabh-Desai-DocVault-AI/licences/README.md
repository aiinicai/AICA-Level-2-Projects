# Licences

## Project submission terms

No separate custom project licence is included in this submission package. Applicable ICAI submission and repository terms apply. All third-party licence notices and texts remain included.

## Third-party components

* [`../THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md): notices for bundled components, including how the
  LGPL-3.0 conditions for Qt and PySide6 are met.
* [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md): the inventory of every Python package, its version and its
  declared licence, generated from package metadata.
* `texts/`: the licence files shipped by each package.
* `lgpl-3.0.txt` and `gpl-3.0.txt`: the GNU licence texts that the LGPL-3.0 requires to accompany Qt and PySide6.

Regenerate the inventory with:

```
.venv\Scripts\python scripts\collect_licences.py
```
