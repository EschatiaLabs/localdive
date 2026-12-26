"""Tell whether an action changed the screen."""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass, replace

import numpy as np
from numpy.typing import NDArray
from PIL import ImageChops

from localdive.interfaces import Shot
from localdive.perception.windows import Window

#: Two captures of the same content differ by less than this per color.
_NOISE = 12
#: Above this many changed pixels it cannot be a caret or a clock.
_LARGE = 5000
#: Sizes in logical UI units (scaled by Shot.display_scale). The bars are where systems show time.
_CARET_WIDTH, _CARET_HEIGHT = 3, (8, 80)
_TOP_BAR, _BOTTOM_BAR = 38, 48
_CLOCK_WIDTH, _CLOCK_HEIGHT = 200, 24
#: A yes belongs to the screen it was given for. Past this share of the window changed, it is
#: another screen. A spinner, a cursor or a ticking counter stays far below it, and carets and
#: clocks are already left out of the share.
APPROVAL_CHANGE_LIMIT = 0.02
#: Around the control the yes is for, a toast, a new color or one new digit in its label is
#: above this. A blinking caret is left out.
TARGET_CHANGE_LIMIT = 0.001
#: In logical UI units: the margin around a control, or the box around a bare place.
_TARGET_PADDING, _TARGET_SIDE = 16, 64
#: What moves on its own is left out of the window share up to this share of the window. Past
#: it, too little would be left to compare, and the yes stays bound to the whole window.
_MOVING_LIMIT = 0.5

Box = tuple[int, int, int, int]
#: role, name and box of a control in the accessibility tree.
Control = tuple[str, str, Box]


def _measure(
    before: Shot,
    after: Shot,
    box: tuple[int, int, int, int] | None = None,
) -> tuple[float, tuple[int, int, int, int] | None]:
    """Return (changed share 0..1, pixel bounds in after.image), ignoring noise/carets/clocks."""
    if before.image.size != after.image.size or before.origin != after.origin:
        return 1.0, (0, 0, after.image.width, after.image.height)
    first, second = before.image, after.image
    offset_x, offset_y = 0, 0
    if box is not None:
        left, top, right, bottom = _pixels(box, after)
        if right <= left or bottom <= top:
            return 0.0, None
        first = first.crop((left, top, right, bottom))
        second = second.crop((left, top, right, bottom))
        offset_x, offset_y = left, top
    changes = ImageChops.difference(first, second)
    edges = changes.getbbox()
    if edges is None:
        return 0.0, None
    size = changes.width * changes.height
    crop = changes.crop(edges)
    bands = crop.split()
    peak = bands[0]
    for band in bands[1:]:
        peak = ImageChops.lighter(peak, band)
    changed = np.asarray(peak) > _NOISE
    count = int(changed.sum())
    if count == 0:
        return 0.0, None
    rows, columns = np.nonzero(changed)
    ui_scale = after.display_scale
    scale_ratio = ui_scale / after.scale
    if count > _LARGE * scale_ratio * scale_ratio:
        bounds = (
            offset_x + edges[0] + int(columns.min()),
            offset_y + edges[1] + int(rows.min()),
            offset_x + edges[0] + int(columns.max()) + 1,
            offset_y + edges[1] + int(rows.max()) + 1,
        )
        return count / size, bounds
    counts, lefts, tops, rights, bottoms = _pieces(rows, columns, changed.shape[1])
    lefts = lefts + edges[0]
    rights = rights + edges[0]
    tops = tops + edges[1]
    bottoms = bottoms + edges[1]
    widths = (rights - lefts) / ui_scale
    heights = (bottoms - tops) / ui_scale
    low, high = _CARET_HEIGHT
    keep = ~((widths <= _CARET_WIDTH) & (heights >= low) & (heights <= high))
    if box is None:
        in_bar = (bottoms <= _TOP_BAR * ui_scale) | (
            tops >= after.image.height - _BOTTOM_BAR * ui_scale
        )
        keep &= ~(in_bar & (widths <= _CLOCK_WIDTH) & (heights <= _CLOCK_HEIGHT))
    if not keep.any():
        return 0.0, None
    count = int(counts[keep].sum())
    bounds = (
        offset_x + int(np.min(lefts[keep])),
        offset_y + int(np.min(tops[keep])),
        offset_x + int(np.max(rights[keep])),
        offset_y + int(np.max(bottoms[keep])),
    )
    return count / size, bounds


def difference(
    before: Shot,
    after: Shot,
    box: tuple[int, int, int, int] | None = None,
) -> float:
    """Return the changed share of the screen, or of box, from 0 to 1.

    A blinking caret never counts, nor does the clock in a menu bar or taskbar when the whole
    screen is compared. So 0 means that nothing happened, and a flipped checkbox is above 0.
    Pass the box of the window to leave out what moves elsewhere, such as a video or the Dock.
    Move the pointer to its place before the first capture: controls light up under it.
    """
    return _measure(before, after, box)[0]


def changed_box(
    before: Shot,
    after: Shot,
    box: tuple[int, int, int, int] | None = None,
    *,
    padding: int = 0,
) -> tuple[int, int, int, int] | None:
    """Return the dirty-rect bounding box (x, y, width, height) in desktop mouse units, or None.

    Ignores faint pixel noise, blinking carets, and menu-bar/taskbar clocks just like
    ``difference()``. Optional ``padding`` (in desktop units) expands the region and clamps it to
    the captured screen bounds.
    """
    _, bounds = _measure(before, after, box)
    if bounds is None:
        return None
    pad = max(0, padding)
    img_left, img_top, img_right, img_bottom = bounds
    full_left = math.floor(after.origin[0] / after.scale)
    full_top = math.floor(after.origin[1] / after.scale)
    full_right = math.ceil((after.origin[0] + after.image.width) / after.scale)
    full_bottom = math.ceil((after.origin[1] + after.image.height) / after.scale)
    left = max(full_left, math.floor((img_left + after.origin[0]) / after.scale) - pad)
    top = max(full_top, math.floor((img_top + after.origin[1]) / after.scale) - pad)
    right = min(full_right, math.ceil((img_right + after.origin[0]) / after.scale) + pad)
    bottom = min(full_bottom, math.ceil((img_bottom + after.origin[1]) / after.scale) + pad)
    if right <= left or bottom <= top:
        return None
    return (left, top, right - left, bottom - top)


@dataclass(frozen=True)
class ScreenSignature:
    """What was in front of the user when a question was asked."""

    app: str
    title: str
    shot: Shot
    box: tuple[int, int, int, int] | None
    target: Box | None = None
    control: Control | None = None
    moving: Box | None = None


def target_box(place: tuple[int, int] | None, control: Control | None) -> Box | None:
    """The control with a margin around it, or a box around the place when no control is known."""
    if control is not None and control[2][2] > 0 and control[2][3] > 0:
        x, y, width, height = control[2]
        pad = _TARGET_PADDING
        return x - pad, y - pad, width + 2 * pad, height + 2 * pad
    if place is not None:
        half = _TARGET_SIDE // 2
        return place[0] - half, place[1] - half, _TARGET_SIDE, _TARGET_SIDE
    return None


def sign(
    window: Window | None,
    shot: Shot,
    *,
    place: tuple[int, int] | None = None,
    control: Control | None = None,
    moving: Box | None = None,
) -> ScreenSignature:
    """Remember the active window and the picture. No window size means the whole screen.

    place and control bind the yes to what it is for: the picture around it, and the role, name
    and box the accessibility tree gives it. moving is the part that changes on its own, from
    motion().
    """
    box = window.box if window is not None and window.box[2] > 0 and window.box[3] > 0 else None
    return ScreenSignature(
        window.app if window else "",
        window.title if window else "",
        shot,
        box,
        target_box(place, control),
        control,
        moving,
    )


def motion(
    capture: Callable[[], Shot],
    shot: Shot,
    box: Box | None,
    *,
    samples: int = 3,
    gap_s: float = 0.05,
) -> Box | None:
    """The part of box, or of the screen, that changes on its own after shot, in desktop units."""
    moving: Box | None = None
    for _ in range(samples):
        time.sleep(gap_s)
        changed = changed_box(shot, capture(), box)
        if changed is not None:
            moving = changed if moving is None else _union(moving, changed)
    return moving


def _union(first: Box, second: Box) -> Box:
    left, top = min(first[0], second[0]), min(first[1], second[1])
    right = max(first[0] + first[2], second[0] + second[2])
    bottom = max(first[1] + first[3], second[1] + second[3])
    return left, top, right - left, bottom - top


def _masked(shot: Shot, area: Box) -> Shot:
    left, top, right, bottom = _pixels(area, shot)
    image = shot.image.copy()
    image.paste((0, 0, 0), (left, top, max(left, right), max(top, bottom)))
    return replace(shot, image=image)


def moved_on(asked: ScreenSignature, now: ScreenSignature) -> bool:
    """True when another window is in front or the window shows something else than before.

    A yes for a control also moves on when another control is there now, or when the picture
    around it changed at all. What moved on its own when either was signed is left out of the
    window share, never out of the picture around the control.
    """
    if (asked.app, asked.title) != (now.app, now.title):
        return True
    if asked.control is not None and now.control != asked.control:
        return True
    if (
        asked.target is not None
        and difference(asked.shot, now.shot, asked.target) > TARGET_CHANGE_LIMIT
    ):
        return True
    first, second = asked.shot, now.shot
    moving = asked.moving if now.moving is None else now.moving
    if asked.moving is not None and now.moving is not None:
        moving = _union(asked.moving, now.moving)
    whole = now.box or _extent(now.shot)
    if moving is not None and moving[2] * moving[3] <= _MOVING_LIMIT * whole[2] * whole[3]:
        first, second = _masked(first, moving), _masked(second, moving)
    return difference(first, second, now.box) > APPROVAL_CHANGE_LIMIT


def _extent(shot: Shot) -> Box:
    """The part of the desktop that a picture shows, in the units the mouse uses."""
    x, y, width, height = (round(side / shot.scale) for side in (*shot.origin, *shot.image.size))
    return x, y, width, height


def wait_until_still(
    capture: Callable[[], Shot],
    *,
    timeout_s: float = 2.0,
    still_s: float = 0.2,
    check: Callable[[], None] | None = None,
    box: tuple[int, int, int, int] | None = None,
) -> Shot:
    """Capture until the screen, or box, did not change for still_s or the time is up.

    Return the last frame. check runs between captures and may raise to stop.
    """
    deadline = time.monotonic() + timeout_s
    reference = shot = capture()
    since = time.monotonic()
    samples = 0
    while True:
        if check is not None:
            check()
        now = time.monotonic()
        if now >= deadline or samples >= 2 and now - since >= still_s:
            return shot
        time.sleep(min(0.05, still_s))
        shot = capture()
        samples += 1
        if difference(reference, shot, box):
            reference, since = shot, time.monotonic()
            samples = 0


def _pixels(box: tuple[int, int, int, int], shot: Shot) -> tuple[int, int, int, int]:
    """Return left, top, right, bottom of a box in the pixels of the picture."""
    x, y, width, height = box
    left = round(x * shot.scale) - shot.origin[0]
    top = round(y * shot.scale) - shot.origin[1]
    return (
        max(0, left),
        max(0, top),
        max(0, min(shot.image.width, left + round(width * shot.scale))),
        max(0, min(shot.image.height, top + round(height * shot.scale))),
    )


def _pieces(
    rows: NDArray[np.intp],
    columns: NDArray[np.intp],
    width: int,
) -> tuple[
    NDArray[np.intp],
    NDArray[np.intp],
    NDArray[np.intp],
    NDArray[np.intp],
    NDArray[np.intp],
]:
    """Split changed pixels into 5x5-connected pieces and return per-piece counts and bounds.

    Gaps of one pixel still connect (Chebyshev distance <= 2). Expects ``rows`` and ``columns``
    in row-major order (as returned by ``np.nonzero``) with ``0 <= columns < width``.
    """
    n = len(rows)
    if n == 0:
        empty = np.empty(0, dtype=np.intp)
        return empty, empty, empty, empty, empty
    xs = columns.astype(np.intp, copy=False)
    ys = rows.astype(np.intp, copy=False)
    if n == 1:
        return np.ones(1, dtype=np.intp), xs, ys, xs + 1, ys + 1

    # Stride with 4-column padding so +/-2 column offsets never alias adjacent rows.
    stride = width + 4
    keys = rows.astype(np.int64) * stride + columns.astype(np.int64)
    # Row-major order guarantees every undirected 5x5 edge has a positive forward offset.
    deltas = np.array(
        (
            1,
            2,
            stride - 2,
            stride - 1,
            stride,
            stride + 1,
            stride + 2,
            2 * stride - 2,
            2 * stride - 1,
            2 * stride,
            2 * stride + 1,
            2 * stride + 2,
        ),
        dtype=np.int64,
    )
    targets = keys[:, None] + deltas[None, :]
    sentinel = np.empty(n + 1, dtype=np.int64)
    sentinel[:n] = keys
    sentinel[n] = keys[-1] + 2 * stride + 3
    idx = np.searchsorted(keys, targets)
    matched = sentinel[idx] == targets
    u, _ = np.nonzero(matched)
    v = idx[matched]

    parent = np.arange(n, dtype=np.intp)
    while u.size:
        pu = parent[u]
        pv = parent[v]
        diff = pu != pv
        if not diff.any():
            break
        pu_d = pu[diff]
        pv_d = pv[diff]
        parent[np.maximum(pu_d, pv_d)] = np.minimum(pu_d, pv_d)
        while True:
            nxt = parent[parent]
            if np.array_equal(nxt, parent):
                break
            parent = nxt
        u = u[diff]
        v = v[diff]

    roots, inv, counts = np.unique(parent, return_inverse=True, return_counts=True)
    k = len(roots)
    info = np.iinfo(np.intp)
    lefts = np.full(k, info.max, dtype=np.intp)
    tops = np.full(k, info.max, dtype=np.intp)
    rights = np.full(k, info.min, dtype=np.intp)
    bottoms = np.full(k, info.min, dtype=np.intp)
    np.minimum.at(lefts, inv, xs)
    np.maximum.at(rights, inv, xs)
    np.minimum.at(tops, inv, ys)
    np.maximum.at(bottoms, inv, ys)
    return counts, lefts, tops, rights + 1, bottoms + 1
