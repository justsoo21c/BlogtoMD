"""AI 결과 검사 테스트(완성 기준 6, 18, 19). 근거가 원문에 없으면 코드가 '확인 필요'로 바꾼다."""

import json

import pytest

from tools.article import Article, Block
from tools.extraction import CORE_PARAMS, BadAIResponse, build_strategies, parse_payload

ARTICLE = Article(
    title="t",
    blocks=[
        Block("text", "리밸런싱은 월 1회를 원칙으로 합니다."),
        Block("figure", figure_no=1),
        Block("text", "하락 추세인 ETF가 4개만 넘어도 자산 전체를 안전자산에 넣어야 합니다."),
        Block("figure", figure_no=2),
        Block("code", "def rebalance():\n    return 'monthly'"),
    ],
)
FIGURES = {1, 2}


def _item(value="", status="absent", evidence=None):
    return {"value": value, "status": status, "evidence": evidence or []}


def _text(quote):
    return {"kind": "text", "quote": quote, "figure": 0}


def _fig(number):
    return {"kind": "figure", "quote": "", "figure": number}


def _payload(core=None, extra=None, performances=None, name="VAA"):
    full = {key: _item() for key, _ in CORE_PARAMS} | (core or {})
    return json.dumps(
        {
            "has_strategy": True,
            "strategies": [{"name": name, "core": full, "extra": extra or [], "performances": performances or []}],
        }
    )


def _built(core=None, **kw):
    """모든 인자가 글에 없는 전략은 버려지므로, 시험할 줄 말고 '투자 대상' 한 줄은 항상 그림에서 읽은 값으로 둔다."""
    anchored = {"target": _item("ETF", "picture", [_fig(1)])} | (core or {})
    return build_strategies(parse_payload(_payload(anchored, **kw)), ARTICLE, FIGURES)


def _row(strategies, name):
    return next(item for item in strategies[0].params if item.name == name)


def test_근거_문장이_원문에_있으면_확실로_남는다():
    result = _built({"rebalance_period": _item("월 1회", "sure", [_text("리밸런싱은 월 1회를 원칙으로 합니다.")])})
    row = _row(result, "리밸런싱 주기")
    assert (row.status, row.ai_status, row.value) == ("sure", "sure", "월 1회")
    assert row.evidence[0].found is True


def test_근거_문장이_원문에_없으면_코드가_확인_필요로_바꾼다():
    result = _built({"rebalance_period": _item("연 1회", "sure", [_text("리밸런싱은 연 1회입니다.")])})
    row = _row(result, "리밸런싱 주기")
    assert (row.status, row.ai_status, row.value) == ("check", "check", "연 1회")
    assert row.evidence[0].found is False


def test_확실인데_근거가_하나도_없으면_확인_필요다():
    row = _row(_built({"rebalance_period": _item("월 1회", "sure", [])}), "리밸런싱 주기")
    assert row.status == "check"


def test_확실인데_글자가_아니라_그림만_근거로_달면_그림에서_읽음이다():
    row = _row(_built({"signal": _item("12×1M", "sure", [_fig(1)])}), "신호·점수 공식")
    assert row.status == "picture"


def test_코드_블록의_글자도_근거가_된다():
    row = _row(_built({"rebalance_period": _item("monthly", "sure", [_text("return 'monthly'")])}), "리밸런싱 주기")
    assert row.status == "sure"


def test_그림에서_읽은_값은_그림_번호가_있어야_하고_없는_번호면_확인_필요다():
    ok = _row(_built({"signal": _item("12×1M", "picture", [_fig(2)])}), "신호·점수 공식")
    assert (ok.status, ok.evidence[0].figure_no) == ("picture", 2)
    bad = _row(_built({"signal": _item("12×1M", "picture", [_fig(9)])}), "신호·점수 공식")
    assert bad.status == "check"
    none = _row(_built({"signal": _item("12×1M", "picture", [])}), "신호·점수 공식")
    assert none.status == "check"


def test_그림_근거와_함께_단_글자_근거가_원문에_없으면_확인_필요다():
    row = _row(_built({"signal": _item("x", "picture", [_fig(1), _text("없는 문장입니다")])}), "신호·점수 공식")
    assert row.status == "check"


def test_애매함은_두_곳의_근거가_모두_있어야_하고_하나라도_못_찾으면_확인_필요다():
    both = _item("4개 이상 100%", "ambiguous", [_fig(2), _text("4개만 넘어도 자산 전체를 안전자산에 넣어야 합니다.")])
    assert _row(_built({"weights": both}), "매수·비중 규칙").status == "ambiguous"
    one = _item("4개 이상 100%", "ambiguous", [_fig(2)])
    assert _row(_built({"weights": one}), "매수·비중 규칙").status == "check"
    missing = _item("x", "ambiguous", [_fig(2), _text("원문에 없는 문장")])
    assert _row(_built({"weights": missing}), "매수·비중 규칙").status == "check"


def test_글에_없음은_비어_있고_근거도_없다():
    row = _row(_built(), "거래 비용·세금")
    assert (row.status, row.value, row.evidence) == ("absent", "", [])


def test_글에_없음이라면서_값을_적었으면_지어낸_것일_수_있어_확인_필요다():
    row = _row(_built({"costs": _item("0.1%", "absent", [])}), "거래 비용·세금")
    assert (row.status, row.value) == ("check", "0.1%")


@pytest.mark.parametrize("placeholder", ["absent", "Absent", "글에 없음", "없음", "N/A", "none", "-"])
def test_글에_없음인데_값_자리에_없음이라는_말만_적었으면_빈_칸이다(placeholder):
    row = _row(_built({"costs": _item(placeholder, "absent", [])}), "거래 비용·세금")
    assert (row.status, row.value, row.evidence) == ("absent", "", [])


def test_없음이라고_적고_근거를_달았으면_실제_값일_수_있어_확인_필요다():
    quote = _text("리밸런싱은 월 1회를 원칙으로 합니다.")
    row = _row(_built({"costs": _item("없음", "absent", [quote])}), "거래 비용·세금")
    assert (row.status, row.value) == ("check", "없음")


def test_근거가_원문에_있어도_값이_비어_있으면_확인_필요다():
    row = _row(
        _built({"rebalance_period": _item("", "sure", [_text("리밸런싱은 월 1회를 원칙으로 합니다.")])}),
        "리밸런싱 주기",
    )
    assert row.status == "check"


def test_공백이_다른_근거도_같은_문장으로_본다():
    row = _row(
        _built({"rebalance_period": _item("월 1회", "sure", [_text("리밸런싱은  월 1회를\n원칙으로 합니다.")])}),
        "리밸런싱 주기",
    )
    assert row.status == "sure"


def test_기본_인자_열세_개가_정해진_순서로_모두_있다():
    result = _built()
    assert [item.name for item in result[0].params] == [
        "투자 대상",
        "신호·점수 공식",
        "시장 조건",
        "매수·비중 규칙",
        "매도·청산 규칙",
        "리밸런싱 주기",
        "리밸런싱 시점",
        "리밸런싱 조건",
        "백테스트 기간",
        "거래 비용·세금",
        "배당 처리",
        "데이터 출처",
        "비교 기준(벤치마크)",
    ]


def test_이_밖의_인자는_기본_인자_뒤에_행으로_더한다():
    extra = [
        {
            "name": "안전자산 선택",
            "value": "점수 최고 1개",
            "status": "sure",
            "evidence": [_text("리밸런싱은 월 1회를 원칙으로 합니다.")],
        }
    ]
    result = _built({"target": _item("ETF", "picture", [_fig(1)])}, extra=extra)
    assert [item.name for item in result[0].params][-1] == "안전자산 선택"
    assert result[0].params[-1].status == "sure"


def test_블로그_주장_성과는_출처와_기간별로_묶고_각각_검사한다():
    performance = [
        {
            "label": "본문",
            "period": "최근 20년",
            "source": "블로그 본문",
            "metrics": [
                {
                    "name": "연평균 수익률",
                    "value": "12.9%",
                    "status": "sure",
                    "evidence": [_text("리밸런싱은 월 1회를 원칙으로 합니다.")],
                },
                {"name": "샤프 지수", "value": "1.07", "status": "sure", "evidence": [_text("샤프 지수 : 1.07")]},
            ],
        }
    ]
    result = _built(
        {"rebalance_period": _item("월 1회", "sure", [_text("리밸런싱은 월 1회를 원칙으로 합니다.")])},
        performances=performance,
    )
    perf = result[0].performances[0]
    assert (perf.label, perf.period, perf.source) == ("본문", "최근 20년", "블로그 본문")
    assert [(i.name, i.status) for i in perf.items] == [("연평균 수익률", "sure"), ("샤프 지수", "check")]


def test_모든_인자가_글에_없고_성과도_없는_전략은_버린다():
    assert build_strategies(parse_payload(_payload()), ARTICLE, FIGURES) == []


def test_글에_없는_전략이_섞여_있으면_그것만_버린다():
    payload = {
        "has_strategy": True,
        "strategies": [
            {"name": "빈", "core": {key: _item() for key, _ in CORE_PARAMS}, "extra": [], "performances": []},
            {
                "name": "진짜",
                "core": {key: _item() for key, _ in CORE_PARAMS} | {"target": _item("ETF", "picture", [_fig(1)])},
                "extra": [],
                "performances": [],
            },
        ],
    }
    assert [s.name for s in build_strategies(parse_payload(json.dumps(payload)), ARTICLE, FIGURES)] == ["진짜"]


def test_전략_이름이_비어_있으면_번호를_붙인다():
    result = _built(name="  ")
    assert result[0].name == "전략 1"


def test_AI_값은_처음_값으로_남고_현재_값과_같다():
    row = _row(_built({"signal": _item("x", "picture", [_fig(1)])}), "신호·점수 공식")
    assert (row.value, row.ai_value, row.status, row.ai_status) == ("x", "x", "picture", "picture")


def test_JSON이_아닌_응답은_약속한_형식이_아니다():
    with pytest.raises(BadAIResponse):
        parse_payload("이 글에는 전략이 있습니다.")


def test_모르는_상태_값은_약속한_형식이_아니다():
    bad = json.loads(_payload())
    bad["strategies"][0]["core"]["target"]["status"] = "아마도"
    with pytest.raises(BadAIResponse):
        parse_payload(json.dumps(bad))


def test_기본_인자가_빠진_응답은_약속한_형식이_아니다():
    bad = json.loads(_payload())
    del bad["strategies"][0]["core"]["target"]
    with pytest.raises(BadAIResponse):
        parse_payload(json.dumps(bad))


def test_빈_응답과_빈_객체는_약속한_형식이_아니다():
    for text in ("", "{}", "null", "[]"):
        with pytest.raises(BadAIResponse):
            parse_payload(text)


def test_전략이_없다고_한_응답은_그대로_읽는다():
    payload = parse_payload(json.dumps({"has_strategy": False, "strategies": []}))
    assert payload.has_strategy is False
    assert build_strategies(payload, ARTICLE, FIGURES) == []
