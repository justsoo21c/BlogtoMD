"""Gemini 키를 .env에서 읽는다. 키 값은 어디에도 출력하지 않는다."""

import os
from pathlib import Path

from dotenv import dotenv_values

ENV_PATH = Path(__file__).resolve().parents[1] / ".env"
KEY_NAME = "GEMINI_API_KEY"


class MissingApiKey(Exception):
    pass


def load_api_key(env_path: Path = ENV_PATH) -> str:
    """.env의 값을 먼저 보고, 없으면 환경변수를 본다. 둘 다 비어 있으면 어디에 넣는지 알려 준다."""
    key = ""
    if Path(env_path).is_file():
        key = (dotenv_values(env_path).get(KEY_NAME) or "").strip()
    key = key or os.environ.get(KEY_NAME, "").strip()
    if not key:
        raise MissingApiKey(
            f"AI 키가 없습니다. 프로그램 폴더의 .env 파일에 {KEY_NAME}=키 를 넣어 주세요 "
            "(키는 Google AI Studio에서 만듭니다)."
        )
    return key
