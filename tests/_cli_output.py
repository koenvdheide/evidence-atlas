import re

_ANSI = re.compile(r"\x1b\[[0-9;]*m")
# Rich panel borders (box-drawing block) get interleaved into wrapped text at 80 cols;
# strip them along with ANSI codes and all whitespace so a needle that wrapped across
# panel-bordered lines is still found.
_BOX = re.compile(r"[─-╿]")


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", _BOX.sub("", _ANSI.sub("", s)))


def in_output(needle: str, output: str) -> bool:
    return _norm(needle) in _norm(output)


def assert_in_output(needle: str, output: str) -> None:
    assert in_output(needle, output), f"{needle!r} not in CLI output:\n{output}"


def assert_not_in_output(needle: str, output: str) -> None:
    assert not in_output(needle, output), f"{needle!r} unexpectedly in CLI output:\n{output}"
