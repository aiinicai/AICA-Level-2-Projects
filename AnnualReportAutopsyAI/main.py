"""Entry point. No arguments opens the desktop app; with arguments it runs as a command line."""
import sys


def run() -> int:
    if len(sys.argv) > 1:
        from ar_autopsy.cli import main
        return main(sys.argv[1:])
    from ar_autopsy.gui import main
    main()
    return 0


if __name__ == "__main__":
    sys.exit(run())
