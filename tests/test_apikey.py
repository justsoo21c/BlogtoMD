"""키 읽기 테스트. 진짜 .env는 읽지 않고 임시 파일만 쓴다."""

import pytest

from tools.apikey import MissingApiKey, load_api_key


def test_env_파일의_GEMINI_API_KEY를_읽는다(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    env = tmp_path / ".env"
    env.write_text("OTHER=1\nGEMINI_API_KEY=abc123\n", encoding="utf-8")
    assert load_api_key(env) == "abc123"


def test_따옴표와_앞뒤_공백은_뺀다(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    env = tmp_path / ".env"
    env.write_text('GEMINI_API_KEY = "abc123" \n', encoding="utf-8")
    assert load_api_key(env) == "abc123"


def test_키가_비어_있으면_어디에_넣는지_알려_준다(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    env = tmp_path / ".env"
    env.write_text("GEMINI_API_KEY=\n", encoding="utf-8")
    with pytest.raises(MissingApiKey, match=r"\.env.*GEMINI_API_KEY"):
        load_api_key(env)


def test_env_파일이_없으면_알려_준다(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(MissingApiKey, match="GEMINI_API_KEY"):
        load_api_key(tmp_path / "없음.env")


def test_환경변수에_있으면_그것도_쓴다(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "from-env")
    assert load_api_key(tmp_path / "없음.env") == "from-env"


def test_오류_메시지에_키_값이_들어가지_않는다(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    env = tmp_path / ".env"
    env.write_text("GEMINI_API_KEY=   \nSECRET=topsecret\n", encoding="utf-8")
    with pytest.raises(MissingApiKey) as caught:
        load_api_key(env)
    assert "topsecret" not in str(caught.value)
