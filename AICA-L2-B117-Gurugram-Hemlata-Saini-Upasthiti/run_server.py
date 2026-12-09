"""
Starts Upasthiti for everyday use (this is what the Windows start script runs).

  python run_server.py            start the server on the port in config.ini
  python run_server.py --setup    first-time setup: create tables and the first Admin user

It updates the database tables if needed, starts the daily backup timer,
and serves the app with Waitress so other PCs on the network can use it.
"""
import os
import socket
import sys

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "upasthiti.settings")


def local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


def main():
    import django
    django.setup()
    from django.conf import settings
    from django.core.management import call_command

    call_command("migrate", interactive=False, verbosity=0)

    from django.contrib.auth.models import User
    if "--setup" in sys.argv or not User.objects.filter(is_superuser=True).exists():
        if not (sys.stdin and sys.stdin.isatty()):
            print("No Admin user yet. Start Upasthiti.exe once without --server to create one.")
            return
        print("\nNo Admin user yet. Let's create one.")
        call_command("createsuperuser")

    from core.backup import start_scheduler
    start_scheduler()

    from waitress import serve
    from upasthiti.wsgi import application
    host = settings.CFG.get("server", "host", fallback="0.0.0.0")
    port = settings.CFG.getint("server", "port", fallback=8000)
    print("\n  Upasthiti — Attendance, Leave & Compliance, reconciled.")
    print(f"  On this PC:            http://localhost:{port}")
    print(f"  From other office PCs: http://{local_ip()}:{port}")
    print("  Keep this window open while people are using Upasthiti. Close it to stop.\n")
    serve(application, host=host, port=port, threads=12)


if __name__ == "__main__":
    main()
