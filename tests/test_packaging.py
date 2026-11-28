"""La versión publicada y la del paquete no pueden divergir."""

import re
from pathlib import Path

from cairn_mem import __version__

PYPROJECT = Path(__file__).parents[1] / "pyproject.toml"


def test_version_matches_pyproject():
    text = PYPROJECT.read_text(encoding="utf-8")
    declared = re.search(r'^version = "([^"]+)"', text, re.MULTILINE).group(1)
    assert declared == __version__


WORKFLOWS = Path(__file__).parents[1] / ".github" / "workflows"
SECURITY = Path(__file__).parents[1] / "SECURITY.md"


def test_workflow_actions_are_pinned_to_commits():
    uses = [
        line.strip()
        for path in WORKFLOWS.glob("*.yml")
        for line in path.read_text(encoding="utf-8").splitlines()
        if "uses:" in line
    ]
    assert uses
    for line in uses:
        assert re.search(r"uses:\s+\S+@[0-9a-f]{40}(?:\s+#\s+\S+)?$", line), line


def test_security_documents_the_cross_process_lock():
    text = SECURITY.read_text(encoding="utf-8")
    assert "cross-process lock" in text
    assert "<file>.lock" in text
