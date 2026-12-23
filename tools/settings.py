"""config.ini를 읽고 범위를 검사한다. 사장이 바꾸는 값은 전부 그 파일에 있다."""

import configparser
import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config.ini"

# (구역, 이름, 형식, 최소, 최대)
_NUMBERS = [
    ("gemini", "timeout_seconds", int, 30, 900),
    ("gemini", "max_output_tokens", int, 1000, 65000),
    ("gemini", "retry_count", int, 0, 3),
    ("gemini", "retry_wait_seconds", int, 0, 300),
    ("fetch", "page_timeout_seconds", int, 5, 120),
    ("fetch", "image_timeout_seconds", int, 5, 120),
    ("images", "max_images", int, 1, 300),
    ("images", "min_side_pixels", int, 0, 500),
    ("images", "send_max_side", int, 512, 4096),
    ("images", "jpeg_quality", int, 50, 100),
]
_TEXTS = [("gemini", "model"), ("gemini", "thinking_level")]
THINKING_LEVELS = ("minimal", "low", "medium", "high", "xhigh")


class SettingsError(ValueError):
    pass


@dataclass(frozen=True)
class Settings:
    model: str
    thinking_level: str
    max_output_tokens: int
    timeout_seconds: int
    retry_count: int
    retry_wait_seconds: int
    page_timeout_seconds: int
    image_timeout_seconds: int
    max_images: int
    min_side_pixels: int
    send_max_side: int
    jpeg_quality: int


def load_settings(path: Path = CONFIG_PATH) -> Settings:
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, configparser.Error) as error:
        raise SettingsError(f"설정 파일을 읽지 못했습니다: {path} ({type(error).__name__})") from error

    known = {(section, key) for section, key in _TEXTS} | {(n[0], n[1]) for n in _NUMBERS}
    for section in parser.sections():
        for key in parser[section]:
            if (section, key) not in known:
                raise SettingsError(f"config.ini [{section}]에 모르는 항목이 있습니다: {key} (오타인지 확인하세요)")

    values: dict = {}
    for section, key in _TEXTS:
        text = parser.get(section, key, fallback="").strip()
        if not text:
            raise SettingsError(f"config.ini [{section}] {key}가 비어 있습니다")
        if not re.fullmatch(r"[A-Za-z0-9._/-]+", text):
            raise SettingsError(
                f"config.ini [{section}] {key}에는 이름만 적으세요. 설명은 윗줄에 씁니다 (지금: '{text}')"
            )
        values[key] = text
    if values["thinking_level"] not in THINKING_LEVELS:
        raise SettingsError(
            f"config.ini [gemini] thinking_level은 {', '.join(THINKING_LEVELS)} 중 하나여야 합니다 (지금: '{values['thinking_level']}')"
        )
    for section, key, kind, low, high in _NUMBERS:
        text = parser.get(section, key, fallback="").strip()
        try:
            number = kind(text)
        except ValueError:
            raise SettingsError(
                f"config.ini [{section}] {key}는 {low}~{high} 사이의 정수(소수점 없이)여야 합니다 (지금: '{text}')"
            ) from None
        if not low <= number <= high:
            raise SettingsError(f"config.ini [{section}] {key}는 {low}~{high} 사이여야 합니다 (지금: {text})")
        values[key] = number
    return Settings(**values)
