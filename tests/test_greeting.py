import pytest

from tools.greeting import make_greeting


def test_greets_by_name():
    assert make_greeting("홍길동") == "홍길동님, 안녕하세요!"


def test_trims_spaces():
    assert make_greeting("  홍길동 ") == "홍길동님, 안녕하세요!"


@pytest.mark.parametrize("name", ["", "   "])
def test_blank_name_is_an_error(name):
    with pytest.raises(ValueError, match="이름을 입력하세요"):
        make_greeting(name)
