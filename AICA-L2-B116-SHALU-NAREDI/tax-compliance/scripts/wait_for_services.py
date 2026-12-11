"""Block until Postgres, Redis, and MinIO are reachable (container startup)."""

import os
import socket
import sys
import time
from urllib.parse import urlparse


def _wait_tcp(host: str, port: int, label: str, timeout: float = 120.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=2):
                print(f"{label} ready at {host}:{port}")
                return
        except OSError:
            time.sleep(2)
    print(f"Timeout waiting for {label} at {host}:{port}", file=sys.stderr)
    sys.exit(1)


def main() -> None:
    db_url = os.getenv("SYNC_DATABASE_URL", "postgresql://tax:tax@localhost:5432/tax_compliance")
    parsed = urlparse(db_url.replace("postgresql+asyncpg://", "postgresql://"))
    db_host = parsed.hostname or "localhost"
    db_port = parsed.port or 5432
    _wait_tcp(db_host, db_port, "PostgreSQL")

    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    rp = urlparse(redis_url)
    _wait_tcp(rp.hostname or "localhost", rp.port or 6379, "Redis")

    s3_endpoint = os.getenv("S3_ENDPOINT", "http://localhost:9000")
    sp = urlparse(s3_endpoint)
    _wait_tcp(sp.hostname or "localhost", sp.port or 9000, "MinIO")


if __name__ == "__main__":
    main()