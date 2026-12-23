"""검수를 마친 글을 전략 문서(MD)와 사진 폴더로 저장한다.

문서는 검수를 완성할 때만 만든다. 같은 글의 문서는 하나만 둔다(다시 완성하면 같은 문서를 바꾼다).
"""

import re
import shutil
from datetime import datetime
from pathlib import Path

from tools.article import TEXT_KINDS
from tools.records import Record, Store, StoreError
from tools.review import STATUS_LABEL, Evidence, Item, Strategy, remaining

DOC_NAME = "전략문서.md"
PICTURE_DIR = "사진"
BLOG_KIND = {"naver": "네이버 블로그", "tistory": "티스토리", "other": "그 밖의 블로그"}
_ABSENT = "글에 없음"
_TRUNCATED = "본문이 잘렸을 수 있음"
_PREVIOUS_MAX = 120


class DocumentError(Exception):
    """사장에게 그대로 보여 줄 수 있는 메시지를 담는다."""


def _date(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).date().isoformat()
    except ValueError:
        return iso[:10]


def folder_name(record: Record) -> str:
    return f"{_date(record.converted_at)}_{record.kind}_{record.slug}"


def _cell(text: str) -> str:
    """마크다운 표 칸에 넣을 수 있게 세로선과 줄바꿈을 바꾼다."""
    return text.replace("|", "\\|").replace("\r\n", "\n").replace("\n", "<br>")


def _status(item: Item) -> str:
    label = STATUS_LABEL[item.status]
    if item.status == "confirmed":
        return f"{label} (AI 직후: {STATUS_LABEL[item.ai_status]})"
    if item.status == "edited":
        return f"{label} (AI 직후: {STATUS_LABEL[item.ai_status]}, AI 처음 값: {item.ai_value})"
    return label


def _evidence_one(evidence: Evidence) -> str:
    if evidence.kind == "figure":
        return f"그림 {evidence.figure_no}"
    quote = f'"{evidence.quote}"'
    return quote if evidence.found else f"{quote} (원문에서 찾지 못함)"


def _evidence(item: Item) -> str:
    if item.status == "filled":
        return "사장이 채움"
    return " / ".join(_evidence_one(e) for e in item.evidence) or "—"


def _row(item: Item) -> str:
    value = item.value or f"({_ABSENT})"
    return f"| {_cell(item.name)} | {_cell(value)} | {_cell(_status(item))} | {_cell(_evidence(item))} |"


def _table(items: list[Item], first: str) -> list[str]:
    return [f"| {first} | 값 | 상태 | 근거 |", "| --- | --- | --- | --- |", *[_row(item) for item in items]]


def _strategy_lines(number: int, strategy: Strategy) -> list[str]:
    lines = [f"## 전략 {number}. {strategy.name}", "", "### 백테스트 인자", "", *_table(strategy.params, "인자"), ""]
    for performance in strategy.performances:
        details = ", ".join(
            part
            for part in (
                f"기간: {performance.period}" if performance.period else "",
                f"출처: {performance.source}" if performance.source else "",
            )
            if part
        )
        title = f"### 블로그 주장 성과 · {performance.label}" + (f" ({details})" if details else "")
        lines += [title, "", *_table(performance.items, "지표"), ""]
    return lines


def _before_figure(record: Record, figure_no: int) -> str:
    previous = ""
    for block in record.blocks:
        if block.kind == "figure" and block.figure_no == figure_no:
            break
        if block.kind in TEXT_KINDS:
            previous = block.text
    if not previous:
        return "글 맨 앞"
    flat = " ".join(previous.split())
    return flat if len(flat) <= _PREVIOUS_MAX else flat[:_PREVIOUS_MAX].rstrip() + "…"


def _figure_lines(record: Record) -> list[str]:
    if not record.figures:
        return []
    lines = ["## 그림", ""]
    for figure in record.figures:
        lines += [f"### 그림 {figure.figure_no}", ""]
        if figure.file_name:
            lines.append(f"![그림 {figure.figure_no}]({PICTURE_DIR}/{figure.file_name})")
        else:
            lines.append(figure.error or "사진을 받지 못했습니다")
        lines += ["", f"글 속 위치: {_before_figure(record, figure.figure_no)}", ""]
    return lines


_YAML_RISKY = re.compile(r"^[\s\-?:,\[\]{}#&*!|>'\"%@`]|: | #|:$|\s$")


def _scalar(value: str) -> str:
    """머리말 값. 콜론·# 같은 글자가 있어 YAML이 깨질 수 있으면 따옴표로 감싼다."""
    if not _YAML_RISKY.search(value):
        return value
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def render_document(record: Record) -> str:
    title = record.title.replace("\\", "\\\\").replace('"', '\\"')
    head = [
        "---",
        f'title: "{title}"',
        f"source_url: {_scalar(record.source_url)}",
        f"author: {_scalar(record.author or _ABSENT)}",
        f"published: {record.published or _ABSENT}",
        f"retrieved: {_date(record.converted_at)}",
        "type: 블로그 전략 글",
        f"blog_kind: {BLOG_KIND.get(record.kind, record.kind)}",
        f"converted_at: {record.converted_at}",
        f"completed_at: {record.completed_at or ''}",
        f"ai_model: {_scalar(record.model)}",
        "reviewed: 사장 검수함",
    ]
    if record.truncated:
        head.append(f"truncated: {_TRUNCATED}")
    body = ["---", "", f"# {record.title}", ""]
    if record.truncated:
        body += [f"> 경고: {_TRUNCATED}. 빠진 인자가 있을 수 있으니 원래 글을 확인하세요.", ""]
    for number, strategy in enumerate(record.strategies, start=1):
        body += _strategy_lines(number, strategy)
    body += _figure_lines(record)
    return "\n".join(head + body).rstrip() + "\n"


def write_document(store: Store, record: Record, completed_at: str) -> Path:
    """문서와 사진을 저장하고 기록을 '완성'으로 바꾼다. 실패하면 기존 문서와 기록은 그대로 둔다."""
    left = remaining(record.strategies)
    if left:
        raise DocumentError(f"확인할 인자가 {left}개 남아 있어 문서를 만들 수 없습니다.")
    name = folder_name(record)
    final, temp, backup = store.root / name, store.root / f"{name}.tmp", store.root / f"{name}.old"
    previous = record.doc_folder
    completed = (record.stage, record.completed_at, record.doc_folder)
    record.stage, record.completed_at, record.doc_folder = "done", completed_at, name
    swapped = False
    try:
        if temp.exists():
            shutil.rmtree(temp)
        (temp / PICTURE_DIR).mkdir(parents=True)
        for figure in record.figures:
            if figure.file_name:
                shutil.copy2(store.image_dir(record.slug) / figure.file_name, temp / PICTURE_DIR / figure.file_name)
        (temp / DOC_NAME).write_text(render_document(record), encoding="utf-8")
        if backup.exists():
            shutil.rmtree(backup)
        if final.exists():
            final.rename(backup)
        try:
            temp.rename(final)
        except OSError:
            if backup.exists():
                backup.rename(final)
            raise
        swapped = True
        store.save(record)
    except (OSError, shutil.Error, StoreError) as error:
        record.stage, record.completed_at, record.doc_folder = completed
        if temp.exists():
            shutil.rmtree(temp, ignore_errors=True)
        if swapped:  # 새 문서가 자리 잡은 뒤 기록 저장이 실패했다. 옛 문서를 되살리고 새 문서는 치운다.
            shutil.rmtree(final, ignore_errors=True)
            if backup.exists():
                backup.rename(final)
        raise DocumentError(f"문서를 저장하지 못했습니다 ({type(error).__name__}). 기존 문서는 그대로입니다.") from None
    if backup.exists():
        shutil.rmtree(backup, ignore_errors=True)
    if (
        previous
        and previous != name
        and previous != "_work"
        and Path(previous).name == previous
        and (store.root / previous).is_dir()
    ):
        shutil.rmtree(
            store.root / previous, ignore_errors=True
        )  # 변환일이 바뀌어 폴더 이름이 달라졌다. 옛 문서는 지운다.
    return final / DOC_NAME
