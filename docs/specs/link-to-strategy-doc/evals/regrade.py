"""채점기를 고친 뒤, 이미 받은 AI 결과(traces)를 다시 채점한다. AI를 부르지 않는다.

PYTHONUTF8=1 PYTHONPATH=. uv run python docs/specs/link-to-strategy-doc/evals/regrade.py <변형 이름>
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVAL_DIR = HERE / "link-to-strategy-doc"
sys.path.insert(0, str(EVAL_DIR))

import grader

from tools.records import _record_from_dict


def main(variant: str) -> None:
    folder = EVAL_DIR / variant
    cases = {c["id"]: c for c in map(json.loads, (EVAL_DIR / "cases.jsonl").read_text(encoding="utf-8").splitlines())}
    rows = [json.loads(line) for line in (folder / "results.jsonl").read_text(encoding="utf-8").splitlines()]
    for row in rows:
        trace = json.loads((folder / "traces" / f"{row['prompt_id']}_rep{row['rep']}.json").read_text(encoding="utf-8"))
        if "record" in trace:
            outcome = grader.grade(cases[row["prompt_id"]], _record_from_dict(trace["record"]))
        else:  # 앱이 '전략 없음'이라고 답한 시도
            outcome = grader.grade(cases[row["prompt_id"]], type("R", (), {"strategies": []})())
        row["grade"] = {k: outcome[k] for k in ("pass", "omission", "fabricated", "mixing")}
        row["findings"] = outcome["findings"]
    (folder / "results.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8"
    )
    print(f"{len(rows)}건 다시 채점, 통과 {sum(r['grade']['pass'] for r in rows)}건")


if __name__ == "__main__":
    main(sys.argv[1])
