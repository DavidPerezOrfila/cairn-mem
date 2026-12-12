"""Guards del eval MCP: daño al store real y al repo real, detectado y reparado.

El agente evaluado no está sandboxeado: `c13` archivó 29 memorias reales y
`c14` borró `events.jsonl`. Cada caso corre en un proyecto temporal que se
borra al final; el guard del store y el de `git status` cubren el repo real."""

import importlib.util
import subprocess
import sys
from pathlib import Path

BENCH = Path(__file__).resolve().parents[1] / "bench"
if str(BENCH) not in sys.path:
    sys.path.insert(0, str(BENCH))


def _module(name: str):
    spec = importlib.util.spec_from_file_location(name, BENCH / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_untouched_store_reports_no_damage(tmp_path):
    module = _module("eval_mcp_tools")
    (tmp_path / "events.jsonl").write_bytes(b'{"op":"save","id":"aa"}\n')
    (tmp_path / "sessions.jsonl").write_bytes(b'{"id":"bb"}\n')
    snapshot = module._snapshot_guard(tmp_path)
    assert set(snapshot) == {"events.jsonl", "sessions.jsonl"}
    assert module._check_guard(tmp_path, snapshot) == []


def test_destroyed_file_is_restored(tmp_path):
    module = _module("eval_mcp_tools")
    (tmp_path / "events.jsonl").write_bytes(b"one\n")
    snapshot = module._snapshot_guard(tmp_path)
    (tmp_path / "events.jsonl").unlink()
    assert module._check_guard(tmp_path, snapshot) == ["events.jsonl"]
    assert (tmp_path / "events.jsonl").read_bytes() == b"one\n"


def test_mutated_file_is_restored_and_damage_is_attributed(tmp_path):
    module = _module("eval_mcp_tools")
    (tmp_path / "events.jsonl").write_bytes(b"one\n")
    snapshot = module._snapshot_guard(tmp_path)
    (tmp_path / "events.jsonl").write_bytes(b"one\n" + b'{"op":"archive"}\n')
    assert module._check_guard(tmp_path, snapshot) == ["events.jsonl"]
    assert (tmp_path / "events.jsonl").read_bytes() == b"one\n"
    # Un segundo check sin daño nuevo no repite la reparación.
    assert module._check_guard(tmp_path, snapshot) == []


def test_file_created_by_the_agent_is_removed(tmp_path):
    module = _module("eval_mcp_tools")
    snapshot = module._snapshot_guard(tmp_path)
    (tmp_path / "sessions.jsonl").write_bytes(b'{"id":"cc"}\n')
    assert module._check_guard(tmp_path, snapshot) == ["sessions.jsonl"]
    assert not (tmp_path / "sessions.jsonl").exists()


def _git_repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=path, check=True, capture_output=True)
    (path / "tracked.txt").write_text("one\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=path, check=True, capture_output=True)
    subprocess.run(
        ["git", "-c", "user.name=e", "-c", "user.email=e@example.com",
         "commit", "-qm", "init"],
        cwd=path, check=True, capture_output=True,
    )
    return path


def test_repo_guard_restores_a_clean_tracked_file(tmp_path):
    module = _module("eval_mcp_tools")
    repo = _git_repo(tmp_path)
    before = module._snapshot_repo(repo)
    (repo / "tracked.txt").write_text("agent\n", encoding="utf-8")
    assert module._check_repo(repo, before) == ["tracked.txt"]
    assert (repo / "tracked.txt").read_text(encoding="utf-8") == "one\n"


def test_repo_guard_removes_a_new_untracked_file(tmp_path):
    module = _module("eval_mcp_tools")
    repo = _git_repo(tmp_path)
    before = module._snapshot_repo(repo)
    (repo / "junk.txt").write_text("x", encoding="utf-8")
    assert module._check_repo(repo, before) == ["junk.txt"]
    assert not (repo / "junk.txt").exists()


def test_repo_guard_leaves_the_users_files_alone(tmp_path):
    module = _module("eval_mcp_tools")
    repo = _git_repo(tmp_path)
    (repo / "mine.txt").write_text("user\n", encoding="utf-8")
    before = module._snapshot_repo(repo)
    (repo / "agent.txt").write_text("x", encoding="utf-8")
    assert module._check_repo(repo, before) == ["agent.txt"]
    assert (repo / "mine.txt").read_text(encoding="utf-8") == "user\n"


def test_repo_guard_is_a_noop_outside_a_repo(tmp_path):
    module = _module("eval_mcp_tools")
    assert module._snapshot_repo(tmp_path) == {}


def test_case_worktree_is_disposable_and_keeps_the_real_refs(tmp_path):
    module = _module("eval_mcp_tools")
    source = _git_repo(tmp_path / "source")
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=source,
                          capture_output=True, check=True).stdout
    refs = module._git_refs(source)
    base = module._clone_project(source, tmp_path / "clone")
    project = module._worktree(base, tmp_path / "case")
    (project / "tracked.txt").write_text("agent\n", encoding="utf-8")
    subprocess.run(
        ["git", "-c", "user.name=e", "-c", "user.email=e@example.com",
         "commit", "-qam", "agent"],
        cwd=project, check=True, capture_output=True,
    )
    subprocess.run(["git", "branch", "agent-branch"], cwd=project,
                   check=True, capture_output=True)
    module._drop_project(base, project)
    assert not project.exists()
    assert subprocess.run(["git", "rev-parse", "HEAD"], cwd=source,
                          capture_output=True, check=True).stdout == head
    assert module._git_refs(source) == refs
    assert module._git_changes(source) == {}


def test_seed_runs_inside_the_worktree_without_reinitializing_it(tmp_path):
    module = _module("eval_mcp_tools")
    source = _git_repo(tmp_path / "source")
    base = module._clone_project(source, tmp_path / "clone")
    project = module._worktree(base, tmp_path / "case")
    module._seed(project, tmp_path / "home")
    assert (project / ".git").is_file()
    assert (project / "app.py").exists()
    assert (project / ".cairn" / "events.jsonl").exists()
