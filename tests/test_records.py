"""저장소 테스트(완성 기준 11, 20, 21): 저장·불러오기, 손상 감지, 다시 변환 때 기존 내용 보존, 시각 표시."""

import json

import pytest

from tools.article import Block
from tools.images import FigureFile
from tools.links import parse_link
from tools.records import Record, Store, StoreError, format_when
from tools.review import Evidence, Item, Performance, Strategy

REF = parse_link("https://m.blog.naver.com/kimwh253967/222990512771")


def _record(**overrides) -> Record:
    item = Item(
        "투자 대상",
        "SPY",
        "picture",
        "SPY",
        "picture",
        [Evidence("figure", "", 2, True), Evidence("text", "SPY, QQQ", None, False)],
    )
    base = dict(  # noqa: C408 (이름 붙인 인자가 읽기 쉽다)
        key=REF.key,
        kind="naver",
        slug=REF.slug,
        source_url=REF.source_url,
        title="퀀트투자, VAA 중도형 전략",
        converted_at="2026-12-22T14:15:00+09:00",
        model="gemini-test",
        author="감부",
        published="2023-01-21",
        blocks=[Block("text", "본문"), Block("figure", figure_no=1, image_url="https://x/a.png")],
        figures=[FigureFile(1, "001.png", "image/png", 800, 600)],
        strategies=[Strategy("VAA", [item], [Performance("본문", "20년", "블로그 본문", [item])])],
    )
    return Record(**(base | overrides))


def _store_with(tmp_path, record: Record, image: bytes = b"img") -> Store:
    store = Store(tmp_path)
    workspace = store.new_workspace(record.slug)
    (workspace / "images").mkdir()
    (workspace / "images" / "001.png").write_bytes(image)
    store.adopt_workspace(record)
    return store


def test_저장한_검수_내용을_그대로_다시_읽는다(tmp_path):
    record = _record()
    store = _store_with(tmp_path, record)
    assert store.find(REF) == record


def test_기록이_없는_글은_None이다(tmp_path):
    assert Store(tmp_path).find(REF) is None


def test_검수하며_고친_내용은_저장하면_다음에_그대로_나온다(tmp_path):
    record = _record()
    store = _store_with(tmp_path, record)
    record.strategies[0].params[0].value = "고친 값"
    record.strategies[0].params[0].status = "edited"
    store.save(record)
    loaded = Store(tmp_path).find(REF)
    assert (loaded.strategies[0].params[0].value, loaded.strategies[0].params[0].status) == ("고친 값", "edited")
    assert loaded.strategies[0].params[0].ai_value == "SPY"


def test_저장_도중_임시_파일이_남지_않는다(tmp_path):
    record = _record()
    store = _store_with(tmp_path, record)
    store.save(record)
    assert sorted(p.name for p in store.work_dir(record.slug).iterdir()) == ["images", "review.json"]


def test_사진은_글_폴더_안의_images에_있다(tmp_path):
    record = _record()
    store = _store_with(tmp_path, record, image=b"PNGDATA")
    assert (store.image_dir(record.slug) / "001.png").read_bytes() == b"PNGDATA"


def test_저장_파일이_깨져_있으면_덮어쓰지_않고_알린다(tmp_path):
    record = _record()
    store = _store_with(tmp_path, record)
    path = store.work_dir(record.slug) / "review.json"
    path.write_text("{깨진 내용", encoding="utf-8")
    with pytest.raises(StoreError, match="review.json"):
        store.find(REF)
    assert path.read_text(encoding="utf-8") == "{깨진 내용"


def test_모르는_버전의_저장_파일은_읽지_않고_알린다(tmp_path):
    record = _record()
    store = _store_with(tmp_path, record)
    path = store.work_dir(record.slug) / "review.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["version"] = 99
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(StoreError, match="버전"):
        store.find(REF)


def test_다시_변환한_내용은_옛_사진과_검수_내용을_모두_바꾼다(tmp_path):
    store = _store_with(tmp_path, _record(title="옛 글"), image=b"old")
    workspace = store.new_workspace(REF.slug)
    (workspace / "images").mkdir()
    (workspace / "images" / "007.png").write_bytes(b"new")
    store.adopt_workspace(_record(title="새 글"))
    assert store.find(REF).title == "새 글"
    assert sorted(p.name for p in store.image_dir(REF.slug).iterdir()) == ["007.png"]
    assert [p.name for p in (tmp_path / "_work").iterdir()] == [REF.slug]


def test_다시_변환을_버리면_옛_검수_내용이_그대로_남는다(tmp_path):
    store = _store_with(tmp_path, _record(title="옛 글"), image=b"old")
    workspace = store.new_workspace(REF.slug)
    (workspace / "images").mkdir()
    (workspace / "images" / "007.png").write_bytes(b"new")
    store.discard_workspace(REF.slug)
    assert store.find(REF).title == "옛 글"
    assert (store.image_dir(REF.slug) / "001.png").read_bytes() == b"old"
    assert [p.name for p in (tmp_path / "_work").iterdir()] == [REF.slug]


def test_새_작업_폴더를_다시_만들면_이전_실패의_찌꺼기가_없다(tmp_path):
    store = Store(tmp_path)
    first = store.new_workspace(REF.slug)
    (first / "stale.txt").write_text("x", encoding="utf-8")
    assert list(store.new_workspace(REF.slug).iterdir()) == []


def test_바꾸는_도중_꺼져_옛_폴더만_남았으면_되살린다(tmp_path):
    record = _record(title="옛 글")
    store = _store_with(tmp_path, record)
    work = store.work_dir(REF.slug)
    work.rename(work.with_name(work.name + ".old"))
    assert store.find(REF).title == "옛 글"
    assert work.is_dir()


def test_시각은_연월일_오전_오후_시각으로_보여_준다():
    assert format_when("2026-12-22T14:15:00+09:00") == "2026-12-22 오후 2:15"
    assert format_when("2026-12-20T00:05:00+09:00") == "2026-12-20 오전 12:05"
    assert format_when("2026-12-20T12:00:00+09:00") == "2026-12-20 오후 12:00"
    assert format_when("2026-12-20T09:07:00+09:00") == "2026-12-20 오전 9:07"


def test_읽을_수_없는_시각은_그대로_보여_준다():
    assert format_when("어제") == "어제"


def test_다시_변환한_뒤_옛_폴더를_지우다_막혀도_새_내용은_살아_있고_오류가_나지_않는다(tmp_path, monkeypatch):
    import shutil

    store = _store_with(tmp_path, _record(title="옛 글"))
    real = shutil.rmtree

    def locked(path, *args, **kwargs):
        if str(path).endswith(".old") and not kwargs.get("ignore_errors"):
            raise PermissionError("OneDrive가 잠갔습니다")
        return real(path, *args, **kwargs)

    monkeypatch.setattr("tools.records.shutil.rmtree", locked)
    store.new_workspace(REF.slug)
    store.adopt_workspace(_record(title="새 글"))
    assert store.find(REF).title == "새 글"
