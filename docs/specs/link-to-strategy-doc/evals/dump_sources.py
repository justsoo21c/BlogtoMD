"""답안표를 만들 때 사람이 읽을 원문 덤프. 프로그램이 읽는 그대로(본문 글자 + [그림 N] 표시)를 .tmp/eval_src에 쓴다.

uv run python docs/specs/link-to-strategy-doc/evals/dump_sources.py <글 주소>...
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fetch_cache import ROOT, caching_client

from tools.fetch import fetch_page
from tools.images import download_images
from tools.links import parse_link
from tools.reader import parse_article
from tools.settings import load_settings

OUT = ROOT / ".tmp" / "eval_src"


def main(urls: list[str]) -> None:
    settings = load_settings()
    client = caching_client()
    for url in urls:
        ref = parse_link(url)
        page = fetch_page(ref.fetch_url, client)
        article = parse_article(page.html, ref, page.url)
        folder = OUT / ref.slug
        files = download_images(article, folder / "images", client, settings)
        lines = [
            f"# {article.title}",
            f"작성자={article.author} 게시일={article.published} 잘림={article.truncated}",
            "",
        ]
        for i, block in enumerate(article.blocks):
            if block.kind == "figure":
                f = next(f for f in files if f.figure_no == block.figure_no)
                lines.append(f"[그림 {block.figure_no}] {f.file_name or f.error}")
            else:
                lines.append(f"({block.kind}) {block.text}")
        (folder / "source.txt").write_text("\n".join(lines), encoding="utf-8")
        print(
            ref.slug,
            f"blocks={len(article.blocks)} figures={len(files)} chars={sum(len(b.text) for b in article.blocks)}",
        )


if __name__ == "__main__":
    main(sys.argv[1:])
