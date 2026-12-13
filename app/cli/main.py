"""Command line interface.

python main.py analyze --url <URL> [--lang it|en] [--format md|json|html] [--out FILE]
"""

import argparse
import logging
import sys
from pathlib import Path

from app.config import PROJECT_ROOT
from app.core.errors import AnalysisError
from app.services.analysis import analyze

OUTPUT_DIR = PROJECT_ROOT / "output"


def _setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.INFO if verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    # Keep library noise out of the user's terminal.
    for name in ("httpx", "httpx2", "httpcore", "openai", "urllib3"):
        logging.getLogger(name).setLevel(logging.WARNING)


def cmd_analyze(args) -> int:
    try:
        result = analyze(args.url, language=args.lang, fmt=args.format)
    except AnalysisError as e:
        logging.getLogger(__name__).info("AnalysisError %s (%s)", e.code, e.detail)
        prefix = "Errore" if args.lang == "it" else "Error"
        print(f"{prefix}: {e.message(args.lang)}", file=sys.stderr)
        return 1

    out = Path(args.out) if args.out else OUTPUT_DIR / f"{result.report_id}.{args.format}"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(result.output, encoding="utf-8")

    meta = result.report["meta"]
    source = "cache" if result.from_cache else f"{meta['model']}, ${meta['cost_usd']}"
    print(f"{result.report['video']['title']}")
    print(f"Report ({source}): {out}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="main.py", description="YouTube video explained")
    parser.add_argument("-v", "--verbose", action="store_true", help="show progress logs")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("analyze", help="summarize a YouTube video")
    p.add_argument("--url", required=True, help="YouTube video URL or 11-character id")
    p.add_argument("--lang", choices=["it", "en"], default="it", help="summary language")
    p.add_argument("--format", choices=["md", "json", "html"], default="md")
    p.add_argument("--out", help="output file (default: output/<id>_<lang>_<prompt>.<format>)")
    p.set_defaults(func=cmd_analyze)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    _setup_logging(args.verbose)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
