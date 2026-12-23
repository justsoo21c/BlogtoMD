# 언어

모든 대화는 한글로 한다. 답변, 질문, 커밋 메시지, PR 문안까지 해당된다.

경로, 명령어, 식별자, 라이브러리 이름, 로그 인용은 원문을 유지한다.

# 프로젝트 스킬 설치 방식

- `.claude/skills/<name>`과 `.agents/skills/<name>`은 symlink 없이 실제 디렉터리 복사본으로 둔다. Git for Windows는 기본 설정에서 symlink를 경로 한 줄짜리 텍스트 파일로 받아 와서 Claude Code가 스킬을 읽지 못한다.
- 새로 설치할 때는 `skills add`에 `--copy`를 붙인다. 붙이지 않으면 symlink로 설치된다. `skills-lock.json`에 `installMode: copy`가 남아 있으면 `skills update`와 `skills install`도 복사로 설치한다.
- `update-project-skills` 등 스킬 본문이 `.claude/skills/<name>`을 symlink로 가정하거나 검증하더라도 이 방식이 우선한다.

# 외부 기술 최신 문서

<!-- add-stack-context: gemini-api start -->
- **Gemini API (`google-genai`)**: Gemini를 부르는 코드를 쓰거나 고치기 전에 `gemini-api-dev` 스킬을 읽고, 공식 문서 색인(<https://aistudio.google.com/llms.txt>)에서 해당 페이지(각 페이지 주소 끝에 `.md`)를 그때그때 받아 읽는다. 문서 내용은 `uv.lock`에 설치된 `google-genai` 버전과 맞춰 본다. 기억이나 저장해 둔 사본을 최신으로 여기지 않는다.
<!-- add-stack-context: gemini-api end -->

# 화면 검토

이 프로젝트는 PySide6 데스크톱 프로그램이다. 화면은 아래 세 단계를 거친다. 테스트 통과만으로 화면 작업을 끝내지 않는다.

1. **만들기 전: 시안 검토**
   - 설계 단계(`shape-idea`)에서 `build-prototype`으로 가짜 데이터를 채운 화면 시안을 만든다.
   - 시안은 HTML 파일 하나다. 서버를 띄우지 않고 사장 PC 브라우저에서 파일을 바로 연다. 사장에게는 파일 경로를 알려 준다.
   - 데스크톱 창 크기(기본·최소)로 그리고, Qt 기본 위젯으로 만들 수 있는 모양만 쓴다.
   - 시안을 확인하는 브라우저 도구는 Playwright 브라우저 도구(`mcp__playwright__*`)다.
   - 승인된 시안은 `docs/specs/<slug>/prototype.html`로 남기고, 구현은 이 시안을 기준으로 한다.
2. **만드는 중: Claude가 화면 사진으로 확인**
   - 새 화면이나 상태(빈 상태, 오류, 긴 글자, 많은 데이터)를 만들면 `gui/screens.py`에 등록한다.
   - 화면을 고칠 때마다 `uv run python -m tools.snapshot`으로 찍고, `.tmp/screens/`의 그림을 직접 열어 본다.
   - 볼 것: 글자 잘림, 겹침, 한글 깨짐, 최소 크기에서 무너짐, 오류·빈 상태 표시, 승인된 시안과 다른 곳.
   - 찾은 문제는 고친 뒤 다시 찍어 확인한다. 클릭·입력 같은 동작은 pytest-qt 테스트로 확인한다.
3. **끝내기 전: 사장 확인**
   - `uv run python -m gui`로 프로그램을 띄운다. 사장에게 화면 사진과 확인 목록("이 칸에 이름을 넣고 버튼을 눌러 보세요" 같은 것)을 준다.
   - 사장이 승인하기 전에는 완료로 보고하지 않는다. 받은 의견은 고친 뒤 2단계부터 다시 한다.

## 그 밖의 실행 검증

- 파일을 만드는 기능은 실제로 한 번 돌려 `output/`의 결과 파일과 `logs/`의 기록을 직접 열어 확인한다.
- 돈·외부 발송·삭제가 걸린 기능은 모의 실행(`DRY_RUN`)으로 확인한다. 실제 실행은 사장 허락을 받는다.
- 스킬 본문(`implement` 등)이 브라우저 확인이나 로컬 서버 인계를 요구하면, 그 단계는 위 화면 검토로 대신한다. 인계할 때는 실행 명령(`uv run python -m gui`)과 화면 사진 경로를 넘긴다.

# LLM 평가

- 평가 폴더: `docs/specs/link-to-strategy-doc/evals/` (실행기 `runner.py`, 채점기·정답지·사례는 `link-to-strategy-doc/`). 정답지는 `.tmp/build_cases.py`가 아니라 `cases.jsonl`이 기준이다.
- 지금은 기준 25(변환 3회 × 채점용 12편, 누락·지어냄·섞임 0)를 재는 열린 평가다. 가장 좋았던 점수는 v3의 35/36이고, 앱(`tools/gemini.py`)에 들어 있는 지시문은 v7(채점용 34/36, 튜닝용 26/27)이다. 기록은 `_state.json`에 있다. 목표(36/36)에 닿기 전에는 `regression/`으로 졸업시키지 않는다.
- 채점용 12편은 v7을 고르는 근거로 쓰여 더 이상 가려진 시험이 아니다. 앞으로 점수가 올라도 채점용만으로 개선이라 하지 않고, 아직 보지 않은 새 글을 정답지에 더해 확인한다.
- 기준 26(확장 누락)은 기준 25와 따로 센다. 정답지 전략의 `ext`에 적힌 인자(시장 조건·매도 규칙·기간·비교 기준 등)가 결과의 한 행 안에 모두 있어야 하고, 결과 줄에는 `ext_omission`·`pass_ext`로 남는다. `pass`(기준 25)에는 들어가지 않는다. 정답지에 없는 전략 수는 `extra_strategies`로 남기지만 `pass`에는 넣지 않으니, 점수를 볼 때 같이 확인한다(v7의 60/40 글 1건이 전략 9개를 만든 적이 있다).
- 실행: `PYTHONUTF8=1 PYTHONPATH=. uv run python docs/specs/link-to-strategy-doc/evals/runner.py <변형 이름> --split tune|graded --reps 3` (진짜 Gemini 호출, 무료 키). 이미 점수가 있는 시도는 다시 돌지 않는다.
- 채점기를 고친 뒤에는 AI를 부르지 않고 `regrade.py <변형 이름>`으로 저장된 답을 다시 채점하고, `validate_grader.py`로 채점기를 검증한다.
- 변형 폴더(`baseline/`, `v1/`…)와 글 캐시에는 블로그 본문이 들어 있어 올리지 않는다(저작권). 정답지에는 티커·숫자만 적는다.
