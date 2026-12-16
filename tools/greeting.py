"""견본 업무 로직. 화면(gui/)과 떼어 두어서 창 없이도 테스트할 수 있다."""


def make_greeting(name: str) -> str:
    """이름으로 인사 문장을 만든다. 이름이 비어 있으면 ValueError."""
    cleaned = name.strip()
    if not cleaned:
        raise ValueError("이름을 입력하세요.")
    return f"{cleaned}님, 안녕하세요!"
