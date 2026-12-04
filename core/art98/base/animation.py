"""Animations: what changes over a run_time, and how the changes combine."""

from __future__ import annotations

from collections.abc import Callable
from itertools import pairwise

from ..errors import UsageError
from .props import Box, Prop, point_of
from .rate_functions import linear, smooth
from .units import clamp, distance, lerp


class Animation:
    """One change over time.

    `Scene.play` calls `begin` once, then `update(progress)` on every frame
    with progress running to exactly 1, then `finish`. `update` applies the
    rate function and calls `interpolate(alpha)`, which is the method to
    override. Subclasses that run several timed stages override `update`
    instead, so the rate function shapes only the part it suits.

    `claims` names things only one animation may drive at a time, and `live`
    makes `play` pace frames by the host clock so the guest's own timers run
    at video speed.
    """

    run_time = 1.0
    rate_func = staticmethod(smooth)
    claims: tuple[str, ...] = ()
    # The window fields this animation drives while it runs: x, y, width, height.
    # None means not known yet (an Animate, until its begin).
    fields: frozenset[str] | None = frozenset()
    live = False

    def __init__(
        self,
        target=None,
        *,
        run_time: float | None = None,
        rate_func: Callable[[float], float] | None = None,
    ):
        self.target = target
        self.scene = None
        if run_time is not None:
            self.run_time = run_time
        if rate_func is not None:
            self.rate_func = rate_func

    def check_overrides(self, *, run_time, rate_func) -> None:
        """Refuse a play's run_time or rate_func override this animation cannot take.
        Called before any animation of the play is changed. Nothing is refused here."""

    def begin(self, scene) -> None:
        self.scene = scene
        if isinstance(self.target, Prop) and self.target.scene is None:
            scene.add(self.target)

    def update(self, progress: float) -> None:
        self.interpolate(self.rate_func(progress))

    def interpolate(self, alpha: float) -> None:
        pass

    def abort(self, scene) -> None:
        """Called instead of `finish` when the play raised after `begin`: undo
        any state `begin` set that only `finish` would clear."""

    def finish(self, scene) -> None:
        """Once, at the end: a window target is read back (not per frame) so a
        place the guest did not give is reported."""
        settle = getattr(self.target, "settle", None)  # Box targets and None have none
        if settle is not None:
            settle()


class Wait(Animation):
    """Do nothing for a while. Useful inside a Succession."""

    rate_func = staticmethod(linear)

    def __init__(self, run_time: float = 1.0):
        super().__init__(run_time=run_time)


class Instant(Animation):
    """Something Windows does at once. It takes one frame on its own."""

    run_time = 0.0
    rate_func = staticmethod(linear)

    def __init__(self, target=None, **kwargs):
        super().__init__(target, **kwargs)
        self._done = False

    def begin(self, scene) -> None:
        super().begin(scene)
        self._done = False

    def update(self, progress: float) -> None:
        if not self._done:
            self._done = True
            self.act()

    def act(self) -> None:
        raise NotImplementedError


def fields_clash(
    first: Animation,
    first_span: tuple[float, float],
    second: Animation,
    second_span: tuple[float, float],
    *,
    sequenced: bool,
    first_fields: frozenset[str] | None = None,
    second_fields: frozenset[str] | None = None,
) -> frozenset[str]:
    """The window fields that `first` and `second` both drive while they overlap.

    `first` is the earlier of the two in its list. Empty means no clash. Spans are
    (start, end) in seconds on one timeline. An instant has start == end. When
    `sequenced` is true (the two are in one Succession), an instant that comes first
    does not clash with the child after it, because that child starts once the
    instant has acted. `first_fields` and `second_fields` override the fields read
    from the animations (see `_check_late`).
    """
    if first.target is not second.target:
        return frozenset()
    if first_fields is None:
        first_fields = first.fields
    if second_fields is None:
        second_fields = second.fields
    shared = (first_fields or frozenset()) & (second_fields or frozenset())
    if not shared:
        return frozenset()
    (a0, a1), (b0, b1) = first_span, second_span
    if sequenced and a0 == a1:
        return (
            frozenset()
        )  # an instant that comes first acts before the next child starts
    if a0 == a1 and b0 == b1:
        overlap = a0 == b0
    elif a0 == a1:
        overlap = b0 <= a0 < b1
    elif b0 == b1:
        overlap = a0 <= b0 < a1
    else:
        overlap = a0 < b1 and b0 < a1
    return frozenset(shared) if overlap else frozenset()


def check_field_clashes(items) -> None:
    """Refuse the first pair of `items` that drives a common field at once.

    `items` is a list of (animation, (start, end), chain) in list order, where `chain`
    says the groups each item sits in (see `timed_leaves`). Each pair is read as
    (earlier, later). Items whose fields are not known yet are skipped.
    """
    for index, (second, second_span, second_chain) in enumerate(items):
        for first, first_span, first_chain in items[:index]:
            shared = fields_clash(
                first,
                first_span,
                second,
                second_span,
                sequenced=_sequenced(first_chain, second_chain),
            )
            if shared:
                raise UsageError(_clash_text(first, second, shared))


def timed_leaves(animations) -> list[tuple[Animation, tuple[float, float], tuple]]:
    """Every animation a play runs, groups flattened, with its span in play seconds.

    Each item is (animation, (start, end), chain). `chain` is ((group, index), ...)
    from the outermost group in, so two items in one Succession can be sequenced. A
    group's own timing scales its children (linear: its `rate_func` is not applied
    here), so a group with a non-linear rate_func is checked on its natural timing.
    """
    found: list = []
    spans = [(0.0, animation.run_time) for animation in animations]
    _collect(animations, spans, 0.0, 1.0, None, (), found)
    return found


def _collect(animations, spans, offset, scale, owner, chain, found) -> None:
    for index, (animation, (start, end)) in enumerate(zip(animations, spans)):
        here = (*chain, (owner, index)) if owner is not None else chain
        if isinstance(animation, AnimationGroup):
            factor = (
                animation.run_time / animation.natural_time
                if animation.natural_time
                else 1.0
            )
            _collect(
                animation.animations,
                animation._spans,
                offset + start * scale,
                scale * factor,
                animation,
                here,
                found,
            )
        else:
            found.append(
                (animation, (offset + start * scale, offset + end * scale), here)
            )


def _fields_in_play(animation, played: dict) -> frozenset | None:
    """The fields an animation drives in the play now running. An Animate reset by its
    finish reads the value it learned at its begin, from `played`."""
    if animation.fields is not None:
        return animation.fields
    return played.get(id(animation))


def _sequenced(first_chain, second_chain) -> bool:
    """Whether the two items are children of one Succession, at their first difference."""
    for (group_a, index_a), (group_b, index_b) in zip(first_chain, second_chain):
        if group_a is not group_b:
            return False
        if index_a != index_b:
            return bool(getattr(group_a, "sequenced", False))
    return False


def _clash_text(first, second, shared) -> str:
    window = first.target
    name = window._name() if hasattr(window, "_name") else repr(window)
    return (
        f"{type(first).__name__} and {type(second).__name__} both drive "
        f"{', '.join(sorted(shared))} of {name}: put them in a Succession, "
        "or in separate play calls"
    )


class AnimationGroup(Animation):
    """Run animations together, or staggered by lag_ratio.

    With lag_ratio 0 they all start at once. With 1 each starts as the one
    before it ends. A child's `begin` runs when its turn comes, so a Click
    starts from wherever the pointer is by then.
    """

    rate_func = staticmethod(linear)
    sequenced = False  # True for a Succession: its children do not overlap

    def __init__(
        self,
        *animations: Animation,
        lag_ratio: float = 0.0,
        run_time: float | None = None,
        rate_func=None,
    ):
        super().__init__(run_time=run_time, rate_func=rate_func)
        if lag_ratio < 0:
            raise UsageError(f"lag_ratio {lag_ratio} is negative; use 0 or more")
        self.animations = animations
        self.lag_ratio = lag_ratio
        self._spans: list[tuple[float, float]] = []
        start = 0.0
        for animation in animations:
            self._spans.append((start, start + animation.run_time))
            start += animation.run_time * lag_ratio
        self.natural_time = max((end for _, end in self._spans), default=0.0)
        if run_time is None:
            self.run_time = self.natural_time
        self.claims = tuple({claim for a in animations for claim in a.claims})
        self._check_overlaps()
        self._begun: set[int] = set()
        self._finished: set[int] = set()

    def _check_overlaps(self) -> None:
        for i, first in enumerate(self.animations):
            for j, second in enumerate(self.animations[:i]):
                a, b = self._spans[i], self._spans[j]
                shared = set(first.claims) & set(second.claims)
                if shared and a[0] < b[1] and b[0] < a[1]:
                    raise UsageError(
                        f"two animations in a group both drive the {shared.pop()}"
                    )
        check_field_clashes(
            [
                (child, span, ((self, index),))
                for index, (child, span) in enumerate(zip(self.animations, self._spans))
            ]
        )

    def _check_late(self, animation) -> None:
        """Check an animation whose fields were unknown until its begin, against
        every other animation of the play that is known (see `Scene.play`)."""
        leaves = getattr(self.scene, "_play_leaves", [])
        played = getattr(self.scene, "_play_fields", {})
        index = next((i for i, item in enumerate(leaves) if item[0] is animation), None)
        if index is None:
            return  # not part of a play: nothing else to check it against
        for other_index, other in enumerate(leaves):
            if other_index == index:
                continue
            first, second = (
                (other, leaves[index])
                if other_index < index
                else (leaves[index], other)
            )
            shared = fields_clash(
                first[0],
                first[1],
                second[0],
                second[1],
                sequenced=_sequenced(first[2], second[2]),
                first_fields=_fields_in_play(first[0], played),
                second_fields=_fields_in_play(second[0], played),
            )
            if shared:
                raise UsageError(_clash_text(first[0], second[0], shared))

    def begin(self, scene) -> None:
        super().begin(scene)
        self._begun.clear()
        self._finished.clear()

    def abort(self, scene) -> None:
        for index, animation in enumerate(self.animations):
            if index in self._begun and index not in self._finished:
                animation.abort(scene)

    def update(self, progress: float) -> None:
        now = self.rate_func(progress) * self.natural_time
        if progress >= 1:
            now = self.natural_time
        for index, (animation, (start, end)) in enumerate(
            zip(self.animations, self._spans)
        ):
            if index in self._finished or now < start:
                continue
            if index not in self._begun:
                self._begun.add(index)
                unknown = animation.fields is None
                animation.begin(self.scene)
                if unknown:
                    self._check_late(animation)
            local = 1.0 if end <= start else min(1.0, (now - start) / (end - start))
            animation.update(local)
            if local >= 1:
                self._finished.add(index)
                animation.finish(self.scene)


class Succession(AnimationGroup):
    """Run animations one after another."""

    sequenced = True

    def __init__(self, *animations: Animation, **kwargs):
        kwargs.setdefault("lag_ratio", 1.0)
        super().__init__(*animations, **kwargs)


class LaggedStart(AnimationGroup):
    """Start each animation a fraction of the way through the one before."""

    def __init__(self, *animations: Animation, lag_ratio: float = 0.05, **kwargs):
        super().__init__(*animations, lag_ratio=lag_ratio, **kwargs)


class MoveAlongPath(Animation):
    """Carry a prop's centre along a path.

    The path is a list of points, or a function from 0..1 to a point.
    """

    fields = frozenset({"x", "y"})

    def __init__(self, target: Box, path, **kwargs):
        super().__init__(target, **kwargs)
        self.path = path_function(path)

    def begin(self, scene) -> None:
        if getattr(self.target, "one_frame_moves", False):
            raise UsageError(
                "a DesktopIcon moves only in one frame: change its place and let the next "
                "frame show it (animated desktop icons are out of scope, docs/design/decisions.md)"
            )
        super().begin(scene)
        self.target.refresh()

    def interpolate(self, alpha: float) -> None:
        self.target.move_to(self.path(alpha))


def path_function(path) -> Callable[[float], tuple[float, float]]:
    """Turn a list of points into a function of 0..1, by distance along it.

    Points given as Spots are located at the first call, which is when the
    animation begins, so a path built up front follows the windows as they are then.
    """
    if callable(path):
        return path
    if len(path) < 2:
        raise UsageError("a path needs at least two points")
    measured = {}

    def measure():
        points = [point_of(p) for p in path]
        pairs = list(pairwise(points))
        lengths = [distance(a, b) for a, b in pairs]
        measured.update(
            points=points, pairs=pairs, lengths=lengths, total=sum(lengths) or 1.0
        )

    def along(t: float):
        if not measured:
            measure()
        remaining = clamp(t, 0.0, 1.0) * measured["total"]
        for (a, b), length in zip(measured["pairs"], measured["lengths"]):
            if remaining <= length and length:
                return lerp(a, b, remaining / length)
            remaining -= length
        return measured["points"][-1]

    return along


class Animate(Animation):
    """What `prop.animate` builds: layout methods played as an animation.

    The calls are replayed on a copy to find the end state, and only the
    fields that differ are driven, so a move and a resize of one window can
    share a `play` and still reach the guest as one SetWindowPos per frame.
    """

    def __init__(self, target: Box):
        super().__init__(target)
        self.claims = target.claims
        self.fields = None  # known at begin: the fields that differ
        self._calls: list[tuple[str, tuple, dict]] = []
        self._start: dict[str, float] = {}
        self._end: dict[str, float] = {}

    def __call__(self, *, run_time=None, rate_func=None) -> Animate:
        if run_time is not None:
            self.run_time = run_time
        if rate_func is not None:
            self.rate_func = rate_func
        return self

    def __getattr__(self, name: str):
        if name not in Box.LAYOUT:
            raise AttributeError(f"{name!r} cannot be animated")

        def record(*args, **kwargs) -> Animate:
            self._calls.append((name, args, kwargs))
            return self

        return record

    def begin(self, scene) -> None:
        super().begin(scene)
        self.target.refresh()
        ghost = self.target.ghost()
        for name, args, kwargs in self._calls:
            getattr(ghost, name)(*args, **kwargs)
        fields = ("x", "y", "width", "height")
        self._start = {f: getattr(self.target, f) for f in fields}
        self._end = {
            f: getattr(ghost, f) for f in fields if getattr(ghost, f) != self._start[f]
        }
        self.fields = frozenset(self._end)
        scene._play_fields[id(self)] = self.fields

    def interpolate(self, alpha: float) -> None:
        for field, end in self._end.items():
            start = self._start[field]
            setattr(self.target, field, lerp(start, end, alpha))

    def finish(self, scene) -> None:
        super().finish(scene)
        self.fields = None  # unknown again until the next begin

    def abort(self, scene) -> None:
        super().abort(scene)
        self.fields = None
