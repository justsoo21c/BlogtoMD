""".claude/hooks/run_tests.py 검사.

실제 uv 대신 가짜 uv를 PATH에 둔다. 가짜 uv는 작업 폴더의 fake.py를 실행하므로,
훅이 어느 폴더에서 테스트를 돌렸는지와 그 종료 코드를 그대로 확인할 수 있다.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1] / ".claude" / "hooks" / "run_tests.py"
SYSTEM_DIR = (
    os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
    if sys.platform == "win32"
    else "/usr/bin:/bin"
)


def git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True, capture_output=True
    )


def fill(folder: Path, exit_code: int = 0, script: str | None = None) -> Path:
    """실제 테스트 대신 종료 코드와 표시 문구만 내는 가짜 프로젝트 파일을 만든다."""
    (folder / "lib").mkdir(parents=True, exist_ok=True)
    (folder / "fake.py").write_text(
        script or f'print("FAKE-TEST-RAN"); raise SystemExit({exit_code})', encoding="utf-8"
    )
    (folder / "pyproject.toml").write_text('[project]\nname = "app"\n', encoding="utf-8")
    return folder


def make_repo(folder: Path, exit_code: int = 0, script: str | None = None) -> Path:
    folder.mkdir(parents=True)
    git(folder, "init", "-q")
    git(folder, "commit", "-q", "--allow-empty", "-m", "init")
    return fill(folder, exit_code, script)


@pytest.fixture
def fake_bin(tmp_path: Path) -> Path:
    folder = tmp_path / "bin"
    folder.mkdir()
    if sys.platform == "win32":
        (folder / "uv.cmd").write_text(f'@"{sys.executable}" fake.py %*\r\n', encoding="utf-8")
    else:
        uv = folder / "uv"
        uv.write_text(f'#!/bin/sh\nexec "{sys.executable}" fake.py "$@"\n', encoding="utf-8")
        uv.chmod(0o755)
    return folder


def run_hook(
    root: Path, payload: str, *args: str, bin_dir: Path, extra_env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    env = {key: value for key, value in os.environ.items() if key != "UV_PROJECT_ENVIRONMENT"}
    env.update(extra_env or {})
    env["CLAUDE_PROJECT_DIR"] = str(root)
    env["PATH"] = os.pathsep.join([str(bin_dir), SYSTEM_DIR])
    return subprocess.run(
        [sys.executable, str(HOOK), *args],
        check=False,
        input=payload,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=60,
    )


def edit(file: Path) -> str:
    return json.dumps({"tool_name": "Edit", "tool_input": {"file_path": str(file)}})


def test_passes_when_tests_pass(tmp_path, fake_bin):
    root = make_repo(tmp_path / "main", 0)
    assert run_hook(root, edit(root / "lib/a.py"), bin_dir=fake_bin).returncode == 0


def test_fails_with_output_when_tests_fail(tmp_path, fake_bin):
    root = make_repo(tmp_path / "main", 1)
    result = run_hook(root, edit(root / "lib/a.py"), bin_dir=fake_bin)
    assert result.returncode == 2
    assert "FAKE-TEST-RAN" in result.stderr


@pytest.mark.parametrize(
    "file", ["README.md", ".claude/skills/x/run.py", ".agents/skills/x/run.py", ".venv/x/a.py", ".tmp/a.py"]
)
def test_skips_non_code_and_excluded_folders(tmp_path, fake_bin, file):
    root = make_repo(tmp_path / "main", 1)
    assert run_hook(root, edit(root / file), bin_dir=fake_bin).returncode == 0


@pytest.mark.parametrize(
    "file",
    [
        ".claude/hooks/run_tests.py",
        "pyproject.toml",
        "uv.lock",
        "config.ini",
        "pytest.ini",
        ".python-version",
        "tests/fixtures/expected.csv",
    ],
)
def test_runs_for_hook_settings_and_test_data(tmp_path, fake_bin, file):
    root = make_repo(tmp_path / "main", 1)
    assert run_hook(root, edit(root / file), bin_dir=fake_bin).returncode == 2


@pytest.mark.parametrize("where", [".claude/worktrees/exp", "../main-exp"])
def test_worktree_runs_its_own_tests(tmp_path, fake_bin, where):
    root = make_repo(tmp_path / "main", 0)
    tree = (root / where).resolve()
    git(root, "worktree", "add", "-q", "--detach", str(tree))
    fill(tree, 1)
    assert run_hook(root, edit(tree / "lib/a.py"), bin_dir=fake_bin).returncode == 2


PRINT_ENV = 'import os; print("ENV=" + os.environ["UV_PROJECT_ENVIRONMENT"]); raise SystemExit(1)'


@pytest.mark.parametrize(
    ("where", "expected"),
    [(None, "main"), ("../main-exp", "main__main-exp"), (".claude/worktrees/dashboard", "main__dashboard")],
)
def test_environment_is_named_after_main_checkout(tmp_path, fake_bin, where, expected):
    """워크트리 이름만 쓰면 이 PC의 다른 프로젝트(예: dashboard) 가상환경과 겹친다."""
    root = make_repo(tmp_path / "main", 0)
    checkout = root
    if where:
        checkout = (root / where).resolve()
        git(root, "worktree", "add", "-q", "--detach", str(checkout))
    fill(checkout, script=PRINT_ENV)
    result = run_hook(root, edit(checkout / "lib/a.py"), bin_dir=fake_bin)
    assert f"ENV={Path.home() / '.venvs' / expected}\n" in result.stderr


def test_inherited_environment_does_not_leak_into_worktree(tmp_path, fake_bin):
    root = make_repo(tmp_path / "main", 0)
    tree = tmp_path / "main-exp"
    git(root, "worktree", "add", "-q", "--detach", str(tree))
    fill(tree, script=PRINT_ENV)
    shared = {"UV_PROJECT_ENVIRONMENT": str(tmp_path / "shared-venv")}
    result = run_hook(root, edit(tree / "lib/a.py"), bin_dir=fake_bin, extra_env=shared)
    assert f"ENV={Path.home() / '.venvs' / 'main__main-exp'}\n" in result.stderr


def test_project_without_git_is_not_a_pass(tmp_path, fake_bin):
    root = fill(tmp_path / "plain", 0)
    result = run_hook(root, edit(root / "lib/a.py"), bin_dir=fake_bin)
    assert result.returncode == 2
    assert "git" in result.stderr


def test_skips_submodule_with_its_own_store(tmp_path, fake_bin):
    root = make_repo(tmp_path / "main", 0)
    sub = fill(root / "vendor" / "lib", 1)
    (root / ".git" / "modules" / "lib").mkdir(parents=True)
    (sub / ".git").write_text("gitdir: ../../.git/modules/lib\n", encoding="utf-8")
    assert run_hook(root, edit(sub / "lib/a.py"), bin_dir=fake_bin).returncode == 0


def test_skips_other_repository_with_same_layout(tmp_path, fake_bin):
    root = make_repo(tmp_path / "main", 0)
    other = make_repo(tmp_path / "other", 1)
    assert run_hook(root, edit(other / "lib/a.py"), bin_dir=fake_bin).returncode == 0


def test_large_output_still_reports_result(tmp_path, fake_bin):
    root = make_repo(tmp_path / "main", script='import sys; sys.stdout.write("x" * 3 * 1024 * 1024)')
    assert run_hook(root, edit(root / "lib/a.py"), bin_dir=fake_bin).returncode == 0


def test_timeout_fails_and_leaves_no_process(tmp_path, fake_bin):
    script = 'import pathlib, time; time.sleep(4); pathlib.Path("late.txt").write_text("x")'
    root = make_repo(tmp_path / "main", script=script)
    result = run_hook(root, edit(root / "lib/a.py"), "2", bin_dir=fake_bin)
    assert result.returncode == 2
    time.sleep(5)
    assert not (root / "late.txt").exists()


def test_missing_uv_is_not_a_pass(tmp_path):
    root = make_repo(tmp_path / "main", 0)
    empty = tmp_path / "empty"
    empty.mkdir()
    result = run_hook(root, edit(root / "lib/a.py"), bin_dir=empty)
    assert result.returncode == 2
    assert "uv" in result.stderr


def test_unreadable_input_is_not_a_pass(tmp_path, fake_bin):
    root = make_repo(tmp_path / "main", 0)
    assert run_hook(root, "not json", bin_dir=fake_bin).returncode == 2


def test_input_without_file_path_is_skipped(tmp_path, fake_bin):
    root = make_repo(tmp_path / "main", 1)
    payload = json.dumps({"tool_name": "Edit", "tool_input": {}})
    assert run_hook(root, payload, bin_dir=fake_bin).returncode == 0
