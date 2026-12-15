"""PostToolUse 훅: 코드·테스트 파일이 바뀌면 전체 테스트를 돌린다.

종료 코드 2면 stderr가 Claude에게 돌아간다. 검사를 못 돌린 경우도 2다(통과가 아니다).
프로젝트 가상환경 밖에서 실행되므로 표준 라이브러리만 쓴다.
"""

import json
import os
import re
import shutil
import signal
import subprocess
import sys
from pathlib import Path

# 코드, 파이썬 설정, 그리고 tests/ 아래의 모든 파일(시험용 CSV·엑셀 등)이 바뀌면 테스트를 돌린다.
CODE_FILE = re.compile(r"\.py$|(^|/)(pyproject\.toml|uv\.lock|config\.ini|pytest\.ini|\.python-version)$|^tests/")
SKIPPED = re.compile(r"^(\.venv|\.tmp|\.agents|\.claude(?!/hooks/))/")
# settings.json의 훅 timeout(120초)보다 짧아야 결과를 보고할 수 있다. 인자(초)는 테스트용이다.
TIMEOUT_S = float(sys.argv[1]) if len(sys.argv) > 1 else 100.0
OUTPUT_TAIL = 4000
TEST_COMMAND = ["run", "pytest", "-q"]


def fail(message: str) -> None:
    sys.stderr.write(f"{message}\n")
    sys.exit(2)


def same_path(a: Path, b: Path) -> bool:
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def find_checkout(file: Path) -> Path | None:
    """파일이 속한 git 작업 폴더(원본 또는 워크트리)를 찾는다."""
    for folder in file.parents:
        if (folder / ".git").exists():
            return folder
    return None


def git_store(checkout: Path) -> Path:
    """원본과 그 워크트리가 함께 쓰는 git 저장 폴더. 이름이 같은 다른 프로젝트와 구별하는 기준이다.

    워크트리의 gitdir에는 공용 저장 폴더를 가리키는 commondir 파일이 있다.
    서브모듈처럼 commondir이 없으면 gitdir 자체가 따로 쓰는 저장 폴더다.
    """
    dot_git = checkout / ".git"
    if dot_git.is_dir():
        return Path(os.path.realpath(dot_git))
    match = re.search(r"^gitdir:\s*(.+?)\s*$", dot_git.read_text(encoding="utf-8"), re.MULTILINE)
    if not match:
        fail(f"테스트 훅이 {dot_git} 을 읽지 못했습니다.")
    gitdir = checkout / match.group(1)
    commondir = gitdir / "commondir"
    if commondir.is_file():
        return Path(os.path.realpath(gitdir / commondir.read_text(encoding="utf-8").strip()))
    return Path(os.path.realpath(gitdir))


def environment_for(checkout: Path, store: Path) -> Path:
    """가상환경 위치. OneDrive 잠김을 피해 사용자 폴더에 두고, 워크트리는 따로 쓴다.

    원본은 ~/.venvs/<원본 폴더>, 워크트리는 ~/.venvs/<원본 폴더>__<워크트리 폴더>.
    워크트리 이름만 쓰면 이 PC의 다른 프로젝트 가상환경과 겹칠 수 있다.
    """
    main = store.parent if store.name == ".git" else checkout
    name = main.name if same_path(main, checkout) else f"{main.name}__{checkout.name}"
    return Path.home() / ".venvs" / name


def kill_tree(child: subprocess.Popen) -> None:
    """uv가 pytest를 하위 프로세스로 띄우므로, 멈출 때는 하위 프로세스까지 함께 끝낸다."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(child.pid)], check=False, capture_output=True)
    else:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def run_tests(uv: str, checkout: Path, venv: Path) -> tuple[int, str]:
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    # 밖에서 정해 둔 값이 있어도 덮어쓴다. 그대로 두면 워크트리가 원본의 가상환경을 바꿔 버린다.
    env["UV_PROJECT_ENVIRONMENT"] = str(venv)
    try:
        child = subprocess.Popen(
            [uv, *TEST_COMMAND],
            cwd=checkout,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=sys.platform != "win32",
        )
    except OSError as error:
        fail(f"테스트를 못 돌렸습니다: {error}")
    try:
        raw, _ = child.communicate(timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        kill_tree(child)
        try:
            raw, _ = child.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            raw = b""  # 살아남은 하위 프로세스가 출력을 붙잡고 있어도 기다리지 않는다
        output = raw.decode("utf-8", errors="replace")[-OUTPUT_TAIL:]
        fail(f"테스트를 못 돌렸습니다: {TIMEOUT_S:g}초를 넘겨 중단했습니다.\n{output}")
    return child.returncode, raw.decode("utf-8", errors="replace")[-OUTPUT_TAIL:]


def main() -> None:
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        file = json.loads(sys.stdin.buffer.read().decode("utf-8"))["tool_input"].get("file_path")
    except Exception as error:  # noqa: BLE001 - 어떤 입력 오류든 통과로 치지 않는다
        fail(f"테스트 훅이 입력을 읽지 못했습니다: {error}")
    if not file:
        sys.exit(0)

    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
    if not (root / ".git").exists():
        fail(f"테스트를 못 돌렸습니다. {root} 가 git 저장소가 아닙니다. git init부터 하세요.")
    target = Path(os.path.abspath(root / file))
    checkout = find_checkout(target)
    if checkout is None:
        sys.exit(0)
    store = git_store(checkout)
    if not same_path(store, git_store(root)):
        sys.exit(0)

    relative = target.relative_to(checkout).as_posix()
    if SKIPPED.search(relative) or not CODE_FILE.search(relative):
        sys.exit(0)

    uv = shutil.which("uv")
    if uv is None:
        fail("테스트를 못 돌렸습니다. uv를 찾지 못했습니다. uv를 설치한 뒤 다시 시도하세요.")

    status, output = run_tests(uv, checkout, environment_for(checkout, store))
    if status != 0:
        fail(f"테스트 실패 ({relative} 수정 후)\n{output}")


if __name__ == "__main__":
    main()
