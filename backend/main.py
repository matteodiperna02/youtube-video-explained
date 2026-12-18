"""Entry point: `python main.py analyze --url <URL>` (see app/cli/main.py)."""

import sys

from app.cli.main import main

if __name__ == "__main__":
    sys.exit(main())
