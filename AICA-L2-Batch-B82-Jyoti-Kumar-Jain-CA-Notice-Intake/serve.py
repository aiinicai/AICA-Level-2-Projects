"""Production entry point: Waitress behind Caddy/IIS (HTTPS terminates at the proxy)."""
import os

from waitress import serve

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "ca_notice.settings")

from ca_notice.wsgi import application  # noqa: E402

if __name__ == "__main__":
    serve(
        application,
        host=os.environ.get("CA_BIND_HOST", "127.0.0.1"),
        port=int(os.environ.get("CA_BIND_PORT", "8000")),
        threads=int(os.environ.get("CA_THREADS", "8")),
        trusted_proxy="127.0.0.1",
        trusted_proxy_headers="x-forwarded-proto x-forwarded-for",
    )
