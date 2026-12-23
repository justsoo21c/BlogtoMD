"""글 속 사진을 내려받아 저장한다. 작은 그림(아이콘 등)은 사진으로 세지 않는다.

받지 못한 사진은 글에서 빼지 않고 번호를 유지한 채 이유를 남긴다. 그래야 사진 속 값이 있었는데 못 읽은 일을
사장이 검수 화면에서 알아볼 수 있다.
"""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

import httpx

from tools.article import Article, renumber_figures
from tools.fetch import HEADERS
from tools.imaging import mime_and_extension, probe
from tools.settings import Settings

_WORKERS = 6


class TooManyImages(Exception):
    def __init__(self, count: int, limit: int) -> None:
        super().__init__(f"사진이 {count}장이라 한 번에 읽을 수 있는 {limit}장을 넘습니다")
        self.count = count
        self.limit = limit


@dataclass(frozen=True)
class FigureFile:
    figure_no: int
    file_name: str | None  # 받지 못했으면 None
    mime: str
    width: int
    height: int
    error: str | None = None


def _download(client: httpx.Client, url: str, timeout: int) -> tuple[bytes | None, str | None]:
    try:
        response = client.get(url, headers=HEADERS, timeout=timeout)
    except httpx.InvalidURL:
        return None, "사진을 받지 못했습니다 (사진 주소 형식이 올바르지 않습니다)"
    except httpx.HTTPError:
        return None, "사진을 받지 못했습니다 (연결 오류)"
    if response.status_code != 200:
        return None, f"사진을 받지 못했습니다 (오류 {response.status_code})"
    if probe(response.content) is None:
        return None, "사진을 받지 못했습니다 (받은 파일이 그림이 아닙니다)"
    return response.content, None


def download_images(
    article: Article,
    dest_dir: Path,
    client: httpx.Client,
    settings: Settings,
    progress: Callable[[int, int], None] | None = None,
) -> list[FigureFile]:
    """사진을 받아 dest_dir에 번호순으로 저장하고, 글(article)의 사진 번호를 작은 그림을 뺀 번호로 고친다."""
    figures = [block for block in article.blocks if block.kind == "figure"]
    if len(figures) > settings.max_images:
        raise TooManyImages(len(figures), settings.max_images)

    results: dict[int, tuple[bytes | None, str | None]] = {}
    with ThreadPoolExecutor(max_workers=_WORKERS) as pool:
        futures = {
            pool.submit(_download, client, block.image_url, settings.image_timeout_seconds): block.figure_no
            for block in figures
        }
        for done, future in enumerate(as_completed(futures), start=1):
            results[futures[future]] = future.result()
            if progress:
                progress(done, len(figures))

    tiny = {
        number
        for number, (data, _) in results.items()
        if data is not None and min(probe(data)) < settings.min_side_pixels
    }
    mapping = renumber_figures(article, drop=tiny)

    dest_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for old_number in sorted(mapping):
        number = mapping[old_number]
        data, error = results[old_number]
        if data is None:
            files.append(FigureFile(number, None, "", 0, 0, error))
            continue
        mime, extension = mime_and_extension(data)
        name = f"{number:03d}.{extension}"
        (dest_dir / name).write_bytes(data)
        width, height = probe(data)
        files.append(FigureFile(number, name, mime, width, height))
    return files
