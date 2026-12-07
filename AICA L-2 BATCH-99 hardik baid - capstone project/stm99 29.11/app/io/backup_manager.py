"""Backup and Restore Manager (SQLite transaction-safe + Client Folders)."""
import shutil
import zipfile
from datetime import datetime
from pathlib import Path
from app.db.database import DatabaseManager


class BackupManager:
    def __init__(self, db: DatabaseManager, data_root: Path):
        self.db = db
        self.data_root = Path(data_root)

    def create_full_backup(self, dest_dir: Path) -> Path:
        """Create a transaction-safe full application backup zip (DB + Clients)."""
        dest_dir = Path(dest_dir)
        dest_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        temp_db = dest_dir / f"_tmp_db_{ts}.db"
        zip_path = dest_dir / f"Genius_FS_Full_Backup_{ts}.zip"

        self.db.backup_to(temp_db)
        try:
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.write(temp_db, arcname="Database/genius_fs.db")
                clients_dir = self.data_root / "Clients"
                if clients_dir.exists():
                    for f in clients_dir.rglob("*"):
                        if f.is_file():
                            zf.write(f, arcname=str(f.relative_to(self.data_root)))
        finally:
            if temp_db.exists():
                temp_db.unlink()
        return zip_path

    def create_client_backup(self, client_code: str, dest_dir: Path) -> Path:
        """Create a client-wise backup zip."""
        dest_dir = Path(dest_dir)
        dest_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        zip_path = dest_dir / f"{client_code}_Backup_{ts}.zip"
        client_dir = self.data_root / "Clients" / client_code
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            if client_dir.exists():
                for f in client_dir.rglob("*"):
                    if f.is_file():
                        zf.write(f, arcname=str(f.relative_to(self.data_root)))
        return zip_path

    def restore_full_backup(self, zip_path: Path) -> None:
        """Restore SQLite DB and client folders from a full backup zip."""
        zip_path = Path(zip_path)
        if not zip_path.exists():
            raise FileNotFoundError(f"Backup zip not found: {zip_path}")
        extract_tmp = self.data_root / "_restore_tmp"
        if extract_tmp.exists():
            shutil.rmtree(extract_tmp)
        extract_tmp.mkdir(parents=True, exist_ok=True)
        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                zf.extractall(extract_tmp)
            db_src = extract_tmp / "Database" / "genius_fs.db"
            if db_src.exists():
                self.db.restore_from(db_src)
            clients_src = extract_tmp / "Clients"
            if clients_src.exists():
                shutil.copytree(clients_src, self.data_root / "Clients", dirs_exist_ok=True)
        finally:
            if extract_tmp.exists():
                shutil.rmtree(extract_tmp, ignore_errors=True)
