# Docker setup

This project uses Docker Compose v2. Install and start [Docker Desktop](https://www.docker.com/products/docker-desktop/) before running the stack.

The development stack uses pinned Bitnami legacy MinIO images because the former `minio/minio` Docker Hub image is no longer available. These frozen images are for local development, not production deployments.

## Full stack (API + worker + web + data stores)

From the repository root:

```powershell
.\infra\up.ps1 -Build
```

Equivalent manual command:

```powershell
docker compose -f infra/compose.yml up -d --build
```

| Service | URL |
|---------|-----|
| Web | http://localhost:3000 |
| API | http://localhost:8000 |
| API health | http://localhost:8000/api/v1/health |
| MinIO console | http://localhost:9001 (minioadmin / minioadmin) |

Demo login: `admin@demo.com` / `demo1234`

## Dependencies only (hybrid dev)

```powershell
.\infra\up.ps1 -DepsOnly
pip install -e ".[dev]"
python scripts/init_db.py
python scripts/seed.py
uvicorn apps.api.main:app --reload --app-dir .
```

## Useful commands

```powershell
docker compose -f infra/compose.yml ps
docker compose -f infra/compose.yml logs -f api
.\infra\down.ps1
.\infra\down.ps1 -Volumes   # remove named volumes
```

## Other notes

- **Windows:** Start Docker Desktop before any compose command.
- **Corporate TLS:** if image build fails on `pip install` inside Containerfiles, add your org CA — see README / Containerfile comments.
