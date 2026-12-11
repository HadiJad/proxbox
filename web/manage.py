#!/usr/bin/env python
"""Django management entry point for the ProxBox web dashboard."""
import os
import sys


def main() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "proxbox_web.settings")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:  # pragma: no cover - friendly install error
        raise SystemExit(
            "Django is not installed in ./venv. Run ./install.sh --refresh "
            "or ./venv/bin/pip install -r requirements.txt"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
