from collections.abc import Iterable

from atlas.constants import SafetyState


SAFETY_PRECEDENCE: dict[SafetyState, int] = {
    SafetyState.unknown_or_not_ingested: 0,
    SafetyState.checked_not_triggered: 1,
    SafetyState.triggered: 2,
}


def strongest_safety_state(states: Iterable[SafetyState]) -> SafetyState:
    strongest = SafetyState.unknown_or_not_ingested
    for state in states:
        if SAFETY_PRECEDENCE[state] > SAFETY_PRECEDENCE[strongest]:
            strongest = state
    return strongest
