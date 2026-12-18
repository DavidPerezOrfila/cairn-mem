"""cairn doctor: diagnóstico local del store y de la instalación.

No sale a la red. Los ficheros derivados (`cairn.db`, `MEMORY.md`) se refrescan como en
cualquier otro comando; el JSONL no se toca.
"""

import json
import os
import shutil
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path

from cairn_mem.anchor import is_stale
from cairn_mem.i18n import t
from cairn_mem.paths import GITIGNORE_ENTRIES, safe_path
from cairn_mem.sessions import Sessions
from cairn_mem.store import (
    SCHEMA_VERSION,
    Store,
    fingerprint,
    parse_event,
    reject_secrets,
)

MAX_L0 = 3000
# Un `ts` muy por delante del reloj local no se debe a una MCP lenta (S39).
CLOCK_SKEW_NS = 5 * 60 * 1_000_000_000
MAX_DETAIL_ITEMS = 3
# S58: lectura por trozos del JSONL; una línea de evento es mucho menor.
EVENT_CHUNK_BYTES = 1 << 20


def _check(status: str, name: str, detail: str) -> dict:
    return {"status": status, "check": name, "detail": detail}


class _Hits:
    """Cuenta todos los fallos y guarda solo las primeras muestras."""

    def __init__(self) -> None:
        self.total = 0
        self.items: list[str] = []

    def add(self, item: str) -> None:
        self.total += 1
        if len(self.items) < MAX_DETAIL_ITEMS:
            self.items.append(item)

    def __bool__(self) -> bool:
        return self.total > 0


def _locations(items: list[str], total: int | None = None) -> str:
    """Primeras ubicaciones de una lista de fallos; el resto se elide."""
    shown = "; ".join(items[:MAX_DETAIL_ITEMS])
    count = len(items) if total is None else total
    return f"{shown}; ..." if count > MAX_DETAIL_ITEMS else shown


def _python() -> dict:
    return _check("ok", "python", f"{sys.version.split()[0]} ({sys.executable})")


def _sqlite() -> dict:
    try:
        with closing(sqlite3.connect(":memory:")) as conn:
            conn.execute("CREATE VIRTUAL TABLE probe USING fts5(x)")
    except sqlite3.OperationalError as error:
        return _check(
            "fail",
            "sqlite",
            t(f"FTS5 not available: {error}", f"FTS5 no disponible: {error}"),
        )
    return _check(
        "ok",
        "sqlite",
        t(
            f"FTS5 available (SQLite {sqlite3.sqlite_version})",
            f"FTS5 disponible (SQLite {sqlite3.sqlite_version})",
        ),
    )


def installations(path_env: str | None = None) -> list[str]:
    """Carpetas de PATH que exponen `cairn` o `cairn-mem`.

    `shutil.which` devuelve solo la primera coincidencia; aquí interesan todas para
    detectar el caso de dos instalaciones (editable + pipx/uv) con versiones distintas.
    """
    env = os.environ.get("PATH", "") if path_env is None else path_env
    names = ("cairn", "cairn-mem")
    suffixes = ("", ".exe", ".cmd", ".bat")
    folders = set()
    for folder in env.split(os.pathsep):
        if not folder:
            continue
        if any(
            (Path(folder) / f"{name}{suffix}").is_file()
            for name in names
            for suffix in suffixes
        ):
            folders.add(str(Path(folder)))
    return sorted(folders)


def _install() -> dict:
    folders = installations()
    if not folders:
        return _check("warn", "install", t("not in PATH", "no está en PATH"))
    if len(folders) > 1:
        return _check(
            "warn",
            "install",
            t(
                f"{len(folders)} installations: {'; '.join(folders)}",
                f"{len(folders)} instalaciones: {'; '.join(folders)}",
            ),
        )
    return _check("ok", "install", folders[0])


def _printable(value: str, limit: int = 240) -> str:
    cleaned = "".join(
        ch if ch.isprintable() else f"\\x{ord(ch):02x}" for ch in value
    )
    return cleaned if len(cleaned) <= limit else cleaned[:limit] + "..."


def _target_exists(raw: str, base: Path, command: bool) -> bool:
    if not raw or any(ord(ch) < 32 for ch in raw):
        return False
    path = Path(raw)
    try:
        if command and not path.is_absolute() and "/" not in raw and "\\" not in raw:
            return shutil.which(raw) is not None
        if not path.is_absolute():
            path = base / path
        return path.is_file()
    except (OSError, ValueError):
        return False


def _claude_hook(root: Path, personal: bool) -> dict:
    """Comprueba que los destinos del hook instalado en .claude/settings.json existan."""
    if personal:
        return _check(
            "ok",
            "hook",
            t("not applicable to personal scope", "no aplica al scope personal"),
        )
    repo = root.parent
    relative = ".claude/settings.json"
    try:
        path = safe_path(repo, relative)
    except (OSError, ValueError) as error:
        return _check(
            "warn",
            "hook",
            t(
                f"{relative}: {error}: fix the file or run cairn setup claude-code",
                f"{relative}: {error}: corrige el fichero o ejecuta cairn setup claude-code",
            ),
        )
    if not path.exists():
        return _check(
            "ok",
            "hook",
            t("no Claude Code hook configured", "sin hook de Claude Code configurado"),
        )
    invalid = t(
        f"{relative}: invalid JSON: fix the file before running cairn setup claude-code",
        f"{relative}: JSON inválido: corrige el fichero antes de ejecutar cairn setup claude-code",
    )
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, ValueError):
        return _check("warn", "hook", invalid)
    if not isinstance(data, dict):
        return _check("warn", "hook", invalid)
    hooks = data.get("hooks")
    if "hooks" in data and not isinstance(hooks, dict):
        return _check("warn", "hook", invalid)
    configured = 0
    missing_commands: list[str] = []
    missing_scripts: list[str] = []
    if isinstance(hooks, dict):
        for groups in hooks.values():
            if not isinstance(groups, list):
                continue
            for group in groups:
                if not isinstance(group, dict):
                    continue
                entries = group.get("hooks")
                if not isinstance(entries, list):
                    continue
                for hook in entries:
                    if not isinstance(hook, dict):
                        continue
                    args = hook.get("args")
                    if not isinstance(args, list):
                        continue
                    script = next(
                        (
                            arg
                            for arg in args
                            if isinstance(arg, str)
                            and arg.replace("\\", "/").rsplit("/", 1)[-1]
                            == "cairn_stop.py"
                        ),
                        None,
                    )
                    if script is None:
                        continue
                    configured += 1
                    command = hook.get("command")
                    if not isinstance(command, str) or not command.strip():
                        label = "<empty>"
                    elif _target_exists(command, repo, True):
                        label = ""
                    else:
                        label = _printable(command)
                    if label and label not in missing_commands:
                        missing_commands.append(label)
                    if not _target_exists(script, repo, False):
                        shown = _printable(script)
                        if shown not in missing_scripts:
                            missing_scripts.append(shown)
    problems: list[str] = []
    if missing_commands:
        problems.append(
            t(
                f"{relative}: hook command not found: {', '.join(missing_commands)}: "
                "fix the entry or run cairn setup claude-code",
                f"{relative}: no se encuentra el comando del hook: "
                f"{', '.join(missing_commands)}: corrige la entrada o ejecuta "
                "cairn setup claude-code",
            )
        )
    if missing_scripts:
        problems.append(
            t(
                f"{relative}: hook script not found: {', '.join(missing_scripts)}: "
                "run cairn setup claude-code",
                f"{relative}: no se encuentra el script del hook: "
                f"{', '.join(missing_scripts)}: ejecuta cairn setup claude-code",
            )
        )
    if problems:
        return _check("warn", "hook", "; ".join(problems))
    if not configured:
        return _check(
            "ok",
            "hook",
            t(
                "no cairn Claude Code hook configured",
                "sin hook de Claude Code de cairn configurado",
            ),
        )
    return _check(
        "ok",
        "hook",
        t(f"{configured} hook entries present", f"{configured} entradas de hook presentes"),
    )


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _gitignore(root: Path) -> dict:
    path = root / ".gitignore"
    if not path.exists():
        return _check(
            "warn",
            "gitignore",
            t("missing: run cairn init", "no existe: ejecuta cairn init"),
        )
    text = _read_text(path)
    if text is None:
        return _check(
            "fail",
            "gitignore",
            t("unreadable (not UTF-8?)", "no se pudo leer (¿no es UTF-8?)"),
        )
    lines = set(text.splitlines())
    missing = [entry for entry in GITIGNORE_ENTRIES if entry not in lines]
    if missing:
        return _check(
            "warn",
            "gitignore",
            t(
                f"missing {', '.join(missing)}: cairn init",
                f"faltan {', '.join(missing)}: cairn init",
            ),
        )
    return _check(
        "ok",
        "gitignore",
        t("cairn entries present", "entradas de cairn presentes"),
    )


def _ends_torn(path: Path) -> bool:
    with path.open("rb") as handle:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            return False
        handle.seek(-1, os.SEEK_END)
        return handle.read(1) != b"\n"


def _iter_event_lines(path: Path):
    """Líneas del JSONL por trozos, sin cargar el fichero entero.

    Mantiene la tolerancia de `decode_jsonl`: un byte inválido en una línea
    completa falla, y una cola sin `\\n` cortada a mitad de carácter multibyte
    se descarta.
    """
    with path.open("rb") as handle:
        remainder = b""
        first = True
        while True:
            chunk = handle.read(EVENT_CHUNK_BYTES)
            if not chunk:
                break
            data = remainder + chunk
            if first:
                first = False
                if data.startswith(b"\xef\xbb\xbf"):
                    data = data[3:]
            parts = data.split(b"\n")
            remainder = parts.pop()
            for raw in parts:
                text = raw.decode("utf-8")
                yield from (text.splitlines() or [""])
        if remainder:
            try:
                text = remainder.decode("utf-8")
            except UnicodeDecodeError:
                return
            yield from (text.splitlines() or [""])


def _events(root: Path, secrets: _Hits) -> dict:
    path = root / "events.jsonl"
    if not path.exists():
        return _check(
            "warn",
            "events",
            t("missing: created on save", "no existe: se crea al guardar"),
        )
    count = 0
    newest = 0
    invalid = _Hits()
    pending: str | None = None
    try:
        torn_tail = _ends_torn(path)
        for number, line in enumerate(_iter_event_lines(path)):
            if not line.strip():
                continue
            if pending is not None:
                invalid.add(pending)
                pending = None
            try:
                event = parse_event(line, number)
            except ValueError as error:
                pending = str(error)
                continue
            if event["op"] == "save":
                newest = max(newest, int(event.get("ts", 0)))
                # S20: puerta antes de --share. El detector de escritura no ve lo que
                # ya está guardado; un secreto viejo sigue en el fichero y en Git.
                try:
                    reject_secrets(
                        event.get("title"),
                        event.get("body"),
                        event.get("why"),
                        event.get("source"),
                        event.get("topic_key"),
                        event.get("keywords"),
                        event.get("anchor_path"),
                    )
                except ValueError as error:
                    secrets.add(
                        t(
                            f"events.jsonl line {number + 1} ({event['id']}): {error}",
                            f"events.jsonl línea {number + 1} ({event['id']}): {error}",
                        )
                    )
            count += 1
    except UnicodeDecodeError:
        return _check("fail", "events", t("not valid UTF-8", "no es UTF-8 válido"))
    except OSError as error:
        return _check(
            "fail", "events", t(f"unreadable: {error}", f"no se pudo leer: {error}")
        )
    # La última línea no vacía sin `\n` puede ser una cola rasgada: misma
    # tolerancia que el rebuild.
    if pending is not None and not torn_tail:
        invalid.add(pending)
    if invalid.total:
        total = invalid.total
        return _check(
            "fail",
            "events",
            t(
                f"{total} invalid line{'s' if total != 1 else ''}: "
                f"{_locations(invalid.items, total)}",
                f"{total} línea{'s' if total != 1 else ''} "
                f"inválida{'s' if total != 1 else ''}: "
                f"{_locations(invalid.items, total)}",
            ),
        )
    ahead = newest - time.time_ns()
    if ahead > CLOCK_SKEW_NS:
        # El orden es (ts, línea): este save va al final y bloquea el supersede de
        # su topic_key hasta que el reloj local lo alcance.
        seconds = ahead // 1_000_000_000
        return _check(
            "warn",
            "events",
            t(
                f"{count} events, newest save {seconds}s ahead of this clock: "
                "it sorts last and blocks its topic until the clock catches up",
                f"{count} eventos, el save más nuevo va {seconds}s por delante de "
                "este reloj: ordena al final y bloquea su topic hasta que lo alcance",
            ),
        )
    return _check("ok", "events", t(f"{count} events", f"{count} eventos"))


def _sessions(root: Path, secrets: _Hits) -> dict:
    sessions = Sessions(str(root))
    if not sessions.path.exists():
        return _check(
            "ok",
            "sessions",
            t("no file (created on save)", "sin fichero (se crea al guardar)"),
        )
    try:
        records = sessions.all()
    except ValueError as error:
        return _check("fail", "sessions", str(error))
    except OSError as error:
        return _check(
            "fail", "sessions", t(f"unreadable: {error}", f"no se pudo leer: {error}")
        )
    # S20: el recap también acaba en Git con --share; el detector de escritura
    # no ve lo que ya está guardado.
    for record in records:
        try:
            reject_secrets(record["summary"])
        except ValueError as error:
            secrets.add(f"sessions.jsonl {record['id']}: {error}")
    return _check(
        "ok", "sessions", t(f"{len(records)} recaps", f"{len(records)} recaps")
    )


def _db(root: Path) -> dict:
    path = root / "cairn.db"
    if not path.exists():
        return _check(
            "warn",
            "db",
            t("missing: rebuilt on open", "no existe: se reconstruye al abrir"),
        )
    try:
        with closing(
            sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
        ) as conn:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            stored = dict(conn.execute("SELECT key, value FROM meta").fetchall())
    except sqlite3.Error:
        return _check(
            "warn",
            "db",
            t("unreadable: rebuilt on open", "ilegible: se reconstruye al abrir"),
        )
    if version != SCHEMA_VERSION:
        return _check(
            "warn",
            "db",
            t(
                f"schema {version}: rebuilt on open",
                f"esquema {version}: se reconstruye al abrir",
            ),
        )
    size, mtime = fingerprint(root / "events.jsonl")
    if (stored.get("jsonl_size"), stored.get("jsonl_mtime_ns")) != (size, mtime):
        return _check(
            "warn",
            "db",
            t(
                "out of sync: rebuilt on open",
                "desincronizada: se reconstruye al abrir",
            ),
        )
    return _check("ok", "db", t("in sync", "sincronizada"))


def _l0(root: Path) -> dict:
    path = root / "MEMORY.md"
    if not path.exists():
        return _check(
            "warn",
            "l0",
            t("missing: generated on open", "no existe: se genera al abrir"),
        )
    text = _read_text(path)
    if text is None:
        return _check(
            "fail",
            "l0",
            t("unreadable (not UTF-8?)", "no se pudo leer (¿no es UTF-8?)"),
        )
    length = len(text)
    status = "ok" if length <= MAX_L0 else "fail"
    return _check(
        status,
        "l0",
        t(f"{length}/{MAX_L0} characters", f"{length}/{MAX_L0} caracteres"),
    )


def _anchors(store: Store) -> dict:
    stale = 0
    for row in store.anchor_rows():
        if is_stale(row["anchor_path"], row["anchor_hash"], store.root.parent):
            stale += 1
    if stale:
        return _check(
            "warn",
            "anchors",
            t(
                f"{stale} stale: cairn check lists them",
                f"{stale} stale: cairn check los lista",
            ),
        )
    return _check("ok", "anchors", t("no stale anchors", "sin anclas stale"))


def run(root: Path | None, personal: bool = False) -> list[dict]:
    checks = [_python(), _sqlite(), _install()]
    if root is None:
        checks.append(
            _check(
                "fail",
                "store",
                t(
                    "no store: run cairn init or --personal",
                    "no hay store: ejecuta cairn init o --personal",
                ),
            )
        )
        return checks
    checks.append(_check("ok", "store", str(root)))
    checks.append(_claude_hook(root, personal))
    checks.append(_gitignore(root))
    secrets = _Hits()
    checks.append(_events(root, secrets))
    checks.append(_sessions(root, secrets))
    if secrets:
        total = secrets.total
        checks.append(
            _check(
                "fail",
                "secrets",
                t(
                    f"{total} secret hit{'s' if total != 1 else ''}: "
                    f"{_locations(secrets.items, total)}",
                    f"{total} secreto{'s' if total != 1 else ''}: "
                    f"{_locations(secrets.items, total)}",
                ),
            )
        )
    checks.append(_db(root))
    try:
        store = Store(str(root))
    except (ValueError, sqlite3.DatabaseError) as error:
        checks.append(_check("fail", "index", str(error)))
        return checks
    checks.append(_l0(root))
    try:
        checks.append(_anchors(store))
    finally:
        store.close()
    return checks
