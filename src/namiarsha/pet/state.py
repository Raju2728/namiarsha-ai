"""State and animation policy shared by the desktop pet and future UI."""

from dataclasses import dataclass
from enum import StrEnum


class PetState(StrEnum):
    IDLE = "Idle"
    LISTENING = "Listening"
    THINKING = "Thinking"
    WORKING = "Working"
    PERMISSION = "Permission needed"
    SUCCESS = "Success"
    WARNING = "Warning"
    ERROR = "Error"
    SLEEPING = "Sleeping"


@dataclass(frozen=True, slots=True)
class Animation:
    interval_ms: int
    frames: int
    delay_ms: int = 0


IDLE_BLINK = Animation(interval_ms=125, frames=6, delay_ms=7500)
ACTIVE_TRANSITION = Animation(interval_ms=42, frames=16)


@dataclass(frozen=True, slots=True)
class Presentation:
    state: PetState = PetState.IDLE
    visible: bool = False
    reduced_motion: bool = False
    gaming: bool = False
    focus_mode: bool = False

    @property
    def animation(self) -> Animation | None:
        if (
            not self.visible
            or self.reduced_motion
            or self.gaming
            or self.focus_mode
            or self.state
            in (PetState.SLEEPING, PetState.PERMISSION, PetState.WARNING, PetState.ERROR)
        ):
            return None
        return IDLE_BLINK if self.state is PetState.IDLE else ACTIVE_TRANSITION
