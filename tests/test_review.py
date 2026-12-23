"""검수 규칙 테스트(완성 기준 9, 10): 확인, 수정, 채움, 되돌리기, 남은 확인할 인자 수."""

import pytest

from tools.review import Item, Performance, ReviewError, Strategy, all_items, confirm, remaining, revert, save_value


def _item(status: str, value: str = "값", name: str = "인자") -> Item:
    return Item(name=name, value=value, status=status, ai_value=value, ai_status=status)


def test_확인할_인자는_그림에서_읽음_애매함_확인_필요_셋이다():
    items = [_item(s) for s in ("sure", "picture", "ambiguous", "absent", "check")]
    assert remaining([Strategy("S", params=items)]) == 3


def test_확실과_글에_없음은_남은_수에_들어가지_않는다():
    assert remaining([Strategy("S", params=[_item("sure"), _item("absent", "")])]) == 0


def test_성과와_여러_전략의_확인할_인자를_모두_센다():
    strategies = [
        Strategy("A", params=[_item("picture")], performances=[Performance("p", "20년", "본문", [_item("check")])]),
        Strategy("B", params=[_item("ambiguous")]),
    ]
    assert remaining(strategies) == 3
    assert len(all_items(strategies)) == 3


@pytest.mark.parametrize("status", ["picture", "ambiguous", "check"])
def test_맞음을_누르면_사장_확인이_되고_값은_그대로다(status):
    item = _item(status)
    confirm(item)
    assert (item.status, item.value, item.ai_status) == ("confirmed", "값", status)


@pytest.mark.parametrize("status", ["sure", "absent", "confirmed"])
def test_확인할_인자가_아니면_맞음을_누를_수_없다(status):
    with pytest.raises(ReviewError):
        confirm(_item(status))


def test_값을_고쳐_저장하면_사장_수정이_되고_AI_값은_남는다():
    item = _item("picture", "AI 값")
    assert save_value(item, "고친 값") is True
    assert (item.status, item.value, item.ai_value, item.ai_status) == ("edited", "고친 값", "AI 값", "picture")


def test_글에_없음에_값을_넣으면_사장이_채움이다():
    item = _item("absent", "")
    assert save_value(item, "월말 종가") is True
    assert (item.status, item.value) == ("filled", "월말 종가")


def test_채운_값을_지우면_다시_글에_없음이다():
    item = _item("absent", "")
    save_value(item, "월말 종가")
    assert save_value(item, "  ") is True
    assert (item.status, item.value) == ("absent", "")


def test_AI가_찾은_값은_비워서_저장할_수_없다():
    item = _item("picture", "AI 값")
    with pytest.raises(ReviewError, match="비울 수 없"):
        save_value(item, "")
    assert (item.status, item.value) == ("picture", "AI 값")


def test_값이_그대로면_아무것도_바뀌지_않는다():
    item = _item("picture", "AI 값")
    assert save_value(item, "AI 값") is False
    assert (item.status, item.value) == ("picture", "AI 값")


def test_고친_값을_AI_값과_똑같이_다시_쓰면_사장_수정이_아니다():
    item = _item("picture", "AI 값")
    save_value(item, "다른 값")
    save_value(item, "AI 값")
    assert item.status == "confirmed" and item.value == "AI 값"


def test_확실한_값을_AI_값과_똑같이_다시_쓰면_확실로_돌아온다():
    item = _item("sure", "AI 값")
    save_value(item, "다른 값")
    assert item.status == "edited"
    save_value(item, "AI 값")
    assert item.status == "sure"


def test_앞뒤_공백은_빼고_저장한다():
    item = _item("sure", "AI 값")
    save_value(item, "  고친 값 \n")
    assert item.value == "고친 값"


def test_AI_값으로_되돌리면_값과_상태가_AI가_정리한_직후로_돌아간다():
    item = _item("ambiguous", "AI 값")
    save_value(item, "고친 값")
    revert(item)
    assert (item.value, item.status) == ("AI 값", "ambiguous")
    assert remaining([Strategy("S", params=[item])]) == 1


def test_글에_없음에서_채운_뒤_되돌리면_다시_비어_있다():
    item = _item("absent", "")
    save_value(item, "x")
    revert(item)
    assert (item.value, item.status) == ("", "absent")
