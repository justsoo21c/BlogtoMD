"""평가용 인터넷 캐시. 같은 주소는 처음 한 번만 실제로 받고 이후는 .tmp/eval_cache에서 읽는다.

블로그에 반복 접속하지 않고(접속 막힘 방지), 같은 글로 여러 번 재야 하는 평가의 입력을 고정하려는 것이다.
저장소에는 올리지 않는다(.tmp는 gitignore). 캐시를 지우면 다시 실제 사이트에서 받는다.
"""

import hashlib
import json
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[4]
CACHE_DIR = ROOT / ".tmp" / "eval_cache"


class CachingTransport(httpx.BaseTransport):
    def __init__(self, inner: httpx.BaseTransport | None = None) -> None:
        self._inner = inner or httpx.HTTPTransport()
        CACHE_DIR.mkdir(parents=True, exist_ok=True)

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        key = hashlib.sha1(str(request.url).encode()).hexdigest()
        meta, body = CACHE_DIR / f"{key}.json", CACHE_DIR / f"{key}.bin"
        if meta.is_file() and body.is_file():
            info = json.loads(meta.read_text(encoding="utf-8"))
            return httpx.Response(info["status"], headers=info["headers"], content=body.read_bytes(), request=request)
        response = self._inner.handle_request(request)
        content = response.read()
        if response.status_code == 200:
            keep = {k: v for k, v in response.headers.items() if k.lower() in ("content-type",)}
            body.write_bytes(content)
            meta.write_text(json.dumps({"status": 200, "headers": keep, "url": str(request.url)}), encoding="utf-8")
        plain = {k: v for k, v in response.headers.items() if k.lower() not in ("content-encoding", "content-length")}
        return httpx.Response(response.status_code, headers=plain, content=content, request=request)


def caching_client(timeout: float = 30) -> httpx.Client:
    return httpx.Client(transport=CachingTransport(), timeout=timeout, follow_redirects=True)
