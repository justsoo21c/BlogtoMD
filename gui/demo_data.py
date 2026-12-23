"""화면 사진(tools.snapshot)과 테스트가 쓰는 가짜 글. 실제 블로그 글이 아니라 이 프로그램용으로 새로 쓴 문장이다.

화면은 진짜 저장소(Store)와 진짜 Pipeline 위에 이 기록을 올려 띄운다. 그래서 누르는 동작도 실제와 같다.
"""

import shutil
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter

from tools.article import Block
from tools.extraction import CORE_PARAMS
from tools.images import FigureFile
from tools.records import Record, Store
from tools.review import Evidence, Item, Performance, Strategy

ROOT = Path(__file__).resolve().parents[1]
DEMO_ROOT = ROOT / ".tmp" / "demo"
NOW = "2026-12-22T14:15:00+09:00"
VAA_URL = "https://m.blog.naver.com/kimwh253967/222990512771"
GTAA_URL = "https://m.blog.naver.com/kimwh253967/222967473090"


def _text(quote: str, found: bool = True) -> Evidence:
    return Evidence("text", quote, None, found)


def _fig(number: int) -> Evidence:
    return Evidence("figure", "", number, True)


def _item(name: str, value: str, status: str, *evidence: Evidence) -> Item:
    return Item(name, value, status, value, status, list(evidence))


def _core(strategy_items: dict[str, Item]) -> list[Item]:
    """기본 인자 목록의 모든 행을 순서대로 채운다. 안 준 행은 '글에 없음'이다."""
    return [strategy_items.get(key) or _item(name, "", "absent") for key, name in CORE_PARAMS]


VAA_ASSETS = "주식 SPY, QQQ, IWM, VGK, EWJ, EEM / 리츠 VNQ / 금 GLD / 원자재 DBC / 채권 HYG, LQD, TLT 의 공격형 12개와, 안전자산 LQD, IEF, SHY 3개에 투자합니다."
VAA_BLOCKS = [
    Block(
        "text",
        "오늘은 미국 시장에서 쓸 수 있는 'VAA 중도형' 전략을 소개합니다. 시장 분위기가 조금이라도 나빠지면 곧바로 피하는 방식이라 안정성이 높습니다.",
    ),
    Block("heading", "모멘텀 점수"),
    Block("figure", figure_no=1, image_url="https://x/1"),
    Block(
        "text",
        "최근 1개월 수익률에 가장 큰 가중치를 주고 12개월 수익률에 가장 작은 가중치를 주므로, 최근 흐름에 민감한 전략입니다.",
    ),
    Block("heading", "투자 대상 ETF"),
    Block("text", VAA_ASSETS),
    Block("heading", "매수 전략 1. 안전자산 비중"),
    Block("figure", figure_no=2, image_url="https://x/2"),
    Block(
        "text",
        "하락 추세인 ETF가 많을수록 투자 환경이 어렵다는 뜻이며, 4개만 넘어도 자산 전체를 안전자산에 넣어야 합니다.",
    ),
    Block("heading", "매수 전략 2·3"),
    Block("text", "안전자산 비중만큼은 안전자산 ETF 중 모멘텀 점수가 가장 높은 1개를 삽니다."),
    Block("text", "나머지 금액은 공격형 ETF 중 모멘텀 점수가 가장 높은 5개 ETF에 똑같이 나눠 삽니다."),
    Block("heading", "리밸런싱"),
    Block("text", "리밸런싱은 월 1회를 원칙으로 합니다."),
    Block("heading", "최대 하락폭(MDD)"),
    Block("figure", figure_no=3, image_url="https://x/3"),
    Block("text", "가장 크게 떨어진 시기는 2004~2005년으로 -10.2%였습니다."),
    Block("heading", "기대 수익률"),
    Block("text", "기대 수익률 역시 최근 20년간의 데이터입니다."),
    Block("text", "CAGR 12.9% · 수익 난 달 73.4% · MDD -10.2%"),
    Block("text", "다른 전략과의 비교표에서 VAA 중도형의 샤프지수는 1.07입니다."),
    Block("text", "S&P 500 추종 ETF와 비교하면 수익은 높고 낙폭은 훨씬 작았습니다."),
]
VAA_FIGURES = {
    1: "그림 1 · 모멘텀 점수 공식 슬라이드",
    2: "그림 2 · 하락 추세 ETF 수에 따른 안전자산 비중 표",
    3: "그림 3 · 낙폭 그래프 (출처 표시: AllocateSmartly.com)",
}


def vaa_record() -> Record:
    params = _core(
        {
            "target": _item(
                "투자 대상",
                "공격형 12개: SPY, QQQ, IWM, VGK, EWJ, EEM, VNQ, GLD, DBC, HYG, LQD, TLT / 안전 3개: LQD, IEF, SHY",
                "sure",
                _text(VAA_ASSETS),
            ),
            "signal": _item(
                "신호·점수 공식", "모멘텀 점수 = 1개월 수익률×12 + 3개월×4 + 6개월×2 + 12개월×1", "picture", _fig(1)
            ),
            "weights": _item(
                "매수·매도·비중 규칙",
                "하락 ETF 0개 0%, 1개 25%, 2개 50%, 3개 75%, 4개 이상 100%",
                "ambiguous",
                _fig(2),
                _text("4개만 넘어도 자산 전체를 안전자산에 넣어야 합니다."),
            ),
            "rebalance_period": _item("리밸런싱 주기", "월 1회", "sure", _text("리밸런싱은 월 1회를 원칙으로 합니다.")),
            "period": _item(
                "백테스트 기간",
                "최근 20년 (정확한 날짜 없음)",
                "ambiguous",
                _text("기대 수익률 역시 최근 20년간의 데이터입니다."),
                _fig(3),
            ),
            "data_source": _item("데이터 출처", "AllocateSmartly.com (그래프 출처 표시)", "picture", _fig(3)),
            "benchmark": _item("비교 기준(벤치마크)", "S&P 500 추종 ETF", "sure", _text("S&P 500 추종 ETF와 비교하면")),
        }
    )
    performance = Performance(
        "블로그 본문", "최근 20년", "블로그 본문",
        [
            _item("연평균 수익률", "12.9%", "sure", _text("CAGR 12.9%")),
            _item("최대 낙폭", "-10.2% (2004~2005년)", "sure", _text("2004~2005년으로 -10.2%였습니다.")),
            _item("수익 난 달 비율", "73.4%", "sure", _text("수익 난 달 73.4%")),
            _item("샤프 지수", "1.07", "check", _text("샤프 지수 : 1.07", found=False)),
        ],
    )  # fmt: skip
    return _record(
        "kimwh253967_222990512771",
        VAA_URL,
        "퀀트투자, VAA 중도형 전략 : 안정적인 투자를 원한다면? (+시트 공유)",
        VAA_BLOCKS,
        VAA_FIGURES,
        [Strategy("VAA 중도형", params, [performance])],
    )


GTAA_BLOCKS = [
    Block("heading", "전략 1. GTAA 5"),
    Block("text", "다섯 개 ETF에 자산을 20%씩 나눠 담습니다."),
    Block("text", "각 ETF 가격이 10개월 이동평균보다 높으면 그 ETF를 갖고, 아니면 그 몫은 현금으로 둡니다."),
    Block("text", "리밸런싱은 연 1회입니다."),
    Block("figure", figure_no=1, image_url="https://x/1"),
    Block("text", "연평균 9.6%, 금융 위기에도 -11.4%만 떨어졌습니다."),
    Block("heading", "전략 2. GTAA 3 공격형"),
    Block("figure", figure_no=2, image_url="https://x/2"),
    Block("text", "리밸런싱은 월 1회입니다."),
    Block("text", "CAGR 13.4%, MDD -20.8%를 기록했습니다."),
]
GTAA_FIGURES = {1: "그림 1 · GTAA 5 대상 ETF 목록 슬라이드", 2: "그림 2 · GTAA 3 공격형 후보 ETF와 선택 규칙 슬라이드"}


def gtaa_record() -> Record:
    first = _core(
        {
            "target": _item("투자 대상", "SPY, EFA, IEF, DBC, VNQ", "picture", _fig(1)),
            "weights": _item(
                "매수·매도·비중 규칙", "5개에 20%씩", "sure", _text("다섯 개 ETF에 자산을 20%씩 나눠 담습니다.")
            ),
            "signal": _item(
                "신호·점수 공식",
                "가격 > 10개월 이동평균이면 보유, 아니면 현금",
                "sure",
                _text("10개월 이동평균보다 높으면 그 ETF를 갖고"),
            ),
            "rebalance_period": _item("리밸런싱 주기", "연 1회", "sure", _text("리밸런싱은 연 1회입니다.")),
        }
    )
    second = _core(
        {
            "target": _item("투자 대상", "후보 ETF 13개 (그림 2의 목록)", "picture", _fig(2)),
            "weights": _item(
                "매수·매도·비중 규칙",
                "최근 수익률 상위 3개, 각각 이동평균 위일 때만 보유",
                "ambiguous",
                _fig(2),
                _text("리밸런싱은 월 1회입니다."),
            ),
            "rebalance_period": _item("리밸런싱 주기", "월 1회", "sure", _text("리밸런싱은 월 1회입니다.")),
        }
    )
    perf1 = Performance(
        "블로그 본문",
        "50년",
        "블로그 본문",
        [
            _item("연평균 수익률", "9.6%", "sure", _text("연평균 9.6%")),
            _item("최대 낙폭", "-11.4%", "sure", _text("-11.4%만 떨어졌습니다.")),
        ],
    )
    perf2 = Performance(
        "블로그 본문",
        "50년",
        "블로그 본문",
        [
            _item("연평균 수익률", "13.4%", "sure", _text("CAGR 13.4%")),
            _item("최대 낙폭", "-20.8%", "sure", _text("MDD -20.8%")),
        ],
    )
    return _record(
        "kimwh253967_222967473090", GTAA_URL, "동적 자산 배분 전략(퀀트). GTAA 5, GTAA 3 소개 및 운용방법 (+시트 공유 예정)",
        GTAA_BLOCKS, GTAA_FIGURES, [Strategy("GTAA 5", first, [perf1]), Strategy("GTAA 3 공격형", second, [perf2])],
    )  # fmt: skip


def _record(
    slug: str, url: str, title: str, blocks: list[Block], figure_labels: dict[int, str], strategies: list[Strategy]
) -> Record:
    figures = [FigureFile(n, f"{n:03d}.png", "image/png", 640, 280) for n in figure_labels]
    return Record(
        key=f"naver:{slug.replace('_', '/')}", kind="naver", slug=slug, source_url=url, title=title, converted_at=NOW,
        model="gemini-3.5-flash-lite", author="감부", published="2023-01-21", blocks=blocks, figures=figures, strategies=strategies,
    )  # fmt: skip


def draw_figure(path: Path, label: str) -> None:
    """그림 자리를 채울 가짜 사진."""
    image = QImage(640, 280, QImage.Format.Format_RGB32)
    image.fill(QColor("#eef2f6"))
    painter = QPainter(image)
    painter.setPen(QColor("#555555"))
    font = QFont("Malgun Gothic")
    font.setPixelSize(20)
    painter.setFont(font)
    painter.drawText(image.rect(), Qt.AlignmentFlag.AlignCenter, label)
    painter.end()
    image.save(str(path))


def install(store: Store, record: Record, figure_labels: dict[int, str]) -> None:
    """기록과 사진을 저장소에 둔다(변환이 끝난 직후와 같은 상태)."""
    workspace = store.new_workspace(record.slug)
    (workspace / "images").mkdir()
    for number, label in figure_labels.items():
        draw_figure(workspace / "images" / f"{number:03d}.png", label)
    store.adopt_workspace(record)


def fresh_store(name: str) -> Store:
    root = DEMO_ROOT / name
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    return Store(root)
