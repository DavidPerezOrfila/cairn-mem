"""Anclas de fichero: hash estable entre SO y stale calculado al leer."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

MAX_HASH_BYTES = 2 * 1024 * 1024
HASH_WORKERS = 8


def resolve_anchor(path: str, project_root) -> tuple[str, str]:
    """Devuelve (ruta POSIX relativa, hash) o falla si el ancla no es válida."""
    root = Path(project_root)
    file = Path(path)
    if not file.is_absolute():
        file = root / file
    if not file.is_file():
        raise FileNotFoundError(f"anchor not found: {path}")
    if file.stat().st_size > MAX_HASH_BYTES:
        raise ValueError(f"anchor too large (max {MAX_HASH_BYTES} bytes): {path}")
    try:
        relative = file.resolve().relative_to(root.resolve()).as_posix()
    except ValueError as error:
        raise ValueError(f"the anchor must be inside the project: {path}") from error
    return relative, file_hash(file)


def file_hash(path) -> str:
    digest = hashlib.sha1()
    carry = b""
    with Path(path).open("rb") as handle:
        while chunk := handle.read(64 * 1024):
            data = carry + chunk
            carry = b"\r" if data.endswith(b"\r") else b""
            if carry:
                data = data[:-1]
            digest.update(data.replace(b"\r\n", b"\n"))
    if carry:
        digest.update(carry)
    return digest.hexdigest()


def _cached_hash(path: Path, stat, cache) -> str:
    """`cache` dura lo que un render: dos memorias ancladas al mismo fichero no lo
    leen dos veces. No se reutiliza entre comandos: en NTFS la mtime se actualiza
    tarde y un fichero reescrito con el mismo tamaño parecería sin cambios."""
    key = str(path)
    if cache is not None:
        entry = cache.get(key)
        if entry and entry[0] == stat.st_size and entry[1] == stat.st_mtime_ns:
            return entry[2]
    digest = file_hash(path)
    if cache is not None:
        cache[key] = (stat.st_size, stat.st_mtime_ns, digest)
    return digest


def prewarm(rows: list[dict], project_root) -> dict:
    """Hashea en paralelo los anclas de las filas, una vez por fichero.

    Un render con decenas de anclas grandes dominaba el coste de `save`; en
    `search --stale` el barrido del ranking sin LIMIT repite el mismo coste. No
    se guarda entre comandos: el hash solo vale para esta operación (ver
    `_cached_hash`).
    """
    root = Path(project_root)
    paths = sorted(
        {str(root / row["anchor_path"]) for row in rows if row["anchor_path"]}
    )
    if len(paths) < 2:
        return {}

    def load(key: str):
        try:
            stat = Path(key).stat()
            if stat.st_size > MAX_HASH_BYTES:
                return None
            return key, (stat.st_size, stat.st_mtime_ns, file_hash(key))
        except OSError:
            return None

    with ThreadPoolExecutor(max_workers=min(HASH_WORKERS, len(paths))) as pool:
        return dict(entry for entry in pool.map(load, paths) if entry)


def is_stale(
    anchor_path, anchor_hash, project_root, *, max_bytes=None, cache=None
) -> bool:
    if not anchor_path or not anchor_hash:
        return False
    path = Path(project_root) / anchor_path
    limit = MAX_HASH_BYTES if max_bytes is None else max_bytes
    try:
        # shortcut: en search, anchors > 2 MB se marcan stale sin hashear.
        stat = path.stat()
        if limit is not None and stat.st_size > limit:
            return True
        return _cached_hash(path, stat, cache) != anchor_hash
    except OSError:
        # No se pudo leer (falta, es carpeta o está bloqueado): no se puede
        # confirmar el hash, así que se avisa. Nunca se oculta la memoria.
        return True
