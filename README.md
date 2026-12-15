# Claude Code Playbook Template (Python 명령창판)

내 PC에서 실행하는 Python 명령창 프로그램을 Claude Code와 함께 만드는 템플릿입니다. 웹 앱이나 인터넷 배포는 하지 않습니다. 회사 보안에 막힐 수 있어서이며, 자세한 이유는 [docs/decisions/python-cli-runtime.md](docs/decisions/python-cli-runtime.md)에 있습니다.

## 기술 스택

Python 3.12 · uv · pytest · ruff

## 시작하기

[uv](https://docs.astral.sh/uv/)가 설치되어 있어야 합니다. 가상환경은 OneDrive 파일 잠김을 피해 프로젝트 밖(`~/.venvs/<폴더 이름>`)에 둡니다. 워크트리는 `~/.venvs/<원본 폴더 이름>__<워크트리 폴더 이름>`을 따로 씁니다.

```powershell
$env:UV_PROJECT_ENVIRONMENT = "$HOME\.venvs\<폴더 이름>"
$env:PYTHONUTF8 = "1"
uv sync
uv run pytest
```

## 명령

| 명령어 | 설명 |
| --- | --- |
| `uv sync` | 부품(의존성) 설치 |
| `uv run pytest` | 전체 테스트 |
| `uv run pytest tests/test_x.py` | 테스트 한 파일만 |
| `uv run ruff check` | 린트 |
| `uv run ruff format` | 서식 자동 정리 |

## 폴더

| 폴더·파일 | 내용 |
| --- | --- |
| `tools/` | 실제 일을 하는 코드 |
| `tests/` | 자동 테스트 |
| `config.ini` | 사장이 바꿀 수 있는 값 |
| `output/` | 결과 파일 (git에 올리지 않음) |
| `logs/` | 실행 기록 (git에 올리지 않음) |
| `.tmp/` | 임시 작업 공간 (git에 올리지 않음) |
| `PRODUCT.md`, `docs/specs/<slug>/spec.md` | 설계 문서 |

## 자동 안전장치

- Claude가 `.py`·`pyproject.toml`·`uv.lock`·`config.ini`를 고치면 `.claude/hooks/run_tests.py`가 전체 테스트를 돌립니다. 실패하면 Claude에게 오류가 돌아가고, 고치기 전에는 다음 작업으로 넘어가지 않습니다. 이 훅의 동작은 `tests/test_run_tests_hook.py`가 검사합니다.
- `.env`·`credentials.json`·`token.json` 읽기와 되돌릴 수 없는 git 명령은 `.claude/settings.json`에서 막습니다. push·PR·브랜치 삭제는 매번 확인을 받습니다.

## Claude Code 워크플로우

```mermaid
flowchart LR
    DP["define-product"] --> PRODUCT[/"PRODUCT.md"/]
    PRODUCT --> SI["shape-idea"]
    SI --> SPEC[/"docs/specs/&lt;slug&gt;/spec.md"/]
    SPEC --> IMP["implement"]
    IMP --> PR["pr"]
    FU[/"docs/follow-ups/*.md"/] --> RF["resolve-follow-ups"]
    RF --> PR
```

파이프라인 밖에서는 `project-knowledge`, `maintain-project-context`, `add-stack-context`, `explain-visually`, `tdd`, `llm-evals`가 각자의 조건에 따라 켜집니다. `project-knowledge`는 `GLOSSARY.md`, `docs/decisions/`, `docs/follow-ups/`에 다음 작업에서도 재사용할 지식과 후속 항목을 남깁니다. Git 작업은 `commit`, `pull`, `push`, `pr`, `merge`, `clean-branches`가 해당 요청에 맞춰 처리합니다.
