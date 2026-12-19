"""Command line interface.

    python main.py analyze --url <URL> [--lang it|en] [--format md|json|html|pdf] [--out FILE]
    python main.py register --email <EMAIL>       # Phase 5: needs DATABASE_URL (MySQL)
    python main.py login --email <EMAIL>
    python main.py logout | whoami
    python main.py history [--search TEXT] [--limit N]
    python main.py show <ID> [--format md|json|html|pdf] [--out FILE]
    python main.py forget <ID>
    python main.py logs [--limit N] [--status STATUS] [--video ID]   # analysis log (author)
    python main.py logs show <RUN_ID> [--full]
    python main.py logs purge [--days N]

The login token is kept in DATA_DIR/cli_session.json (permissions 600); the
database stores only its hash.
"""

import argparse
import getpass
import json
import logging
import os
import sys
from datetime import UTC, timedelta
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.config import BACKEND_ROOT, Settings
from app.core.errors import AnalysisError
from app.db.models import RUN_STATUSES, utcnow
from app.db.stores import report_key
from app.services.accounts import AccountError, AccountService, LoggedUser
from app.services.analysis import analyze
from app.services.backend import Backend, open_backend
from app.services.llm_log import LlmLog, RunIdFilter
from app.utils.chunking import format_timestamp
from app.utils.render import FORMATS, render_report

OUTPUT_DIR = BACKEND_ROOT / "output"
SESSION_FILE = "cli_session.json"


class CliError(Exception):
    """Message for the user, printed on stderr with exit code 1."""


class Context:
    """Settings and persistence for one command; built lazily so `--help` needs no DB."""

    def __init__(self, settings: Settings | None = None, backend: Backend | None = None):
        self.settings = settings or Settings.from_env()
        self._backend = backend

    @property
    def backend(self) -> Backend:
        if self._backend is None:
            self._backend = open_backend(self.settings)
        return self._backend

    @property
    def session_path(self) -> Path:
        return self.settings.data_dir / SESSION_FILE

    def accounts(self) -> AccountService:
        if not self.backend.has_accounts:
            raise CliError(
                "Accounts and history need MySQL: set DATABASE_URL in .env "
                "and start it with `docker compose up -d db`."
            )
        self.check_database()
        return AccountService(self.backend.users, self.settings.session_days)

    def check_database(self) -> None:
        """Fail early: a database that is down must not cost an LLM call first."""
        if self.backend.factory is None:
            return
        try:
            with self.backend.factory() as db:
                db.execute(text("SELECT 1"))
        except OperationalError as e:
            logging.getLogger(__name__).info("Database error: %s", e)
            raise CliError(
                "Cannot connect to the database. Is MySQL running? (`docker compose up -d db`)"
            ) from None

    # --- CLI session file ---

    def read_token(self) -> str | None:
        try:
            return json.loads(self.session_path.read_text(encoding="utf-8"))["token"]
        except (FileNotFoundError, KeyError, ValueError):
            return None

    def write_token(self, token: str, email: str) -> None:
        path = self.session_path
        path.parent.mkdir(parents=True, exist_ok=True)
        # Created with 600 from the start: the token is a password.
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"email": email, "token": token}, f)

    def current_user(self) -> LoggedUser | None:
        token = self.read_token()
        return self.accounts().current_user(token) if token else None

    def require_user(self) -> LoggedUser:
        user = self.current_user()
        if user is None:
            raise CliError("You are not logged in: run `python main.py login --email <EMAIL>`.")
        return user


def _setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.INFO if verbose else logging.WARNING,
        # %(run)s: " [run 1a2b3c4d]" during an analysis, to find it with `logs show`.
        format="%(asctime)s %(levelname)s %(name)s%(run)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    for handler in logging.getLogger().handlers:
        if not any(isinstance(f, RunIdFilter) for f in handler.filters):
            handler.addFilter(RunIdFilter())
    # Keep library noise out of the user's terminal.
    for name in ("httpx", "httpx2", "httpcore", "openai", "urllib3"):
        logging.getLogger(name).setLevel(logging.WARNING)


def _read_password(args, confirm: bool = False) -> str:
    if args.password_stdin:
        return sys.stdin.readline().rstrip("\n")
    password = getpass.getpass("Password: ")
    if confirm and getpass.getpass("Repeat the password: ") != password:
        raise CliError("The two passwords do not match.")
    return password


def _write_output(report: dict, content: str | bytes, fmt: str, out: str | None) -> Path:
    key = report_key(
        report["video"]["id"], report["summary"]["language"], report["meta"]["prompt_version"]
    )
    path = Path(out) if out else OUTPUT_DIR / f"{key}.{fmt}"
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):  # pdf
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    return path


# --- Commands ----------------------------------------------------------------


def cmd_analyze(args, ctx: Context) -> int:
    user = None
    if ctx.backend.has_accounts:
        ctx.check_database()
        user = ctx.current_user()
    try:
        result = analyze(
            args.url,
            language=args.lang,
            fmt=args.format,
            user_id=user.id if user else None,
            settings=ctx.settings,
            backend=ctx.backend,
        )
    except AnalysisError as e:
        logging.getLogger(__name__).info("AnalysisError %s (%s)", e.code, e.detail)
        prefix = "Errore" if args.lang == "it" else "Error"
        print(f"{prefix}: {e.message(args.lang)}", file=sys.stderr)
        return 1

    out = _write_output(result.report, result.output, args.format, args.out)
    meta = result.report["meta"]
    source = "cache" if result.from_cache else f"{meta['model']}, ${meta['cost_usd']}"
    print(f"{result.report['video']['title']}")
    print(f"Report ({source}): {out}")
    if result.in_history:
        print(f"Saved in the history of {user.email} (id {result.report_id}).")
    elif ctx.backend.has_accounts:
        print("Not logged in: the report is not in any history.")
    return 0


def cmd_register(args, ctx: Context) -> int:
    accounts = ctx.accounts()
    user = accounts.register(args.email, _read_password(args, confirm=True))
    print(f"Account created: {user.email}. Now run `python main.py login --email {user.email}`.")
    return 0


def cmd_login(args, ctx: Context) -> int:
    accounts = ctx.accounts()
    old = ctx.read_token()
    login = accounts.login(args.email, _read_password(args))
    if old:
        accounts.logout(old)
    ctx.write_token(login.token, login.user.email)
    print(f"Logged in as {login.user.email}.")
    return 0


def cmd_logout(args, ctx: Context) -> int:
    token = ctx.read_token()
    if token:
        ctx.accounts().logout(token)
        ctx.session_path.unlink(missing_ok=True)
    print("Logged out.")
    return 0


def cmd_whoami(args, ctx: Context) -> int:
    user = ctx.current_user()
    print(user.email if user else "Not logged in.")
    return 0 if user else 1


def cmd_history(args, ctx: Context) -> int:
    user = ctx.require_user()
    entries = ctx.backend.history.list(user.id, search=args.search, limit=args.limit)
    if not entries:
        print("No videos found." if args.search else "Your history is empty.")
        return 0
    print(f"{'ID':>5}  {'Date':16}  Lang  {'Length':>7}  Title")
    for e in entries:
        when = e.requested_at.replace(tzinfo=UTC).astimezone().strftime("%Y-%m-%d %H:%M")
        length = format_timestamp(e.duration_seconds) if e.duration_seconds else "?"
        channel = f" ({e.channel})" if e.channel else ""
        print(f"{e.report_id:>5}  {when:16}  {e.language:4}  {length:>7}  {e.title}{channel}")
    print("\nOpen a report with `python main.py show <ID>`.")
    return 0


def cmd_show(args, ctx: Context) -> int:
    user = ctx.require_user()
    report = ctx.backend.history.get_report(user.id, args.id)
    if report is None:
        raise CliError(f"No report with id {args.id} in your history (see `history`).")
    content = render_report(report, args.format)  # no YouTube or LLM calls
    out = _write_output(report, content, args.format, args.out)
    print(report["video"]["title"])
    print(f"Report (saved {report['meta']['created_at']}): {out}")
    return 0


def cmd_forget(args, ctx: Context) -> int:
    user = ctx.require_user()
    if not ctx.backend.history.remove(user.id, args.id):
        raise CliError(f"No report with id {args.id} in your history.")
    print(f"Removed {args.id} from your history (the cached report stays available).")
    return 0


# --- Analysis log (TODO item 1): for the author, not for the users ---------------


def _llm_log(ctx: Context) -> LlmLog:
    log = ctx.backend.llm_log
    if log is None:
        raise CliError("The analysis log is off (LLM_LOG=false in .env).")
    if ctx.backend.factory is None:
        raise CliError(
            f"Without MySQL the log is only in Markdown files: {ctx.settings.logs_dir} "
            "(one file per analysis)."
        )
    ctx.check_database()
    return log


def _local_time(value) -> str:
    if value is None:
        return "-"
    return value.replace(tzinfo=UTC).astimezone().strftime("%Y-%m-%d %H:%M:%S")


def _cost(value) -> str:
    return "?" if value is None else f"${float(value):.4f}"


def _seconds(ms) -> str:
    return "-" if ms is None else f"{ms / 1000:.1f}s"


def cmd_logs(args, ctx: Context) -> int:
    if args.action == "show":
        return _logs_show(args, ctx)
    if args.action == "purge":
        return _logs_purge(args, ctx)
    if args.action is not None:
        raise CliError("Usage: logs [show <RUN_ID> [--full] | purge [--days N]]")
    runs = _llm_log(ctx).list_runs(args.limit, status=args.status, youtube_id=args.video)
    if not runs:
        print("No analyses in the log.")
        return 0
    print(
        f"{'Run':8}  {'Started':19}  {'Source':6}  {'Status':7}  {'Video':11}  Lang  "
        f"{'Calls':>5}  {'Tokens in/out':>15}  {'Cost':>8}  {'Time':>7}  Title"
    )
    for r in runs:
        tokens = f"{r['input_tokens']}/{r['output_tokens']}"
        print(
            f"{r['id'][:8]:8}  {_local_time(r['started_at']):19}  {r['source']:6}  "
            f"{r['status']:7}  {r['youtube_id'] or '-':11}  {r['language']:4}  "
            f"{r['calls']:>5}  {tokens:>15}  {_cost(r['cost_usd']):>8}  "
            f"{_seconds(r['duration_ms']):>7}  {r['video_title'] or ''}"
            + (f"  ({r['error_code']})" if r["error_code"] else "")
        )
    print("\nDetails of a run: `python main.py logs show <RUN> [--full]`.")
    return 0


def _logs_show(args, ctx: Context) -> int:
    if not args.run_id:
        raise CliError("Usage: logs show <RUN_ID> [--full]")
    found = _llm_log(ctx).get_run(args.run_id)
    if found is None:
        raise CliError(f"No single run matches {args.run_id!r} (see `logs`).")
    run, calls = found
    print(f"Run {run['id']}  ({run['source']}, app {run['app_version']})")
    print(f"  Video:    {run['youtube_id'] or '-'}  {run['video_title'] or ''}")
    if run["video_duration_seconds"]:
        print(f"  Length:   {format_timestamp(run['video_duration_seconds'])}")
    print(f"  Language: {run['language']}   prompt {run['prompt_version']}")
    print(f"  Model:    {run['model']} (reasoning {run['reasoning_effort'] or '-'})")
    if run.get("user_id") is not None or run.get("job_id"):
        print(f"  User:     {run.get('user_id') or '-'}   job {run.get('job_id') or '-'}")
    print(f"  Started:  {_local_time(run['started_at'])}   took {_seconds(run['duration_ms'])}")
    outcome = run["status"]
    if run["error_code"]:
        outcome += f" {run['error_code']}: {run['error_detail'] or ''}"
    print(f"  Outcome:  {outcome}")
    if run["path"]:
        print(f"  Path:     {run['path']} ({run['chunks']} chunks)")
    if run["report_id"]:
        print(f"  Report:   {run['report_id']}")
    print(
        f"  Total:    {run['calls']} calls, {run['input_tokens']} in / "
        f"{run['output_tokens']} out tokens, {_cost(run['cost_usd'])}"
    )
    for c in calls:
        chunk = f" chunk {c['chunk_index'] + 1}" if c["chunk_index"] is not None else ""
        print(
            f"\n#{c['seq']} {c['step']}{chunk}, attempt {c['attempt']}: {c['status']}"
            + (f" ({c['error']})" if c["error"] else "")
        )
        print(
            f"   {c['model']} -> {c['response_model'] or '-'}, {_local_time(c['started_at'])}, "
            f"{_seconds(c['duration_ms'])}, response {c['response_id'] or '-'}"
        )
        print(
            f"   tokens: {c['input_tokens']} in ({c['cached_input_tokens']} cached), "
            f"{c['output_tokens']} out ({c['reasoning_tokens']} reasoning); "
            f"{_cost(c['cost_usd'])}"
        )
        payload = c["payload"]
        if not args.full:
            continue
        if payload is None:
            print("   (prompts and response not kept: deleted or LLM_LOG_PAYLOADS=false)")
            continue
        for title, key in (
            ("SYSTEM PROMPT", "system_prompt"),
            ("USER PROMPT", "user_prompt"),
            ("RESPONSE", "response_text"),
        ):
            print(f"   --- {title} ---")
            print(payload[key] if payload[key] is not None else "(none)")
    if calls and not args.full:
        print("\nAdd --full to print system prompt, user prompt and response of every call.")
    return 0


def _logs_purge(args, ctx: Context) -> int:
    days = args.days if args.days is not None else ctx.settings.llm_log_payload_days
    if days < 0:
        raise CliError("--days must be 0 or more.")
    removed = _llm_log(ctx).purge_payloads(utcnow() - timedelta(days=days))
    print(f"Deleted the prompts and responses of {removed} calls older than {days} days.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="main.py", description="YouTube video explained")
    parser.add_argument("-v", "--verbose", action="store_true", help="show progress logs")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("analyze", help="summarize a YouTube video")
    p.add_argument("--url", required=True, help="YouTube video URL or 11-character id")
    p.add_argument("--lang", choices=["it", "en"], default="it", help="summary language")
    p.add_argument("--format", choices=FORMATS, default="md")
    p.add_argument("--out", help="output file (default: output/<id>_<lang>_<prompt>.<format>)")
    p.set_defaults(func=cmd_analyze)

    for name, func, text_ in (
        ("register", cmd_register, "create an account"),
        ("login", cmd_login, "log in (the session lasts SESSION_DAYS days)"),
    ):
        p = sub.add_parser(name, help=text_)
        p.add_argument("--email", required=True)
        p.add_argument(
            "--password-stdin", action="store_true", help="read the password from stdin (scripts)"
        )
        p.set_defaults(func=func)

    sub.add_parser("logout", help="log out").set_defaults(func=cmd_logout)
    sub.add_parser("whoami", help="show the logged-in user").set_defaults(func=cmd_whoami)

    p = sub.add_parser("history", help="list your analyzed videos, most recent first")
    p.add_argument("--search", help="filter by title")
    p.add_argument("--limit", type=int, default=50)
    p.set_defaults(func=cmd_history)

    p = sub.add_parser("show", help="reopen a saved report, without new LLM calls")
    p.add_argument("id", type=int, help="report id from `history`")
    p.add_argument("--format", choices=FORMATS, default="md")
    p.add_argument("--out", help="output file (default: output/<id>_<lang>_<prompt>.<format>)")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("forget", help="remove a report from your history")
    p.add_argument("id", type=int, help="report id from `history`")
    p.set_defaults(func=cmd_forget)

    p = sub.add_parser(
        "logs",
        help="analysis log: runs, LLM calls, prompts and responses",
        description="Without an action: the most recent analyses. "
        "`show <RUN>`: one analysis and its LLM calls. `purge`: delete old prompts.",
    )
    p.add_argument("action", nargs="?", choices=["show", "purge"])
    p.add_argument("run_id", nargs="?", help="run id, or its first 8 characters (show)")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--status", choices=[s for s in RUN_STATUSES])
    p.add_argument("--video", help="YouTube id")
    p.add_argument("--full", action="store_true", help="print prompts and responses (show)")
    p.add_argument("--days", type=int, help="purge: default LLM_LOG_PAYLOAD_DAYS")
    p.set_defaults(func=cmd_logs)
    return parser


def main(
    argv: list[str] | None = None,
    *,
    settings: Settings | None = None,
    backend: Backend | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    _setup_logging(args.verbose)
    try:
        return args.func(args, Context(settings, backend))
    except (CliError, AccountError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except OperationalError as e:  # the database went away during the command
        logging.getLogger(__name__).info("Database error: %s", e)
        print("Error: database not reachable. Is MySQL running?", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
