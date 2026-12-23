"""변환 기록과 검수 내용의 저장. 글 하나당 폴더 하나(output/_work/<글 식별자>/)에 review.json과 사진을 둔다."""

import json
import os
import shutil
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from tools.article import Block
from tools.images import FigureFile
from tools.links import PostRef
from tools.review import Evidence, Item, Performance, Strategy

VERSION = 1


class StoreError(Exception):
    """저장된 검수 내용을 읽거나 쓰지 못했다. 메시지는 사장에게 그대로 보여 줄 수 있다."""


@dataclass
class Record:
    key: str
    kind: str
    slug: str
    source_url: str
    title: str
    converted_at: str
    model: str
    author: str | None = None
    published: str | None = None
    truncated: bool = False
    stage: str = "reviewing"  # "reviewing"(검수 중) | "done"(완성)
    completed_at: str | None = None
    doc_folder: str | None = None
    blocks: list[Block] = field(default_factory=list)
    figures: list[FigureFile] = field(default_factory=list)
    strategies: list[Strategy] = field(default_factory=list)


def format_when(iso: str) -> str:
    """'2026-12-22 오후 2:15' 모양으로. 읽을 수 없는 값은 그대로 돌려준다."""
    try:
        moment = datetime.fromisoformat(iso)
    except ValueError:
        return iso
    half = "오전" if moment.hour < 12 else "오후"
    return f"{moment:%Y-%m-%d} {half} {moment.hour % 12 or 12}:{moment:%M}"


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _record_from_dict(data: dict) -> Record:
    strategies = [
        Strategy(
            name=s["name"],
            params=[_item(i) for i in s["params"]],
            performances=[
                Performance(p["label"], p["period"], p["source"], [_item(i) for i in p["items"]])
                for p in s["performances"]
            ],
        )
        for s in data["strategies"]
    ]
    rest = {k: v for k, v in data.items() if k not in ("version", "blocks", "figures", "strategies")}
    return Record(
        **rest,
        blocks=[Block(**b) for b in data["blocks"]],
        figures=[FigureFile(**f) for f in data["figures"]],
        strategies=strategies,
    )


def _item(data: dict) -> Item:
    return Item(**{**data, "evidence": [Evidence(**e) for e in data["evidence"]]})


class Store:
    """output/ 아래에 글마다 폴더를 둔다. 폴더를 통째로 바꿀 때는 옛 폴더를 먼저 치워 두었다가 새 폴더가 자리 잡은 뒤 지운다."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def work_dir(self, slug: str) -> Path:
        return self.root / "_work" / slug

    def image_dir(self, slug: str) -> Path:
        return self.work_dir(slug) / "images"

    def _sibling(self, slug: str, suffix: str) -> Path:
        work = self.work_dir(slug)
        return work.with_name(work.name + suffix)

    def find(self, ref: PostRef) -> Record | None:
        work, old = self.work_dir(ref.slug), self._sibling(ref.slug, ".old")
        if not work.exists() and old.exists():  # 폴더를 바꾸는 도중 꺼진 흔적. 옛 내용을 되살린다.
            old.rename(work)
        path = work / "review.json"
        if not path.is_file():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise StoreError(f"저장된 검수 내용을 읽을 수 없습니다. 파일이 손상됐습니다: {path}") from None
        if not isinstance(data, dict) or data.get("version") != VERSION:
            raise StoreError(f"저장된 검수 내용의 버전을 알 수 없어 읽지 않았습니다: {path}")
        try:
            return _record_from_dict(data)
        except (KeyError, TypeError):
            raise StoreError(f"저장된 검수 내용을 읽을 수 없습니다. 형식이 맞지 않습니다: {path}") from None

    def save(self, record: Record) -> None:
        """누를 때마다 부른다. 임시 파일에 쓴 뒤 바꿔치기해서, 저장 도중 꺼져도 이전 내용이 남는다."""
        path = self.work_dir(record.slug) / "review.json"
        temp = path.with_name("review.json.tmp")
        try:
            temp.write_text(
                json.dumps({"version": VERSION, **asdict(record)}, ensure_ascii=False, indent=1), encoding="utf-8"
            )
            os.replace(temp, path)
        except OSError as error:
            raise StoreError(f"검수 내용을 저장하지 못했습니다: {path} ({type(error).__name__})") from None

    def new_workspace(self, slug: str) -> Path:
        """다시 변환하는 동안 새 내용을 둘 폴더. 옛 내용은 건드리지 않는다."""
        new = self._sibling(slug, ".new")
        if new.exists():
            shutil.rmtree(new)
        new.mkdir(parents=True)
        return new

    def adopt_workspace(self, record: Record) -> None:
        """새 폴더에 기록을 쓰고 옛 폴더와 바꾼다."""
        slug = record.slug
        work, new, old = self.work_dir(slug), self._sibling(slug, ".new"), self._sibling(slug, ".old")
        (new / "review.json").write_text(
            json.dumps({"version": VERSION, **asdict(record)}, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        if old.exists():
            shutil.rmtree(old)
        if work.exists():
            work.rename(old)
        try:
            new.rename(work)
        except OSError:
            if old.exists():
                old.rename(work)
            raise
        shutil.rmtree(old, ignore_errors=True)  # 새 내용은 이미 자리 잡았다. 못 지우면 다음에 지운다.

    def discard_workspace(self, slug: str) -> None:
        new = self._sibling(slug, ".new")
        if new.exists():
            shutil.rmtree(new)
