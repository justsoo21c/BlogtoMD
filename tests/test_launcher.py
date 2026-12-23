"""실행 파일(BlogtoMD.bat) 테스트: 더블클릭 실행에 필요한 약속이 빠지지 않게 지킨다."""

from pathlib import Path

LAUNCHER = Path(__file__).resolve().parents[1] / "BlogtoMD.bat"


def _text() -> str:
    return LAUNCHER.read_bytes().decode("utf-8")


def test_실행_파일은_CRLF_줄바꿈이고_BOM이_없다():
    raw = LAUNCHER.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")  # BOM이 있으면 첫 줄이 깨져 실행되지 않는다
    assert b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"")


def test_프로젝트_밖_가상환경과_UTF8로_프로그램을_실행한다():
    text = _text()
    assert 'set "UV_PROJECT_ENVIRONMENT=%USERPROFILE%\\.venvs\\%PROJECT_NAME%"' in text
    assert 'set "PYTHONUTF8=1"' in text
    assert "uv run python -m gui" in text
    assert 'cd /d "%~dp0"' in text  # 어디서 열어도 프로젝트 폴더에서 실행한다


def test_uv가_없으면_설치_안내를_하고_멈춘다():
    text = _text()
    assert "where uv" in text and "docs.astral.sh/uv" in text


def test_README에_실행_방법이_있다():
    readme = (LAUNCHER.parent / "README.md").read_text(encoding="utf-8")
    assert "BlogtoMD.bat" in readme and ".env.example" in readme
