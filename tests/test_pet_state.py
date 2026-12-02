from dataclasses import replace

import pytest

from namiarsha.pet.state import ACTIVE_TRANSITION, IDLE_BLINK, PetState, Presentation


@pytest.mark.parametrize("state", list(PetState))
def test_state_selects_a_bounded_animation(state: PetState) -> None:
    presentation = Presentation(state=state, visible=True)
    expected = {
        PetState.IDLE: IDLE_BLINK,
        PetState.SLEEPING: None,
        PetState.PERMISSION: None,
        PetState.WARNING: None,
        PetState.ERROR: None,
    }
    assert presentation.animation == expected.get(state, ACTIVE_TRANSITION)
    assert IDLE_BLINK.interval_ms >= 125 and IDLE_BLINK.delay_ms > 0
    assert ACTIVE_TRANSITION.interval_ms >= 42 and ACTIVE_TRANSITION.frames == 16


@pytest.mark.parametrize(
    "quiet_mode",
    [Presentation(reduced_motion=True), Presentation(gaming=True), Presentation(focus_mode=True)],
)
def test_presentation_disables_motion_for_quiet_modes(quiet_mode: Presentation) -> None:
    assert replace(quiet_mode, visible=True, state=PetState.THINKING).animation is None
    assert Presentation(visible=False, state=PetState.THINKING).animation is None
