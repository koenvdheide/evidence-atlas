import re

_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", _ANSI.sub("", s))


def assert_in_output(needle: str, output: str) -> None:
    assert _norm(needle) in _norm(output), f"{needle!r} not in CLI output:\n{output}"


def assert_not_in_output(needle: str, output: str) -> None:
    assert _norm(needle) not in _norm(output), f"{needle!r} unexpectedly in CLI output:\n{output}"
