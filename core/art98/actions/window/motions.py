"""Window motions: a hop and a shake, each made of real window moves.

The shapes here are fitted to a reference video, measured frame by frame (see
`.kiro/specs/shake-jump/requirements.md`). The hop's per-frame place is checked on the
guest by a VM test in core/tests/test_stage.py. Random jumps are not a motion here: write
them with `Teleport` and a seeded `random.Random` (see docs/scenes/animations.md).
"""

from __future__ import annotations

import math
import random

from ...base import units
from ...base.animation import Animation
from ...base.rate_functions import linear, smoothstep
from ...errors import UsageError
from .win import Win

# The seed every helper uses by default: the one dialog_storm already seeds with (decision 24).
SEED = 98

# Progress (0 to 1 of the hop's run time) where each phase ends.
RISE_END = 0.4
HANG_END = 0.6
FALL_END = 13 / 15  # the fall takes 4/15 of the run, the landing the last 2/15
# Guest px the fall passes below rest, with the bounce on. Fixed, whatever the height.
DIP = 4
# Exponents of the rise (approach to the top) and of the fall (bounce on, bounce off).
RISE_SHAPE = 4
FALL_SHAPE_BOUNCE = 3.6
FALL_SHAPE_PLAIN = 3.2


def hop_offset(progress: float, height: float, bounce: bool) -> float:
    """How far above its rest place a hopping window is at `progress`, in guest px.

    `progress` runs from 0 to 1 over the hop. Positive is up. The rise is fast and
    slows at the top, the hang holds at `height`, and the fall starts slowly and
    speeds up. With `bounce` the fall ends `DIP` px below rest and the landing comes
    back to rest. Without it the fall ends at rest.
    """
    p = min(max(progress, 0.0), 1.0)
    if p <= RISE_END:
        u = p / RISE_END
        return height * (1 - math.exp(-RISE_SHAPE * u)) / (1 - math.exp(-RISE_SHAPE))
    if p <= HANG_END:
        return height
    if p <= FALL_END:
        v = (p - HANG_END) / (FALL_END - HANG_END)
        if bounce:
            return height - (height + DIP) * v**FALL_SHAPE_BOUNCE
        return height * (1 - v**FALL_SHAPE_PLAIN)
    if not bounce:
        return 0.0
    w = (p - FALL_END) / (1 - FALL_END)
    return -DIP * (1 - smoothstep(w))


RATE_FUNC_REFUSED = "a Hop's shape is fixed: give it run_time to change how long it takes, not rate_func"


class Hop(Animation):
    """A window rises, hangs, falls and lands, in the shape of the reference video.

    `height` is in guest px (default 30). `run_time` (default 0.625 s) stretches or
    shrinks the four phases together. With `bounce` (default on) the fall passes
    `DIP` px below rest, and the landing brings the window back to rest. The window's
    left edge never moves. A hop does not clamp to the work area, so near the top it
    can go partly off it.
    """

    run_time = 0.625
    fields = frozenset({"x", "y"})

    def __init__(self, target, *, height=30, bounce=True, **kwargs):
        if kwargs.get("rate_func") is not None:
            raise UsageError(RATE_FUNC_REFUSED)
        if not isinstance(target, Win):
            raise UsageError(
                f"Hop needs a window, not {type(target).__name__}: use a Win subclass"
            )
        if not math.isfinite(height) or height <= 0:
            raise UsageError(
                f"Hop height {height} must be a finite number of guest px, more than 0"
            )
        super().__init__(target, **kwargs)
        self.height = height
        self.bounce = bounce
        self._rest_y = 0.0

    def check_overrides(self, *, run_time, rate_func) -> None:
        if rate_func is not None:
            raise UsageError(RATE_FUNC_REFUSED)

    def begin(self, scene) -> None:
        super().begin(scene)
        self.target.refresh()
        if self.target.show != "normal":
            raise UsageError(
                f"{self.target._name()} is {self.target.show}: restore it first, "
                "a hop needs a window on the desktop"
            )
        self._rest_y = self.target.y

    def update(self, progress: float) -> None:
        self.target.y = self._rest_y - hop_offset(progress, self.height, self.bounce)


class Shake(Animation):
    """A window jitters about its rest place, and ends exactly there.

    Each frame has a new whole-pixel offset, drawn from `Random(seed)`, no further than
    `amplitude` guest px on each axis in `axes` ("x", "y" or "xy"). An offset that would
    take the window past the work area is reduced to fit. The window's size never changes.
    """

    rate_func = staticmethod(linear)

    def __init__(
        self, target, *, amplitude=3, duration=None, axes="xy", seed=SEED, **kwargs
    ):
        if not isinstance(target, Win):
            raise UsageError(
                f"Shake needs a window, not {type(target).__name__}: use a Win subclass"
            )
        if (
            isinstance(amplitude, bool)
            or not isinstance(amplitude, int)
            or amplitude < 1
        ):
            raise UsageError(
                f"Shake amplitude {amplitude!r} must be a whole number of guest px, 1 or more"
            )
        if axes not in ("x", "y", "xy"):
            raise UsageError(f"Shake axes {axes!r} must be 'x', 'y' or 'xy'")
        if duration is not None:
            if "run_time" in kwargs:
                raise UsageError("Shake takes duration or run_time, not both: pass one")
            if duration < 0:
                raise UsageError(f"Shake duration {duration} must not be negative")
            kwargs["run_time"] = duration
        kwargs.setdefault("run_time", 0.6)
        super().__init__(target, **kwargs)
        self.amplitude = amplitude
        self.axes = axes
        self.seed = seed
        self.fields = frozenset(axis for axis in ("x", "y") if axis in axes)
        self._offsets: list[tuple[int, int]] = []
        self._rest = (0, 0)

    def begin(self, scene) -> None:
        super().begin(scene)
        self.target.refresh()
        if self.target.show != "normal":
            raise UsageError(
                f"{self.target._name()} is {self.target.show}: restore it first, "
                "a shake needs a window on the desktop"
            )
        left, top, right, bottom = scene.work_area
        rest_x, rest_y, _, _ = self.target.rect
        width, height = self.target.size
        if not (
            left <= rest_x
            and top <= rest_y
            and rest_x + width <= right
            and rest_y + height <= bottom
        ):
            raise UsageError(
                f"{self.target._name()} starts outside the work area: move it on to "
                "the desktop before a shake, so the shake can stay on it"
            )
        self._rest = (rest_x, rest_y)
        count = max(1, units.frames(self.run_time, scene.output_fps))
        rng = random.Random(self.seed)
        offsets = []
        for _ in range(count - 1):
            dx = rng.randint(-self.amplitude, self.amplitude) if "x" in self.axes else 0
            dy = rng.randint(-self.amplitude, self.amplitude) if "y" in self.axes else 0
            # Drawn before the reduction, so the draws do not depend on where the window is.
            offsets.append(
                (
                    units.clamp(dx, left - rest_x, right - rest_x - width),
                    units.clamp(dy, top - rest_y, bottom - rest_y - height),
                )
            )
        offsets.append((0, 0))  # the last frame is exactly at rest
        self._offsets = offsets

    def interpolate(self, alpha: float) -> None:
        index = units.count(alpha, len(self._offsets))
        dx, dy = self._offsets[index - 1] if index else (0, 0)
        if "x" in self.axes:
            self.target.x = self._rest[0] + dx
        if "y" in self.axes:
            self.target.y = self._rest[1] + dy
