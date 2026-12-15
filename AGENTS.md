# 언어

모든 대화는 한글로 한다. 답변, 질문, 커밋 메시지, PR 문안까지 해당된다.

경로, 명령어, 식별자, 라이브러리 이름, 로그 인용은 원문을 유지한다.

# 프로젝트 스킬 설치 방식

- `.claude/skills/<name>`과 `.agents/skills/<name>`은 symlink 없이 실제 디렉터리 복사본으로 둔다. Git for Windows는 기본 설정에서 symlink를 경로 한 줄짜리 텍스트 파일로 받아 와서 Claude Code가 스킬을 읽지 못한다.
- 새로 설치할 때는 `skills add`에 `--copy`를 붙인다. 붙이지 않으면 symlink로 설치된다. `skills-lock.json`에 `installMode: copy`가 남아 있으면 `skills update`와 `skills install`도 복사로 설치한다.
- `update-project-skills` 등 스킬 본문이 `.claude/skills/<name>`을 symlink로 가정하거나 검증하더라도 이 방식이 우선한다.

# 실행 검증

- 이 프로젝트는 화면 없는 Python 명령창 프로그램이다. 바뀐 동작은 테스트 통과에 그치지 말고 실제 명령으로 한 번 돌려 `output/`의 결과 파일과 `logs/`의 기록을 직접 열어 확인한다.
- 돈·외부 발송·삭제가 걸린 기능은 모의 실행(`DRY_RUN`)으로 확인한다. 실제 실행은 사장 허락을 받는다.
- 스킬 본문(`implement` 등)이 브라우저 확인이나 로컬 서버 인계를 요구하면, 그 단계는 위 방식으로 대신하고 실행한 명령과 결과 파일 경로를 인계한다.
