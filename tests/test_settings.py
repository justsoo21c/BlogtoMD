"""설정 파일 검사. 사장이 바꾼 값이 범위를 벗어나면 어느 항목이 문제인지 알려 주고 멈춰야 한다."""

import re
from pathlib import Path

import pytest

from tools.settings import CONFIG_PATH, SettingsError, load_settings


def _write(tmp_path: Path, **overrides: str) -> Path:
    text = CONFIG_PATH.read_text(encoding="utf-8")
    for key, value in overrides.items():
        text, count = re.subn(rf"^{key} = .*$", f"{key} = {value}", text, flags=re.MULTILINE)
        assert count == 1, key
    path = tmp_path / "config.ini"
    path.write_text(text, encoding="utf-8")
    return path


def test_저장소의_config_ini는_범위_검사를_통과한다():
    settings = load_settings()
    assert settings.model
    assert settings.max_images >= 1
    assert settings.timeout_seconds >= 30 and settings.page_timeout_seconds >= 5


def test_모델_이름은_config_ini에서_읽는다(tmp_path):
    assert load_settings(_write(tmp_path, model="gemini-test-model")).model == "gemini-test-model"


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("timeout_seconds", "5"),
        ("page_timeout_seconds", "500"),
        ("retry_count", "9"),
        ("retry_wait_seconds", "-1"),
        ("image_timeout_seconds", "0"),
        ("max_images", "0"),
        ("min_side_pixels", "9999"),
        ("send_max_side", "100"),
        ("jpeg_quality", "101"),
        ("jpeg_quality", "abc"),
        ("retry_count", "1.5"),
        ("max_output_tokens", "100"),
    ],
)
def test_범위를_벗어난_값은_항목_이름과_함께_거부한다(tmp_path, key, value):
    with pytest.raises(SettingsError, match=key):
        load_settings(_write(tmp_path, **{key: value}))


def test_생각_수준은_정해진_값만_받는다(tmp_path):
    assert load_settings(_write(tmp_path, thinking_level="high")).thinking_level == "high"
    with pytest.raises(SettingsError, match="thinking_level"):
        load_settings(_write(tmp_path, thinking_level="아주깊게"))


def test_모델_이름이_비어_있으면_거부한다(tmp_path):
    with pytest.raises(SettingsError, match="model"):
        load_settings(_write(tmp_path, model=""))


def test_모델_이름에_설명을_붙이면_거부한다(tmp_path):
    with pytest.raises(SettingsError, match="model"):
        load_settings(_write(tmp_path, model="gemini-x  # 빠름"))


def test_모르는_항목은_오타일_수_있으니_거부한다(tmp_path):
    path = _write(tmp_path)
    path.write_text(path.read_text(encoding="utf-8") + "\nmax_imagse = 3\n", encoding="utf-8")
    with pytest.raises(SettingsError, match="max_imagse"):
        load_settings(path)


def test_파일이_없으면_이유를_알린다(tmp_path):
    with pytest.raises(SettingsError, match="설정 파일"):
        load_settings(tmp_path / "없음.ini")
