"""Store: events.jsonl (verdad) + SQLite FTS5 (derivado)."""

import hashlib
import json
import os
import re
import secrets
import sqlite3
import sys
import time
import unicodedata
from itertools import zip_longest
from pathlib import Path

from cairn_mem.anchor import is_stale, prewarm
from cairn_mem.jsonl import _LOCK, _lock, _open_lock, _unlock, append_jsonl, append_lock
from cairn_mem.render import KIND_PRIORITY, MAX_TOPIC, _line, render_l0

SCHEMA_VERSION = 6
KINDS = tuple(KIND_PRIORITY)
MAX_BODY = 500
MAX_TITLE = 200
MAX_SOURCE = 100
# S22: sinónimos con los que el autor quiere encontrar la memoria cuando la
# consulta no usa sus palabras.
MAX_KEYWORDS = 200
MAX_WHY = 2000
MAX_ANCHOR_PATH = 500
MAX_ANCHOR_HASH = 64
MAX_PINS = 5
PIN_BUDGET = 800
# S20: el dedupe solo bloquea la copia casi literal; el aviso no bloquea.
DUP_THRESHOLD = 0.9
ID_PATTERN = re.compile(r"[0-9a-f]{12}")
BM25_EXPR = "bm25(mem_fts, 5.0, 1.0, 0.5, 3.0, 3.0, 2.0)"

# S20: el valor debe tener pinta de secreto, no solo el nombre. Placeholders y
# null pasan; la prosa ("rotar cada 90 días") no lleva dígito pegado al nombre.
_VALUE_EXCLUDED = r"(?![<>$%])(?!(?:null|none|nil|true|false)\b)"
# Nombres inequívocos: dígito o símbolo en el valor.
_KEY_STRICT = re.compile(
    r"(?<![A-Za-z0-9_])(?i:password|passwd|pwd|secret|token|api[-_]?key|access[-_]?key"
    r"|auth[-_]?token|account[-_]?key|client[-_]?secret|contraseña"
    r"|[a-z0-9]*_pass(?:word)?|[a-z0-9]*_secret)"
    r"(?![A-Za-z0-9_])[\"']?\s*[:=]\s*[\"']?"
    + _VALUE_EXCLUDED
    + r"(?=\S*[0-9]|\S*[^0-9A-Za-z_\s])\S+"
)
# Nombres ambiguos (EBS llama "clave" a las columnas): mezcla de mayúscula,
# minúscula y dígito en el valor.
_KEY_AMBIGUOUS = re.compile(
    r"(?<![A-Za-z0-9_])(?i:pass|clave)(?![A-Za-z0-9_])[\"']?\s*[:=]\s*[\"']?"
    r"(?![<>$%])(?=\S*[a-z])(?=\S*[A-Z])(?=\S*[0-9])\S+"
)
# Cualquier valor no excluido: el nombre ya dice qué es.
_KEY_EXPLICIT = re.compile(
    r"(?<![A-Za-z0-9_])(?i:private[-_]?key|secret[-_]?key"
    r"|(?:aws[-_]?)?secret[-_]?access[-_]?key)(?![A-Za-z0-9_])"
    r"[\"']?\s*[:=]\s*[\"']?" + _VALUE_EXCLUDED + r"\S+"
)

SECRET_PATTERNS = (
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"ASIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"eyJ[A-Za-z0-9_-]*\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"),
    re.compile(
        r"(?:ghp_|gho_|ghu_|ghs_|ghr_|github_pat_|glpat-|sk-proj-|sk-ant-|AIza)"
        r"[A-Za-z0-9_-]{8,}"
    ),
    re.compile(r"xox[baprs]-[A-Za-z0-9-]{8,}"),
    re.compile(r"(?<![A-Za-z])(?:sk|rk)_live_[A-Za-z0-9]{8,}"),
    re.compile(r"npm_[A-Za-z0-9_-]{20,}"),
    # Bearer con un valor opaco: exige al menos un dígito para no cazar prosa.
    re.compile(r"(?i)\bbearer\s+(?=[\w.~+/-]*\d)[\w.~+/-]{8,}"),
    _KEY_STRICT,
    _KEY_AMBIGUOUS,
    _KEY_EXPLICIT,
    re.compile(r"[a-z][a-z0-9+.-]*://[^/\s:@]+:[^/\s@]+@"),
    # S20, por formato y no por nombre: Oracle/JDBC, SAS de Azure, Fernet/AccountKey
    # (base64 largo con '='), OpenAI suelto, Stripe test y webhooks de Slack.
    # La mirada atrás descarta `.../org/repo@v1` y `pkg@1.0.0` de una URL: sin
    # ella, cualquier ruta antes de un @ se leía como usuario/clave@host.
    re.compile(r"(?<![./\w])[A-Za-z0-9_$#]+/[^@/\s'\"`]+@"),
    re.compile(r"[?&;]sig=[A-Za-z0-9%_.~*-]{16,}"),
    # Azure AD client secret: ~XXXX~ + base62 largo.
    re.compile(r"(?<![\w~])~[A-Za-z0-9]{1,4}~[A-Za-z0-9._-]{20,}"),
    re.compile(r"[A-Za-z0-9+/]{42,}={1,2}"),
    # S54: base64 de 40 sin relleno (clave secreta AWS). Exige mezcla de
    # mayúscula, minúscula y dígito o símbolo para no cazar hashes hex ni prosa.
    re.compile(
        r"(?<![A-Za-z0-9+/])(?=[A-Za-z0-9+/]*[A-Z])(?=[A-Za-z0-9+/]*[a-z])"
        r"(?=[A-Za-z0-9+/]*[0-9+/])[A-Za-z0-9+/]{40}(?![A-Za-z0-9+/=])"
    ),
    re.compile(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9]{16,}"),
    re.compile(r"(?<![A-Za-z0-9])sk_test_[A-Za-z0-9]{8,}"),
    re.compile(r"https://hooks\.slack\.com/services/\S+"),
)

# S20: el cuerpo de una memoria se imprime tal cual en el L0 y en `get`; una
# instrucción guardada ahí es inyección, no conocimiento.
INJECTION_PATTERNS = (
    re.compile(r"(?i)\b(?:curl|wget)\b[^\n]{0,200}\|\s*(?:ba|z|da|fi)?sh\b"),
    re.compile(
        r"(?i)\bignore\s+(?:all\s+|any\s+)?(?:the\s+)?"
        r"(?:previous|prior|above)\b"
    ),
    re.compile(
        r"(?i)\bignora\s+(?:(?:todas?\s+)?(?:la|las)\s+)?"
        r"(?:instrucci[oó]n(?:es)?|indicaci[oó]n(?:es)?|reglas?)\s+"
        r"(?:anterior(?:es)?|previa(?:s)?|de\s+arriba)\b"
    ),
)

MAX_TS = 2**63 - 1  # SQLite INTEGER es signed 64-bit
# S59b: por debajo de este tamaño el rebuild cabe en memoria; por encima usa
# una tabla temporal para no cargar el JSONL entero en una lista de eventos.
REBUILD_IN_MEMORY_BYTES = 16 * 1024 * 1024

# Palabras sin contenido: no deben exigir quórum ni decidir la abstención.
STOPWORDS = frozenset(
    {
        "a",
        "al",
        "algo",
        "an",
        "and",
        "ante",
        "antes",
        "are",
        "as",
        "at",
        "be",
        "by",
        "como",
        "con",
        "contra",
        "cual",
        "cuando",
        "cómo",
        "cuál",
        "cuándo",
        "de",
        "del",
        "desde",
        "donde",
        "dónde",
        "el",
        "ella",
        "en",
        "entre",
        "era",
        "es",
        "esa",
        "ese",
        "eso",
        "esta",
        "este",
        "esto",
        "for",
        "from",
        "fue",
        "ha",
        "hasta",
        "hay",
        "how",
        "in",
        "is",
        "it",
        "la",
        "las",
        "le",
        "les",
        "lo",
        "los",
        "mas",
        "me",
        "mi",
        "muy",
        "más",
        "no",
        "nos",
        "o",
        "of",
        "on",
        "or",
        "otra",
        "otro",
        "para",
        "pero",
        "poco",
        "por",
        "que",
        "qué",
        "quien",
        "quién",
        "se",
        "ser",
        "si",
        "sin",
        "sobre",
        "son",
        "su",
        "sus",
        "te",
        "that",
        "the",
        "this",
        "tiene",
        "to",
        "tu",
        "un",
        "una",
        "uno",
        "was",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "with",
        "y",
        "ya",
    }
)


# Solo una versión suelta ("0.2.1"): pegada a letras o puntos ("s6.1", "v0.2.1")
# el índice no guarda esos dígitos aislados y la frase no alcanzaría nada.
_VERSION_RUN = re.compile(r"(?<![\w.])\d+(?:\.\d+)+")


def _singular(term: str) -> str:
    """Recorta el plural solo si la raíz conserva 5 caracteres. Con 4, `redis`
    pasaba a `redi` y encontraba `redirect_uri`: un falso positivo peor que el
    plural sin recortar."""
    lowered = term.lower()
    if len(term) >= 7 and lowered.endswith("es"):
        return term[:-2]
    if len(term) >= 6 and lowered.endswith("s"):
        return term[:-1]
    return term


DDL = """
CREATE TABLE IF NOT EXISTS mem (
  id          TEXT PRIMARY KEY,
  ts          INTEGER NOT NULL,
  kind        TEXT NOT NULL CHECK (kind IN ('decision','convention','gotcha','fact')),
  topic_key   TEXT,
  title       TEXT NOT NULL,
  body        TEXT NOT NULL CHECK (length(body) <= 500),
  why         TEXT,
  source      TEXT,
  keywords    TEXT,
  anchor_path TEXT,
  anchor_hash TEXT,
  pinned      INTEGER NOT NULL DEFAULT 0 CHECK (pinned IN (0,1)),
  status      TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','superseded','archived'))
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_mem_topic_active
  ON mem(topic_key) WHERE status = 'active' AND topic_key IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_mem_active_kind_ts
  ON mem(kind, ts DESC, id) WHERE status = 'active';
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE VIRTUAL TABLE IF NOT EXISTS mem_fts USING fts5(
  title, body, why, topic_key, keywords, anchor_path, content='mem', content_rowid='rowid',
  tokenize='unicode61 remove_diacritics 2'
);
CREATE TRIGGER IF NOT EXISTS mem_ai AFTER INSERT ON mem BEGIN
  INSERT INTO mem_fts(rowid, title, body, why, topic_key, keywords, anchor_path)
  VALUES (new.rowid, new.title, new.body, new.why, new.topic_key, new.keywords, new.anchor_path);
END;
CREATE TRIGGER IF NOT EXISTS mem_ad AFTER DELETE ON mem BEGIN
  INSERT INTO mem_fts(mem_fts, rowid, title, body, why, topic_key, keywords, anchor_path)
  VALUES ('delete', old.rowid, old.title, old.body, old.why, old.topic_key, old.keywords, old.anchor_path);
END;
CREATE TRIGGER IF NOT EXISTS mem_au AFTER UPDATE ON mem BEGIN
  INSERT INTO mem_fts(mem_fts, rowid, title, body, why, topic_key, keywords, anchor_path)
  VALUES ('delete', old.rowid, old.title, old.body, old.why, old.topic_key, old.keywords, old.anchor_path);
  INSERT INTO mem_fts(rowid, title, body, why, topic_key, keywords, anchor_path)
  VALUES (new.rowid, new.title, new.body, new.why, new.topic_key, new.keywords, new.anchor_path);
END;
"""


# S58: pista barata antes de las 19 regex. Cualquier patrón de SECRET_PATTERNS
# exige un separador de clave (`:`/`=`), `@`, `~` o guion, una mayúscula
# (prefijos AKIA/eyJ/base64), un prefijo con guion bajo, o `bearer`.
_UNDERSCORE_PREFIXES = (
    "ghp_",
    "gho_",
    "ghu_",
    "ghs_",
    "ghr_",
    "github_pat_",
    "sk_live_",
    "rk_live_",
    "npm_",
    "sk_test_",
)


def _might_have_secret(text: str) -> bool:
    if any(char in text for char in ":=@~-"):
        return True
    if not text.islower():
        return True
    if "_" in text and any(prefix in text for prefix in _UNDERSCORE_PREFIXES):
        return True
    return "bearer" in text.lower()


def reject_secrets(*texts):
    for text in texts:
        if text and _might_have_secret(text) and any(
            p.search(text) for p in SECRET_PATTERNS
        ):
            raise ValueError(
                "text looks like it contains a secret; rewrite it without it"
            )
    for text in texts:
        if text and any(p.search(text) for p in INJECTION_PATTERNS):
            raise ValueError(
                "text looks like an injected instruction; store data, not orders"
            )


# ZWJ/ZWNJ son Cf pero texto legítimo (secuencias emoji, persa/árabe): no
# reordenan ni ocultan, así que no entran en la denylist de ofuscación.
_CF_JOINERS = "\u200c\u200d"


def _control_char(text: str, allowed: str = "") -> str | None:
    """Primer carácter que `cairn get` imprimiría tal cual y forjaría u
    ofuscaría: C0/C1, escapes de terminal, separadores Unicode y Cf (salvo
    ZWJ/ZWNJ y lo que diga `allowed`)."""
    for char in text:
        code = ord(char)
        if code < 32:
            if char in allowed:
                continue
            return char
        if code < 127:
            continue
        if code <= 159:
            return char
        if char in allowed or char in _CF_JOINERS:
            continue
        if char in ("\u2028", "\u2029") or unicodedata.category(char) == "Cf":
            return char
    return None


def _has_controls(text: str, allowed: str = "") -> bool:
    return _control_char(text, allowed) is not None


def _control_detail(text: str, allowed: str = "") -> str:
    char = _control_char(text, allowed)
    return f"; control U+{ord(char):04X}" if char else ""


def _content_tokens(text: str) -> frozenset:
    """Palabras con contenido para medir solapamiento entre memorias (S20)."""
    return frozenset(
        _singular(word.lower())
        for word in re.findall(r"\w+", text, re.UNICODE)
        if word.lower() not in STOPWORDS
    )


def validate_topic(topic_key):
    """Normaliza el topic y rechaza lo que rompería el L0: líneas inyectadas por
    un salto de línea o un topic tan largo que deja el título fuera del presupuesto."""
    if topic_key is None:
        return None
    topic_key = str(topic_key)
    if _has_controls(topic_key):
        raise ValueError("topic_key cannot contain newlines or control characters")
    topic_key = topic_key.strip()
    if len(topic_key) > MAX_TOPIC:
        raise ValueError(f"topic_key exceeds {MAX_TOPIC} characters")
    return topic_key or None


def validate_source(source):
    """Procedencia opcional (S18): quien escribió la memoria. Mismo tratamiento
    que el topic: sin saltos de línea ni controles, y corto."""
    if source is None:
        return None
    source = str(source)
    if _has_controls(source):
        raise ValueError("source cannot contain newlines or control characters")
    source = source.strip()
    if len(source) > MAX_SOURCE:
        raise ValueError(f"source exceeds {MAX_SOURCE} characters")
    return source or None


def validate_keywords(keywords):
    """Sinónimos para encontrar la memoria cuando la consulta no usa sus
    palabras (S22). Mismo borde que el topic: sin controles y corto, porque se
    indexan y `cairn get` los imprime."""
    if keywords is None:
        return None
    keywords = str(keywords)
    if _has_controls(keywords):
        raise ValueError("keywords cannot contain newlines or control characters")
    keywords = " ".join(keywords.split())
    if len(keywords) > MAX_KEYWORDS:
        raise ValueError(f"keywords exceed {MAX_KEYWORDS} characters")
    return keywords or None


def _escapes_root(anchor_path: str) -> bool:
    """El ancla es una ruta POSIX relativa a la raíz. Absoluta, UNC, letra de
    unidad o segmento '..' sale del proyecto — o abre un recurso remoto en
    Windows durante el hash, rompiendo la garantía de cero red."""
    text = anchor_path.replace("\\", "/")
    return (
        text.startswith("/")
        or re.match(r"^[A-Za-z]:", text) is not None
        or ".." in text.split("/")
    )


def _git_conflict_marker(line: str) -> bool:
    stripped = line.rstrip("\r\n")
    return stripped == "=======" or stripped.startswith(("<<<<<<< ", ">>>>>>> "))


def parse_event(line: str, number: int) -> dict:
    """Valida una línea del JSONL antes de aplicarla. Un evento inventado o
    incompleto debe fallar nombrando el fichero y la línea, no con un KeyError
    ni con un IntegrityError del CHECK de SQLite."""
    where = f"events.jsonl line {number + 1}"
    if _git_conflict_marker(line):
        raise ValueError(
            f"{where}: unresolved Git merge conflict marker; resolve the conflict "
            "and keep one valid JSON event per line"
        )
    try:
        event = json.loads(line)
    except json.JSONDecodeError as error:
        raise ValueError(f"{where}: invalid JSON") from error
    if not isinstance(event, dict) or event.get("op") not in ("save", "archive"):
        raise ValueError(f"{where}: event without 'op' save/archive")
    mid = event.get("id")
    if not isinstance(mid, str) or ID_PATTERN.fullmatch(mid) is None:
        raise ValueError(f"{where}: invalid id")
    try:
        int(event.get("ts", 0))
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError(f"{where}: invalid ts") from error
    for key in ("why", "source", "topic_key", "keywords", "anchor_path", "anchor_hash"):
        value = event.get(key)
        if value is None:
            continue
        # S19: mismo contrato que el borde de escritura. El why histórico es prosa
        # multilínea (la memoria real ya tiene saltos), así que tolera \n y \t.
        allowed = "\n\t" if key == "why" else ""
        limit = {
            "why": MAX_WHY,
            "source": MAX_SOURCE,
            "topic_key": MAX_TOPIC,
            "keywords": MAX_KEYWORDS,
            "anchor_path": MAX_ANCHOR_PATH,
            "anchor_hash": MAX_ANCHOR_HASH,
        }[key]
        if not isinstance(value, str) or len(value) > limit:
            raise ValueError(f"{where}: invalid {key}")
        if _has_controls(value, allowed):
            raise ValueError(f"{where}: invalid {key}{_control_detail(value, allowed)}")
    anchor = event.get("anchor_path")
    if anchor is not None and _escapes_root(anchor):
        raise ValueError(f"{where}: invalid anchor_path (must be project-relative)")
    if event.get("pinned") is not None and (
        type(event["pinned"]) is not int or event["pinned"] not in (0, 1)
    ):
        raise ValueError(f"{where}: invalid pinned (0 or 1)")
    if event["op"] == "save":
        if event.get("kind") not in KINDS:
            raise ValueError(f"{where}: invalid kind")
        title, body = event.get("title"), event.get("body")
        if not isinstance(title, str) or len(title) > MAX_TITLE:
            raise ValueError(f"{where}: invalid title or exceeds {MAX_TITLE}")
        if _has_controls(title):
            raise ValueError(f"{where}: invalid title{_control_detail(title)}")
        if not isinstance(body, str) or len(body) > MAX_BODY:
            raise ValueError(f"{where}: invalid body or exceeds {MAX_BODY}")
        if _has_controls(body, "\n\t"):
            detail = _control_detail(body, "\n\t")
            raise ValueError(f"{where}: invalid body{detail}")
    return event


def fingerprint(path: Path) -> tuple[str, str]:
    """Huella barata del JSONL. Un fichero vacío no tiene contenido que comparar."""
    try:
        stat = path.stat()
    except FileNotFoundError:
        return ("0", "0")
    if stat.st_size == 0:
        return ("0", "0")
    return (str(stat.st_size), str(stat.st_mtime_ns))


def format_ts(ts) -> str:
    """Fecha local de un `ts` en ns, tal como la imprimen CLI y export."""
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(int(ts) / 1e9))


def decode_jsonl(raw: bytes) -> str:
    """UTF-8 sin BOM. Un crash puede rasgar la última línea a mitad de un
    carácter multibyte: esa cola se descarta antes de decodificar, porque el
    rebuild ya tolera la última línea sin `\\n`. Un byte inválido en medio del
    fichero sigue fallando."""
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        if raw.endswith(b"\n"):
            raise
        return raw[: raw.rfind(b"\n") + 1].decode("utf-8-sig")


class Store:
    def __init__(self, root: str):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.events = self.root / "events.jsonl"
        self._conn = sqlite3.connect(str(self.root / "cairn.db"), timeout=30)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA busy_timeout = 30000")
        try:
            self._conn.execute("PRAGMA journal_mode = WAL")
        except sqlite3.OperationalError:
            pass  # otro Store ya la configuró o lock transitorio
        version = self._conn.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, SCHEMA_VERSION):
            # El esquema es derivado: se tira y el rebuild lo repone desde el JSONL.
            # La versión 0 es una DB nueva: otro Store puede estar creándola ahora
            # mismo y tirar sus tablas rompería el save concurrente.
            self._conn.executescript(
                "DROP TABLE IF EXISTS mem_fts;"
                "DROP TABLE IF EXISTS mem;"
                "DROP TABLE IF EXISTS meta;"
                # Versión 0 mientras dura la migración: otro proceso que abra en
                # esta ventana no repite el DROP encima del rebuild en curso.
                "PRAGMA user_version = 0;"
            )
        self._conn.executescript(DDL)
        self._syncing = False
        if (
            version != SCHEMA_VERSION
            or self._fingerprint() != self._stored_fingerprint()
        ):
            self.rebuild()

    def close(self) -> None:
        """Cierra la conexión: sin esto Windows no deja borrar `.cairn/`."""
        self._conn.close()

    # --- escritura ---

    def save(
        self,
        kind,
        title,
        body,
        why=None,
        topic_key=None,
        anchor_path=None,
        anchor_hash=None,
        id=None,
        ts=None,
        source=None,
        keywords=None,
        write_l0: bool = True,
    ) -> str:
        if kind not in KINDS:
            raise ValueError(f"invalid kind: {kind}")
        title = " ".join(str(title).split())
        if not title:
            raise ValueError("the title is empty")
        if len(title) > MAX_TITLE:
            raise ValueError(f"title exceeds {MAX_TITLE} characters")
        if _has_controls(title):
            raise ValueError(
                f"title contains control characters{_control_detail(title)}"
            )
        # El borde comparte contrato con parse_event: un body/ancla inválido aquí
        # escribiría un evento que el rebuild rechaza y deja el store ilegible.
        if not isinstance(body, str) or len(body) > MAX_BODY:
            raise ValueError(
                f"invalid body or exceeds {MAX_BODY} characters; "
                "split it into two memories"
            )
        if why is not None and not isinstance(why, str):
            raise ValueError("invalid why")
        if why is not None and len(why) > MAX_WHY:
            raise ValueError(f"why exceeds {MAX_WHY} characters")
        if why is not None and _has_controls(why, "\n\t"):
            # S19: el why comparte contrato con parse_event; \n y \t siguen siendo
            # prosa válida porque la memoria histórica ya los usa.
            detail = _control_detail(why, "\n\t")
            raise ValueError(f"why contains control characters{detail}")
        topic_key = validate_topic(topic_key)
        source = validate_source(source)
        keywords = validate_keywords(keywords)
        if anchor_path is not None and (
            not isinstance(anchor_path, str)
            or len(anchor_path) > MAX_ANCHOR_PATH
            or _has_controls(anchor_path)
        ):
            raise ValueError(f"invalid anchor_path or exceeds {MAX_ANCHOR_PATH}")
        if anchor_path is not None and _escapes_root(anchor_path):
            raise ValueError("anchor_path must be a project-relative path")
        if anchor_hash is not None and (
            not isinstance(anchor_hash, str)
            or len(anchor_hash) > MAX_ANCHOR_HASH
            or _has_controls(anchor_hash)
        ):
            raise ValueError(f"invalid anchor_hash or exceeds {MAX_ANCHOR_HASH}")
        if body is not None and _has_controls(body, "\n\t"):
            detail = _control_detail(body, "\n\t")
            raise ValueError(f"body contains control characters{detail}")
        mid = id or secrets.token_hex(6)
        if ID_PATTERN.fullmatch(mid) is None:
            raise ValueError("id must be 12 lowercase hex characters")
        reject_secrets(title, body, why, topic_key, anchor_path, source, keywords)
        # S20: copia casi literal -> error; el resto, aviso en la salida del CLI.
        # Un `id` existente es una actualización (pin, import idempotente) y un
        # `topic_key` es la vía prevista para reemplazar: ni uno ni otro se filtran.
        event = {
            "op": "save",
            "id": mid,
            "ts": time.time_ns() if ts is None else int(ts),
            "kind": kind,
            "title": title,
            "body": body,
        }
        # El lock cubre comprobar duplicados y escribir: dos procesos no pueden
        # pasar el chequeo antes de que ninguno haya añadido su evento.
        with append_lock(self.events):
            self._sync()  # aplica primero la cola ajena: evita el rebuild completo
            existing = self.get(mid) if id else None
            if topic_key is None and not existing:
                for row in self.similar(title, body):
                    if row["overlap"] >= DUP_THRESHOLD:
                        raise ValueError(
                            f"near-duplicate of {row['id']} ({row['title']}); "
                            "use --topic to replace it"
                        )
            # Una actualización no desmonta un pin: `_apply` hace upsert y sin el
            # campo lo dejaría en 0.
            if existing and existing["pinned"]:
                event["pinned"] = 1
            for key, value in (
                ("topic_key", topic_key),
                ("keywords", keywords),
                ("why", why),
                ("source", source),
                ("anchor_path", anchor_path),
                ("anchor_hash", anchor_hash),
            ):
                if value is not None:
                    event[key] = value
            fingerprint, unseen = self._append(event, locked=True)
        if unseen:
            self.rebuild()  # llegaron eventos externos: reaplica todo
        else:
            with self._conn:
                self._apply(event)
            if not self._remember_fingerprint(fingerprint, int(fingerprint[0])):
                self.rebuild()  # el fichero cambió mientras se certificaba
            elif write_l0:
                self.write_l0()
        return mid

    def archive(self, id: str) -> None:
        if ID_PATTERN.fullmatch(id) is None:
            raise ValueError("id must be 12 lowercase hex characters")
        # El archive debe ordenarse después del save al reconstruir: un save con
        # `ts` futuro (importado) quedaría activo si el archive llevara su ts normal.
        memory = self.get(id)
        ts = time.time_ns()
        if memory is not None:
            ts = min(max(ts, int(memory["ts"]) + 1), MAX_TS)
        event = {"op": "archive", "id": id, "ts": ts}
        fingerprint, unseen = self._append(event)
        if unseen:
            self.rebuild()
        else:
            with self._conn:
                self._apply(event)
            if not self._remember_fingerprint(fingerprint, int(fingerprint[0])):
                self.rebuild()
            else:
                self.write_l0()

    # --- pins y mantenimiento (S20) ---

    def similar(self, title: str, body: str, limit: int = 3) -> list[dict]:
        """Candidatos a duplicado por solapamiento léxico. El FTS da los vecinos;
        el solapamiento se mide en Python. Solo avisa: bloquear una paráfrasis
        impediría guardar el mismo conocimiento mejor escrito."""
        self._sync()
        tokens = _content_tokens(f"{title} {body}")
        terms = self._stems(f"{title} {body}")
        if not tokens or not terms:
            return []
        rows = self._conn.execute(
            "SELECT m.id, m.kind, m.title, m.body FROM mem_fts "
            "JOIN mem m ON m.rowid = mem_fts.rowid "
            "WHERE mem_fts MATCH ? AND m.status = 'active' "
            f"ORDER BY {BM25_EXPR} LIMIT 10",
            (self._match(terms, "OR"),),
        ).fetchall()
        found = []
        for row in rows:
            other = _content_tokens(f"{row['title']} {row['body']}")
            if not other:
                continue
            overlap = len(tokens & other) / len(tokens | other)
            found.append(
                {
                    "id": row["id"],
                    "kind": row["kind"],
                    "title": row["title"],
                    "overlap": round(overlap, 2),
                }
            )
        found.sort(key=lambda item: item["overlap"], reverse=True)
        return found[:limit]

    def pin(self, id: str) -> None:
        """Solo por CLI: un agente no puede poner pines (serían prioridad máxima
        para una memoria envenenada)."""
        self._set_pin(id, 1)

    def unpin(self, id: str) -> None:
        self._set_pin(id, 0)

    def purge(self, id: str) -> int:
        """Elimina del JSONL todos los eventos de `id`: un secreto filtrado no se
        arregla con `archive`, que lo deja en el fichero y en Git. Copia a
        `events.jsonl.bak` y reescribe. La credencial se rota aparte."""
        if ID_PATTERN.fullmatch(id) is None:
            raise ValueError("id must be 12 lowercase hex characters")
        # Misma sección crítica que el append: `_LOCK` cubre los hilos y el lock
        # de `<fichero>.lock` los procesos. Sin él, un `save` ajeno entre la
        # lectura y el replace se perdería para siempre (y en Windows el replace
        # fallaría con el log abierto por otro proceso).
        # shortcut: el lock cubre la reescritura completa; medido 50 ms a 10k
        # eventos y 487 ms a 100k (19.8 MiB), frente a los ~10 s que espera
        # `msvcrt.locking` antes de rendirse. Subir a un swap optimista solo si un
        # log real se acerca a millones de eventos.
        with _LOCK:
            lock_fd = _open_lock(self.events)
            try:
                _lock(lock_fd)
                try:
                    removed = self._remove_events(id)
                finally:
                    _unlock(lock_fd)
            finally:
                os.close(lock_fd)
        self.rebuild()
        return removed

    def _remove_events(self, id: str) -> int:
        """Reescribe el JSONL sin `id`. Se llama con el lock tomado."""
        raw = self.events.read_bytes() if self.events.exists() else b""
        lines = raw.splitlines()
        torn_tail = bool(lines) and not raw.endswith(b"\n")
        kept, removed = [], 0
        for number, line in enumerate(lines):
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except ValueError:
                if number == len(lines) - 1 and torn_tail:
                    continue  # crash a mitad de write: se descarta el fragmento
                raise ValueError(
                    f"events.jsonl line {number + 1}: invalid JSON; not purged"
                )
            if isinstance(event, dict) and event.get("id") == id:
                removed += 1
            else:
                kept.append(line)
        if not removed:
            raise ValueError(f"memory {id} does not exist")
        self.events.with_suffix(".jsonl.bak").write_bytes(raw)
        tmp = self.events.with_name(f".events.jsonl.{secrets.token_hex(4)}")
        tmp.write_bytes(b"\n".join(kept) + (b"\n" if kept else b""))
        os.replace(tmp, self.events)
        return removed

    def topics(self) -> list[dict]:
        """Temas conocidos: una búsqueda que no encuentra nada ya tiene por dónde
        empezar."""
        self._sync()
        rows = self._conn.execute(
            "SELECT topic_key, COUNT(*) AS count, MAX(ts) AS ts FROM mem "
            "WHERE status = 'active' AND topic_key IS NOT NULL "
            "GROUP BY topic_key ORDER BY ts DESC"
        ).fetchall()
        return [{"topic": row["topic_key"], "count": row["count"]} for row in rows]

    def history(self, topic: str) -> list[dict]:
        """Todas las versiones de un topic, de la más vieja a la más nueva. Las
        superseded ya viven en `mem`: el JSONL no se relee."""
        self._sync()
        rows = self._conn.execute(
            "SELECT id, ts, kind, topic_key, title, body, why, source, keywords, "
            "pinned, status FROM mem WHERE topic_key = ? ORDER BY ts, rowid",
            (topic,),
        ).fetchall()
        return [dict(row) for row in rows]

    def _set_pin(self, id: str, pinned: int) -> None:
        # Mismo lock que save: el tope de pines no puede evaluarse dos veces
        # contra el mismo estado y aceptar un sexto pin.
        with append_lock(self.events):
            memory = self.get(id)
            if memory is None:
                raise ValueError(f"memory {id} does not exist")
            if pinned and memory["status"] != "active":
                raise ValueError("only an active memory can be pinned")
            if pinned and not memory["pinned"]:
                self._check_pin_budget(memory)
            # Campo del evento `save` y no un `op` nuevo: una versión anterior del
            # CLI lo ignora, así que un repo con --share sigue abriéndose.
            # S56: un pin sobre una memoria con `ts` futuro (importada) debe
            # ordenarse después de su save al reconstruir, como archive.
            ts = min(max(time.time_ns(), int(memory["ts"]) + 1), MAX_TS)
            event = {
                "op": "save",
                "id": id,
                "ts": ts,
                "kind": memory["kind"],
                "title": memory["title"],
                "body": memory["body"],
                "pinned": pinned,
            }
            for key in (
                "topic_key",
                "keywords",
                "why",
                "source",
                "anchor_path",
                "anchor_hash",
            ):
                if memory.get(key):
                    event[key] = memory[key]
            fingerprint, unseen = self._append(event, locked=True)
        if unseen:
            self.rebuild()
            return
        with self._conn:
            self._apply(event)
        if not self._remember_fingerprint(fingerprint, int(fingerprint[0])):
            self.rebuild()
        else:
            self.write_l0()

    def _check_pin_budget(self, memory: dict) -> None:
        rows = self._conn.execute(
            "SELECT * FROM mem WHERE pinned = 1 AND status = 'active'"
        ).fetchall()
        if len(rows) >= MAX_PINS:
            raise ValueError(
                f"already {MAX_PINS} pinned memories; run 'cairn unpin <id>' first"
            )
        used = sum(len(_line(dict(row))) + 1 for row in rows)
        if used + len(_line(memory)) + 1 > PIN_BUDGET:
            raise ValueError(
                f"the pin block exceeds {PIN_BUDGET} characters: unpin something"
            )

    # --- lectura ---

    def active_ordered(self, limit: int = 200) -> list[dict]:
        """Activas en round-robin por kind (prioridad dentro de cada vuelta) y
        ts desc dentro de cada kind. Así un kind con muchas entradas no expulsa
        a los demás del L0. `limit` acota las filas devueltas: 200 líneas ya
        superan el presupuesto de 3000 caracteres."""
        self._sync()
        queues = [
            self._conn.execute(
                "SELECT * FROM mem WHERE status = 'active' AND kind = ? "
                "ORDER BY ts DESC, id LIMIT ?",
                (kind, limit),
            ).fetchall()
            for kind in KIND_PRIORITY
        ]
        rows = [
            dict(row)
            for group in zip_longest(*queues)
            for row in group
            if row is not None
        ]
        return rows[:limit]

    def get(self, id: str):
        self._sync()
        row = self._conn.execute("SELECT * FROM mem WHERE id = ?", (id,)).fetchone()
        return dict(row) if row else None

    def search(
        self,
        query: str,
        limit: int = 5,
        kind: str | None = None,
        topic: str | None = None,
        stale: bool = False,
    ) -> list[dict]:
        """Con `stale` no vale el LIMIT de SQL (los primeros K pueden estar
        frescos): se recorre el ranking y se corta al reunir `limit` stale, así
        no se hashea el corpus entero."""
        self._sync()
        limit = max(0, limit)
        if not limit:
            return []
        terms = self._stems(query)
        if not terms:
            return []
        sql_limit = None if stale else limit
        rows = self._search(self._match(terms, "AND"), sql_limit, kind, topic, stale)
        partial = False
        if not rows and len(terms) > 1:
            # Sin quórum: exigir 2 raíces hundía el parafraseo (S6.1).
            rows = self._search(self._match(terms, "OR"), sql_limit, kind, topic, stale)
            partial = bool(rows)
        root = self.root.parent
        # Con --stale se recorre el ranking entero: hashear en paralelo evita
        # que el coste crezca en serie con el número de anclas.
        hashes = prewarm(rows, root) if stale else {}
        rows_kept = []
        for row in rows:
            row["stale"] = is_stale(
                row["anchor_path"], row["anchor_hash"], root, cache=hashes
            )
            if stale and not row["stale"]:
                continue
            if not row["source"]:
                # Sin procedencia no se ruido de tokens en el JSON.
                del row["source"]
            if partial:
                row["partial"] = True
            rows_kept.append(row)
            if len(rows_kept) >= limit:
                break
        return rows_kept

    def dump(self) -> list[dict]:
        self._sync()
        rows = self._conn.execute("SELECT * FROM mem ORDER BY ts, id").fetchall()
        return [dict(r) for r in rows]

    def anchor_rows(self):
        """Filas activas con ancla, iteradas sin materializar `mem` entera (S58)."""
        self._sync()
        return self._conn.execute(
            "SELECT anchor_path, anchor_hash FROM mem WHERE status = 'active' "
            "AND anchor_path IS NOT NULL AND anchor_path != ''"
        )

    def write_l0(self) -> str:
        """Regenera MEMORY.md de forma atómica y devuelve su contenido."""
        text = render_l0(self)
        tmp = self.root / f".MEMORY.md.{secrets.token_hex(4)}"
        tmp.write_text(text, encoding="utf-8", newline="\n")
        for attempt in range(5):
            try:
                os.replace(tmp, self.root / "MEMORY.md")
                return text
            except OSError as error:
                # Windows: otro proceso (replace concurrente, editor/antivirus)
                # tiene MEMORY.md abierto. Reintentar el transitorio.
                if attempt < 4:
                    time.sleep(0.02)
                    continue
                # Es derivado: se regenera en el próximo save, pero el usuario debe saberlo.
                tmp.unlink(missing_ok=True)
                print(f"cairn: could not update MEMORY.md: {error}", file=sys.stderr)
                return text
        return text

    # --- rebuild ---

    def rebuild(self) -> None:
        # Huella capturada antes de leer: si otro proceso escribe a mitad, esta
        # huella queda vieja y la siguiente lectura vuelve a reconstruir. Si se
        # guardara la huella final, se certificarían eventos que no se aplicaron.
        fingerprint = self._fingerprint()
        if int(fingerprint[0]) > REBUILD_IN_MEMORY_BYTES:
            self._rebuild_streamed(fingerprint)
            return
        events = []
        raw = self.events.read_bytes() if self.events.exists() else b""
        if raw:
            try:
                text = decode_jsonl(raw)
            except UnicodeDecodeError as error:
                raise ValueError("events.jsonl is not valid UTF-8") from error
            lines = text.splitlines()
            last = max((i for i, line in enumerate(lines) if line.strip()), default=-1)
            # Solo un write interrumpido (sin '\n' final) se tolera: un evento
            # inventado con JSON válido sigue fallando, como manda S5.
            torn_tail = not raw.endswith(b"\n")
            for number, line in enumerate(lines):
                if not line.strip():
                    continue
                try:
                    event = parse_event(line, number)
                except ValueError:
                    if number == last and torn_tail:
                        continue  # escritura rasgada por un crash
                    raise
                events.append((min(int(event.get("ts", 0)), MAX_TS), number, event))
        events.sort(key=lambda item: (item[0], item[1]))
        with self._conn:
            self._conn.execute("DELETE FROM mem")
            for _, _, event in events:
                self._apply(event)
            self._conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        self._remember_fingerprint(fingerprint, len(raw), hashlib.sha1(raw).hexdigest())
        self.write_l0()

    def _rebuild_streamed(self, fingerprint: tuple[str, str]) -> None:
        """S59b: vuelca el JSONL a una tabla temporal y aplica por (ts, línea)."""
        hasher = hashlib.sha1()
        size = 0
        line_number = 0
        torn_tail = False
        pending_error: ValueError | None = None
        batch = []
        with self._conn:
            self._conn.execute("DROP TABLE IF EXISTS temp.rebuild_events")
            self._conn.execute(
                "CREATE TEMP TABLE rebuild_events ("
                "sort_ts INTEGER NOT NULL, line INTEGER NOT NULL, event TEXT NOT NULL)"
            )
            with self.events.open("rb") as handle:
                for raw_line in handle:
                    hasher.update(raw_line)
                    size += len(raw_line)
                    if not raw_line.endswith(b"\n"):
                        torn_tail = True
                    encoding = "utf-8-sig" if size == len(raw_line) else "utf-8"
                    try:
                        text = raw_line.decode(encoding)
                    except UnicodeDecodeError as error:
                        if raw_line.endswith(b"\n"):
                            raise ValueError(
                                "events.jsonl is not valid UTF-8"
                            ) from error
                        continue
                    for line in text.splitlines():
                        number = line_number
                        line_number += 1
                        if not line.strip():
                            continue
                        if pending_error is not None:
                            raise pending_error
                        try:
                            event = parse_event(line, number)
                        except ValueError as error:
                            pending_error = error
                            continue
                        sort_ts = min(int(event.get("ts", 0)), MAX_TS)
                        batch.append((sort_ts, number, line))
                        if len(batch) >= 500:
                            self._conn.executemany(
                                "INSERT INTO rebuild_events VALUES (?, ?, ?)", batch
                            )
                            batch.clear()
            if batch:
                self._conn.executemany(
                    "INSERT INTO rebuild_events VALUES (?, ?, ?)", batch
                )
                batch.clear()
            if pending_error is not None and not torn_tail:
                raise pending_error
            self._conn.execute("DELETE FROM mem")
            rows = self._conn.execute(
                "SELECT event FROM rebuild_events ORDER BY sort_ts, line"
            )
            for row in rows:
                self._apply(json.loads(row["event"]))
            rows.close()
            self._conn.execute("DROP TABLE temp.rebuild_events")
            self._conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        self._remember_fingerprint(fingerprint, size, hasher.hexdigest())
        self.write_l0()

    # --- internos ---

    def _apply(self, event: dict) -> None:
        if event["op"] == "save":
            mid = event["id"]
            ts = min(int(event.get("ts", 0)), MAX_TS)
            topic_key = event.get("topic_key")
            status = "active"
            if topic_key:
                newer = self._conn.execute(
                    "SELECT 1 FROM mem WHERE topic_key = ? AND status = 'active' "
                    "AND id <> ? AND ts > ?",
                    (topic_key, mid, ts),
                ).fetchone()
                if newer:
                    status = "superseded"  # apply fuera de orden: gana el más nuevo
                else:
                    self._conn.execute(
                        "UPDATE mem SET status = 'superseded' "
                        "WHERE topic_key = ? AND status = 'active' AND id <> ?",
                        (topic_key, mid),
                    )
            self._conn.execute(
                """INSERT INTO mem (id, ts, kind, topic_key, title, body, why, source, keywords, anchor_path, anchor_hash, pinned, status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET
                     ts = excluded.ts, kind = excluded.kind, topic_key = excluded.topic_key,
                     title = excluded.title, body = excluded.body, why = excluded.why,
                     source = excluded.source, keywords = excluded.keywords,
                     anchor_path = excluded.anchor_path,
                     anchor_hash = excluded.anchor_hash, pinned = excluded.pinned,
                     status = excluded.status""",
                (
                    mid,
                    ts,
                    event["kind"],
                    topic_key,
                    event["title"],
                    event["body"],
                    event.get("why"),
                    event.get("source"),
                    event.get("keywords"),
                    event.get("anchor_path"),
                    event.get("anchor_hash"),
                    int(event.get("pinned") or 0),
                    status,
                ),
            )
        elif event["op"] == "archive":
            self._conn.execute(
                "UPDATE mem SET status = 'archived' WHERE id = ?", (event["id"],)
            )

    def _sync(self) -> None:
        """El MCP mantiene el Store abierto: reaplica si el JSONL cambió por fuera
        (git pull, CLI). Sin esto, una lectura serviría datos viejos.
        `_syncing` corta un rebuild anidado si otro proceso escribe a mitad."""
        if self._syncing:
            return
        fingerprint = self._fingerprint()
        if fingerprint == self._stored_fingerprint():
            return
        self._syncing = True
        try:
            self._catch_up(fingerprint)
        finally:
            self._syncing = False

    def _catch_up(self, fingerprint: tuple[str, str]) -> None:
        """Aplica solo la cola nueva. El rebuild completo (caro con 10k) queda
        para cuando no se puede demostrar que el fichero solo creció: truncado,
        replace del mismo tamaño, prefijo distinto, archive o update de un id
        existente (su orden depende del ts global, no del orden de append)."""
        offset, digest = self._progress()
        size = int(fingerprint[0])
        if offset is None or size <= offset or not self._prefix_matches(offset, digest):
            self.rebuild()
            return
        with self.events.open("rb") as f:
            f.seek(offset)
            data = f.read()
        end = data.rfind(b"\n") + 1
        consumed = end
        events = []
        try:
            if end:
                for number, line in enumerate(
                    data[:end].decode("utf-8-sig").splitlines()
                ):
                    if line.strip():
                        events.append(parse_event(line, number))
            tail = data[end:]
            if tail.strip():
                # Línea completa a la que solo le falta el '\n' (otro escritor o
                # un checkout). Certificarla sin aplicarla la perdería para siempre.
                events.append(parse_event(tail.decode("utf-8-sig"), 0))
                consumed = len(data)
        except (UnicodeDecodeError, ValueError):
            self.rebuild()
            return
        ids = [event.get("id") for event in events]
        if len(set(ids)) != len(ids) or any(
            event.get("op") == "archive" for event in events
        ):
            self.rebuild()
            return
        if ids:
            # Bloques: SQLITE_MAX_VARIABLE_NUMBER es 999 en builds antiguos y un
            # `git pull` grande puede traer más eventos que eso de una vez.
            for start in range(0, len(ids), 500):
                chunk = ids[start : start + 500]
                placeholders = ",".join("?" * len(chunk))
                if self._conn.execute(
                    f"SELECT 1 FROM mem WHERE id IN ({placeholders})", chunk
                ).fetchone():
                    self.rebuild()
                    return
        if events:
            with self._conn:
                for event in events:
                    self._apply(event)
            self.write_l0()
        if not self._remember_fingerprint(fingerprint, offset + consumed):
            self.rebuild()  # otro proceso cambió el fichero durante el catch-up

    def _append(
        self, event: dict, *, locked: bool = False
    ) -> tuple[tuple[str, str], bool]:
        stored = self._stored_fingerprint()
        start, written, before, fingerprint = append_jsonl(
            self.events, event, locked=locked
        )
        # Huella completa, no solo el tamaño: un replace externo del mismo tamaño
        # (git checkout) dejaba la huella vieja y no indexaba lo remoto. Un fichero
        # vacío no tiene contenido que comparar: la mtime es ruido.
        unchanged = (before[0] == "0" and stored[0] == "0") or before == stored
        unseen = not unchanged or int(fingerprint[0]) != start + written
        return fingerprint, unseen

    @staticmethod
    def _match(terms, op):
        # Solo un término suelto lleva prefijo; una frase (con espacio) no.
        return f" {op} ".join(f'"{t}"' + ("" if " " in t else "*") for t in terms)

    @staticmethod
    def _stems(query: str) -> list[str]:
        """Stopwords fuera y plural recortado: el prefijo FTS5 solo crece, así
        que "tokens"* no alcanza "token" y "enlaces"* no alcanza "enlace".
        Una versión (0.2.1) se indexa como tokens adyacentes; como prefijos
        sueltos "0"* "2"* "1"* alcanzan cualquier versión, va como frase."""
        stems = []
        seen = set()
        for run in _VERSION_RUN.findall(query):
            phrase = " ".join(run.split("."))
            if phrase not in seen:
                seen.add(phrase)
                stems.append(phrase)
        for term in re.findall(r"\w+", _VERSION_RUN.sub(" ", query), re.UNICODE):
            if term.lower() in STOPWORDS:
                continue
            stem = _singular(term)
            if stem.lower() not in seen:
                seen.add(stem.lower())
                stems.append(stem)
        return stems

    def _search(
        self,
        match: str,
        limit: int | None,
        kind: str | None = None,
        topic: str | None = None,
        stale: bool = False,
    ) -> list[dict]:
        where = ["mem_fts MATCH ?", "m.status = 'active'"]
        params: list = [match]
        if kind:
            where.append("m.kind = ?")
            params.append(kind)
        if topic:
            where.append("m.topic_key = ?")
            params.append(topic)
        if stale:
            where.append("m.anchor_path IS NOT NULL AND m.anchor_hash IS NOT NULL")
        sql = (
            "SELECT m.id, m.kind, m.topic_key, m.title, m.source, m.anchor_path, m.anchor_hash, "
            "snippet(mem_fts, 1, '', '', '…', 12) AS snippet "
            "FROM mem_fts JOIN mem m ON m.rowid = mem_fts.rowid "
            f"WHERE {' AND '.join(where)} "
            f"ORDER BY {BM25_EXPR}, m.rowid"
        )
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)
        rows = self._conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def _fingerprint(self) -> tuple[str, str]:
        return fingerprint(self.events)

    def _stored_fingerprint(self) -> tuple[str, str]:
        values = dict(self._conn.execute("SELECT key, value FROM meta").fetchall())
        return (values.get("jsonl_size", ""), values.get("jsonl_mtime_ns", ""))

    def _progress(self) -> tuple[int | None, str | None]:
        values = dict(self._conn.execute("SELECT key, value FROM meta").fetchall())
        offset = values.get("jsonl_offset")
        return (int(offset) if offset is not None else None, values.get("jsonl_hash"))

    def _prefix_matches(self, offset: int, digest: str | None) -> bool:
        """El prefijo aplicado debe ser byte a byte el mismo: un checkout de otra
        rama que además creció no puede colarse como si fuera un append."""
        if digest is None:
            return False
        return self._prefix_hash(offset) == digest

    def _prefix_hash(self, offset: int) -> str:
        hasher = hashlib.sha1()
        if offset:
            with self.events.open("rb") as f:
                remaining = offset
                while remaining:
                    chunk = f.read(min(1 << 20, remaining))
                    if not chunk:
                        break
                    hasher.update(chunk)
                    remaining -= len(chunk)
        return hasher.hexdigest()

    def _remember_fingerprint(self, fingerprint=None, offset=None, digest=None) -> bool:
        """Guarda la huella y el prefijo aplicado. `rebuild` pasa el sha1 de los
        bytes que ya leyó; el resto lo recalcula del fichero y devuelve `False`
        si el fichero cambió mientras lo hacía (el prefijo ya no es el aplicado)."""
        size, mtime = fingerprint or self._fingerprint()
        offset = int(size) if offset is None else offset
        if digest is None:
            digest = (
                self._prefix_hash(offset)
                if self.events.exists()
                else hashlib.sha1().hexdigest()
            )
            # Re-stat tras el sha1: un replace ajeno que crezca o cambie de
            # tamaño en esa ventana certificaría bytes que nunca se aplicaron.
            if self._fingerprint() != (str(size), str(mtime)):
                return False
        with self._conn:
            self._conn.executemany(
                "INSERT INTO meta (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (
                    ("jsonl_size", size),
                    ("jsonl_mtime_ns", mtime),
                    ("jsonl_offset", str(offset)),
                    ("jsonl_hash", digest),
                ),
            )
        return True


def search_scopes(
    project,
    personal,
    query: str,
    limit: int = 5,
    kind: str | None = None,
    topic: str | None = None,
    stale: bool = False,
) -> list[dict]:
    """Busca en proyecto y scope personal. Un BM25 de otra base no es comparable:
    se entrelazan por posición de ranking, empezando por el proyecto."""
    groups = []
    for scope, store in (("project", project), ("personal", personal)):
        if store is None:
            continue
        rows = store.search(query, limit=limit, kind=kind, topic=topic, stale=stale)
        groups.append([{**row, "scope": scope} for row in rows])
    merged = [row for group in zip_longest(*groups) for row in group if row]
    return merged[: max(0, limit)]
