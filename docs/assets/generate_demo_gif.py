"""Genera docs/assets/cairn-quickstart.gif a partir de la salida real del CLI.

Uso:
    python docs/assets/generate_demo_gif.py

Requiere el CLI `cairn` en PATH y Pillow (`pip install pillow`). El script crea un
proyecto temporal, ejecuta init/save/search/render, dibuja los fotogramas con esa
salida y escribe el GIF junto a este fichero.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    sys.exit("Pillow no está instalado: pip install pillow")

ANSI = re.compile(r"\x1b\[[0-9;]*m")
OUT = Path(__file__).resolve().parent / "cairn-quickstart.gif"

W, H = 880, 585
PAD = 28
LINE = 27
TITLE_H = 40
BAR = (22, 27, 34)
BG = (13, 17, 23)
TITLE = (139, 148, 158)
PROMPT = (126, 231, 135)
CMD = (230, 237, 243)
OUT_TEXT = (157, 167, 179)
ID = (88, 166, 255)
DOTS = ((255, 95, 86), (255, 189, 46), (39, 201, 63))

# (regular, bold) por plataforma; si no hay ninguno, se usa el fallback de Pillow.
FONT_CANDIDATES = (
    (r"C:\Windows\Fonts\consola.ttf", r"C:\Windows\Fonts\consolab.ttf"),
    ("/System/Library/Fonts/Menlo.ttc", "/System/Library/Fonts/Menlo.ttc"),
    (
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    ),
    (
        "/usr/share/fonts/TTF/DejaVuSansMono.ttf",
        "/usr/share/fonts/TTF/DejaVuSansMono-Bold.ttf",
    ),
)


def load_fonts() -> tuple[ImageFont.FreeTypeFont, ImageFont.FreeTypeFont, ImageFont.FreeTypeFont]:
    for regular, bold in FONT_CANDIDATES:
        if Path(regular).exists():
            bold_path = bold if Path(bold).exists() else regular
            return (
                ImageFont.truetype(regular, 21),
                ImageFont.truetype(bold_path, 21),
                ImageFont.truetype(regular, 15),
            )
    print("No hay fuente monoespaciada conocida; se usa la de Pillow.", file=sys.stderr)
    font = ImageFont.load_default()
    return font, font, font


def run(cairn: str, directory: Path, *args: str) -> list[str]:
    proc = subprocess.run(
        [cairn, *args],
        cwd=directory,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if proc.returncode != 0:
        sys.exit(f"{args} falló ({proc.returncode}):\n{proc.stdout}\n{proc.stderr}")
    text = ANSI.sub("", (proc.stdout + proc.stderr).rstrip("\n"))
    # La ruta del temporal no aporta nada en el README.
    return [
        line.replace(str(directory / ".cairn"), ".cairn") for line in text.splitlines()
    ]


def wrap(text: str, font, width: int) -> list[str]:
    if font.getlength(text) <= width:
        return [text]
    parts: list[str] = []
    while font.getlength(text) > width:
        cut = len(text)
        while cut > 1 and font.getlength(text[:cut]) > width:
            cut -= 1
        space = text.rfind(" ", 0, cut)
        cut = space if space > 0 else cut
        parts.append(text[:cut])
        text = text[cut:].lstrip()
    parts.append(text)
    return parts


def main() -> None:
    cairn = shutil.which("cairn")
    if cairn is None:
        sys.exit("No encuentro el CLI `cairn` en PATH.")

    font, font_bold, font_title = load_fonts()
    text_width = W - 2 * PAD

    directory = Path(tempfile.mkdtemp(prefix="cairn-gif-"))
    try:
        segments = [
            (["cairn init"], ("init",)),
            (
                [
                    "cairn save --kind decision --topic storage/fts5 \\",
                    '    --title "Use FTS5, not embeddings" \\',
                    '    --body "BM25 over SQLite is enough for 10k memories" \\',
                    '    --why "The internal query stays under 6 ms"',
                ],
                (
                    "save",
                    "--kind",
                    "decision",
                    "--topic",
                    "storage/fts5",
                    "--title",
                    "Use FTS5, not embeddings",
                    "--body",
                    "BM25 over SQLite is enough for 10k memories",
                    "--why",
                    "The internal query stays under 6 ms",
                ),
            ),
            (['cairn search "fts5"'], ("search", "fts5")),
            (["cairn render"], ("render",)),
        ]

        rows: list[tuple[str, str]] = []
        frames: list[Image.Image] = []

        def frame(typed: str | None = None) -> None:
            img = Image.new("RGB", (W, H), BG)
            draw = ImageDraw.Draw(img)
            draw.rectangle([0, 0, W, TITLE_H], fill=BAR)
            for n, color in enumerate(DOTS):
                x = 18 + n * 22
                y = 16
                r = 6
                draw.ellipse([x - r, y - r, x + r, y + r], fill=color)
            draw.text(
                (110, 11),
                "cairn  \u2014  init / save / search / render",
                font=font_title,
                fill=TITLE,
            )
            y = TITLE_H + 16
            for text, kind in rows + ([(typed, "cmd")] if typed is not None else []):
                draw.text(
                    (PAD, y),
                    text,
                    font=font_bold if kind == "cmd" else font,
                    fill={"cmd": CMD, "out": OUT_TEXT, "id": ID}[kind],
                )
                y += LINE
            frames.append(img)

        frame()
        for display, args in segments:
            for number, command in enumerate(display):
                prefix = "$ " if number == 0 else "  "
                for start in range(0, len(command), 3):
                    frame(prefix + command[: start + 3])
                rows.append((prefix + command, "cmd"))
                frame()
            for item in run(cairn, directory, *args):
                for part in wrap(item, font, text_width):
                    kind = "id" if re.fullmatch(r"[0-9a-f]{12}", part) else "out"
                    rows.append((part, kind))
                    frame()
            for _ in range(2):
                frame()

        for _ in range(8):
            frame()

        duration = max(20, round(10000 / len(frames) / 10) * 10)
        quantized = [
            image.quantize(
                colors=32, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE
            )
            for image in frames
        ]
        quantized[0].save(
            OUT,
            save_all=True,
            append_images=quantized[1:],
            duration=duration,
            loop=0,
            optimize=True,
            disposal=2,
        )
        print(
            f"{OUT} frames={len(frames)} duration={duration}ms "
            f"total={len(frames) * duration / 1000:.1f}s bytes={OUT.stat().st_size}"
        )
    finally:
        shutil.rmtree(directory, ignore_errors=True)


if __name__ == "__main__":
    main()
