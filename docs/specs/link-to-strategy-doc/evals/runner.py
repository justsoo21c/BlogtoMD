"""평가 실행기. 앱이 쓰는 그 경로(Pipeline.convert -> LazyGemini -> GeminiExtractor)를 그대로 부른다.

    PYTHONUTF8=1 PYTHONPATH=. uv run python docs/specs/link-to-strategy-doc/evals/runner.py <변형 이름> \
        [--cases id,id] [--split tune|graded] [--reps 2] [--workers 3]

- 결과는 <평가 폴더>/<변형>/results.jsonl 한 줄씩, 전체 교환은 traces/<id>_rep<k>.json, API 오류는 errors.jsonl.
- 이미 점수가 있는 (변형, 글, 반복)은 다시 돌리지 않는다. errors.jsonl에만 있는 시도는 다시 돈다.
- 글은 .tmp/eval_cache의 인터넷 캐시로 읽는다(같은 입력, 사이트에 반복 접속 안 함). 변환 결과는 임시 폴더에만 쓴다.
- 변형 폴더에는 블로그 글 내용이 들어가므로 올리지 않는다(같은 폴더의 .gitignore).
"""

import argparse
import json
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVAL_DIR = HERE / "link-to-strategy-doc"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(EVAL_DIR))

import grader
from fetch_cache import caching_client

from tools.gemini import AIError
from tools.links import parse_link
from tools.pipeline import ConvertFailure, LazyGemini, Pipeline
from tools.records import Store
from tools.settings import load_settings

_write_lock = threading.Lock()


class Capturing:
    """진짜 추출기를 감싸 AI의 날것 응답·사용량·오류를 기록한다. 동작은 바꾸지 않는다."""

    def __init__(self, inner) -> None:
        self._inner = inner
        self.result = None
        self.error: AIError | None = None

    def extract(self, article, figures, image_dir):
        try:
            self.result = self._inner.extract(article, figures, image_dir)
        except AIError as error:
            self.error = error
            raise
        return self.result


def load_cases() -> list[dict]:
    return [
        json.loads(line) for line in (EVAL_DIR / "cases.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def append(path: Path, row: dict) -> None:
    with _write_lock, path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def done_keys(path: Path) -> set[tuple[str, int]]:
    if not path.is_file():
        return set()
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {(r["prompt_id"], r["rep"]) for r in rows}


def run_one(case: dict, rep: int, variant_dir: Path, settings) -> None:
    started = time.time()
    with tempfile.TemporaryDirectory(prefix="blogtomd_eval_") as tmp:
        client = caching_client(settings.page_timeout_seconds)
        extractor = Capturing(LazyGemini(settings))
        pipeline = Pipeline(Store(Path(tmp) / "output"), settings, extractor, client=client)
        try:
            record = pipeline.convert(parse_link(case["url"]))
        except ConvertFailure as failure:
            reason = extractor.error.reason if extractor.error else None
            usage = extractor.result.usage if extractor.result else {}
            if (
                failure.kind == "no_strategy"
            ):  # 앱이 "전략 없음"이라고 답한 것은 정당한 결과다. 글에 전략이 있으니 누락으로 채점된다.
                outcome = grader.grade(case, type("R", (), {"strategies": []})())
                row = _row(case, rep, outcome, settings.model, usage, started, "no_strategy")
                append(variant_dir / "results.jsonl", row)
                _trace(
                    variant_dir, case, rep, {"failure": failure.kind, "title": failure.title, "raw": _raw(extractor)}
                )
                return
            append(
                variant_dir / "errors.jsonl",
                {
                    "prompt_id": case["id"],
                    "rep": rep,
                    "class": reason or failure.kind,
                    "title": failure.title,
                    "detail": (failure.detail or "")[:300],
                    "seconds": round(time.time() - started, 1),
                },
            )
            return
        finally:
            client.close()
        outcome = grader.grade(case, record)
        usage = extractor.result.usage if extractor.result else {}
        append(variant_dir / "results.jsonl", _row(case, rep, outcome, settings.model, usage, started, "ok"))
        _trace(
            variant_dir,
            case,
            rep,
            {"outcome": outcome, "raw": _raw(extractor), "record": asdict(record), "figures_kept": len(record.figures)},
        )


def _raw(extractor: Capturing) -> str | None:
    return getattr(extractor.result, "raw_text", None) or getattr(extractor.result, "text", None)


def _row(case, rep, outcome, model, usage, started, status) -> dict:
    return {
        "prompt_id": case["id"],
        "rep": rep,
        "tags": case["tags"] + [case["split"]],
        "grade": {k: outcome[k] for k in ("pass", "omission", "fabricated", "mixing")},
        "findings": outcome["findings"],
        "status": status,
        "model": model,
        "usage": usage,
        "seconds": round(time.time() - started, 1),
    }


def _trace(variant_dir: Path, case: dict, rep: int, body: dict) -> None:
    folder = variant_dir / "traces"
    folder.mkdir(exist_ok=True)
    (folder / f"{case['id']}_rep{rep}.json").write_text(
        json.dumps({"case": case["id"], "rep": rep, **body}, ensure_ascii=False, default=str, indent=1),
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("variant")
    parser.add_argument("--cases", default="")
    parser.add_argument("--split", choices=["tune", "graded"])
    parser.add_argument("--reps", type=int, default=1)
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()

    settings = load_settings()
    cases = load_cases()
    if args.cases:
        wanted = args.cases.split(",")
        cases = [c for c in cases if c["id"] in wanted]
    if args.split:
        cases = [c for c in cases if c["split"] == args.split]
    variant_dir = EVAL_DIR / args.variant
    variant_dir.mkdir(exist_ok=True)
    existing = done_keys(variant_dir / "results.jsonl")
    todo = [(c, rep) for c in cases for rep in range(1, args.reps + 1) if (c["id"], rep) not in existing]
    print(f"{args.variant}: {len(todo)}건 실행 (이미 점수 있음 {len(existing)}건), 모델 {settings.model}")
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(lambda job: run_one(job[0], job[1], variant_dir, settings), todo))
    rows = (
        [json.loads(line) for line in (variant_dir / "results.jsonl").read_text(encoding="utf-8").splitlines()]
        if (variant_dir / "results.jsonl").is_file()
        else []
    )
    errors = (
        (variant_dir / "errors.jsonl").read_text(encoding="utf-8").count("\n")
        if (variant_dir / "errors.jsonl").is_file()
        else 0
    )
    print(f"점수 {len(rows)}건, 통과 {sum(r['grade']['pass'] for r in rows)}건, 오류 기록 {errors}건")


if __name__ == "__main__":
    main()
