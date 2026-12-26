from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pytest
from PIL import Image, ImageDraw

from localdive.interfaces import Shot
from localdive.perception.change import (
    APPROVAL_CHANGE_LIMIT,
    _pieces,
    changed_box,
    difference,
    motion,
    moved_on,
    sign,
    wait_until_still,
)
from localdive.perception.windows import Window


def shot(
    draw: Callable[[ImageDraw.ImageDraw], None] = lambda canvas: None,
    *,
    size: tuple[int, int] = (800, 600),
    origin: tuple[int, int] = (0, 0),
    scale: float = 1.0,
    display_scale: float = 1.0,
) -> Shot:
    image = Image.new("RGB", size, "white")
    draw(ImageDraw.Draw(image))
    return Shot(image, 1, origin, scale, display_scale=display_scale)


def test_same_picture_is_no_change() -> None:
    assert difference(shot(), shot()) == 0


def test_faint_noise_is_no_change() -> None:
    noisy = shot(lambda canvas: canvas.rectangle((100, 100, 400, 400), fill=(250, 250, 248)))
    assert difference(shot(), noisy) == 0


@pytest.mark.parametrize(("width", "scale"), [(1, 1.0), (2, 1.0), (3, 1.0), (4, 2.0), (6, 2.0)])
def test_blinking_caret_is_no_change(width: int, scale: float) -> None:
    height = round(18 * scale)
    caret = shot(
        lambda canvas: canvas.rectangle((300, 200, 299 + width, 199 + height), fill="black"),
        scale=scale,
    )
    assert difference(shot(scale=scale), caret) == 0
    assert difference(shot(scale=scale), caret, (100, 80, 200, 200)) == 0


def test_check_mark_is_a_change() -> None:
    checked = shot(lambda canvas: canvas.line([(300, 206), (304, 210), (311, 202)], "black", 2))
    assert difference(shot(), checked) > 0
    around = (280, 180, 60, 60)
    assert difference(shot(), checked, around) > difference(shot(), checked)


def test_clock_counts_only_inside_a_box() -> None:
    clock = shot(lambda canvas: canvas.text((740, 8), "12:31", fill="black"))
    assert difference(shot(), clock) == 0
    assert difference(shot(), clock, (730, 0, 70, 30)) > 0
    taskbar = shot(lambda canvas: canvas.text((740, 580), "12:31", fill="black"))
    assert difference(shot(), taskbar) == 0


def test_toggle_in_a_toolbar_below_the_menu_bar_is_a_change() -> None:
    bold = shot(lambda canvas: canvas.rectangle((200, 30, 223, 51), fill="lightblue"))
    assert difference(shot(), bold) > 0


def test_caret_beside_a_real_change_is_not_counted() -> None:
    def both(canvas: ImageDraw.ImageDraw) -> None:
        canvas.rectangle((300, 200, 300, 217), fill="black")
        canvas.rectangle((500, 300, 509, 309), fill="black")

    assert difference(shot(), shot(both)) == 100 / (800 * 600)


def test_new_page_is_a_large_change() -> None:
    page = shot(lambda canvas: canvas.rectangle((0, 100, 799, 499), fill="navy"))
    assert difference(shot(), page) == pytest.approx(2 / 3, abs=0.01)


def test_box_is_in_mouse_units_on_a_second_scaled_monitor() -> None:
    def button(canvas: ImageDraw.ImageDraw) -> None:
        canvas.rectangle((200, 100, 299, 139), fill="green")

    before = shot(origin=(3840, 0), scale=2.0)
    after = shot(button, origin=(3840, 0), scale=2.0)
    assert difference(before, after, (2020, 50, 50, 20)) == 1
    assert difference(before, after, (2100, 50, 50, 20)) == 0


def test_box_outside_the_picture_is_no_change() -> None:
    assert difference(shot(), shot(), (5000, 5000, 10, 10)) == 0


def test_other_monitor_or_size_is_a_change() -> None:
    assert difference(shot(), shot(origin=(800, 0))) == 1
    assert difference(shot(), shot(size=(640, 480))) == 1


def test_wait_returns_the_frame_after_the_last_change() -> None:
    frames = [
        shot(lambda canvas, i=i: canvas.rectangle((0, 0, 50 * i, 200), fill="red"))
        for i in range(4)
    ]
    taken = []

    def capture() -> Shot:
        taken.append(frames[min(len(taken), 3)])
        return taken[-1]

    assert wait_until_still(capture, still_s=0.02) is frames[3]
    assert len(taken) >= 5


def test_wait_sees_a_slow_fade(monkeypatch: pytest.MonkeyPatch) -> None:
    level = [0]
    clock = [0.0]

    monkeypatch.setattr("localdive.perception.change.time.monotonic", lambda: clock[0])
    monkeypatch.setattr(
        "localdive.perception.change.time.sleep",
        lambda seconds: clock.__setitem__(0, clock[0] + seconds),
    )

    def capture() -> Shot:
        clock[0] += 0.11
        level[0] = min(200, level[0] + 8)
        value = 255 - level[0]
        return shot(lambda canvas: canvas.rectangle((0, 0, 400, 400), fill=(value,) * 3))

    wait_until_still(capture, still_s=0.15, timeout_s=10)
    assert level[0] == 200


def test_wait_gives_up_on_a_screen_that_never_rests() -> None:
    count = [0]

    def capture() -> Shot:
        count[0] += 1
        color = "red" if count[0] % 2 else "blue"
        return shot(lambda canvas: canvas.rectangle((0, 0, 400, 400), fill=color))

    assert wait_until_still(capture, timeout_s=0.3).image.size == (800, 600)


def test_wait_ignores_movement_outside_the_box() -> None:
    count = [0]

    def capture() -> Shot:
        count[0] += 1
        left = 10 * (count[0] % 7)
        return shot(lambda canvas: canvas.ellipse((left, 400, left + 60, 460), fill="green"))

    wait_until_still(capture, timeout_s=10, still_s=0.1, box=(0, 0, 800, 300))
    assert count[0] < 10


def test_wait_can_be_stopped() -> None:
    def stop() -> None:
        raise RuntimeError("stopped")

    with pytest.raises(RuntimeError, match="stopped"):
        wait_until_still(shot, check=stop)


def test_changed_box_returns_none_for_noise_carets_and_clocks() -> None:
    noisy = shot(lambda canvas: canvas.rectangle((100, 100, 400, 400), fill=(250, 250, 248)))
    caret = shot(lambda canvas: canvas.rectangle((300, 200, 301, 217), fill="black"))
    clock = shot(lambda canvas: canvas.text((740, 8), "12:31", fill="black"))

    assert changed_box(shot(), shot()) is None
    assert changed_box(shot(), noisy) is None
    assert changed_box(shot(), caret) is None
    assert changed_box(shot(), clock) is None


def test_changed_box_ignores_caret_beside_real_change_and_maps_scaled_negative_origin() -> None:
    def both(canvas: ImageDraw.ImageDraw) -> None:
        canvas.rectangle((300, 200, 300, 217), fill="black")  # blinking caret
        canvas.rectangle((500, 300, 519, 319), fill="black")  # real 20x20 change

    assert changed_box(shot(), shot(both)) == (500, 300, 20, 20)
    assert changed_box(shot(), shot(both), padding=10) == (490, 290, 40, 40)

    # Negative-origin HiDPI (scale=2.0): physical (200..299, 100..139) -> (-860, 50, 50, 20)
    before = shot(origin=(-1920, 0), scale=2.0)
    after = shot(
        lambda canvas: canvas.rectangle((200, 100, 299, 139), fill="green"),
        origin=(-1920, 0),
        scale=2.0,
    )
    assert changed_box(before, after) == (-860, 50, 50, 20)
    # Padding clamps cleanly to the monitor's desktop bounds (-960.. -560, 0..300)
    assert changed_box(before, after, padding=200) == (-960, 0, 350, 270)


def test_changed_box_handles_large_changes_and_mismatched_frames() -> None:
    # > 5000 pixels (fast path) plus faint noise elsewhere that must not widen the bounds
    def large_with_noise(canvas: ImageDraw.ImageDraw) -> None:
        canvas.rectangle((0, 0, 50, 50), fill=(250, 250, 248))  # faint noise <= 12
        canvas.rectangle((100, 120, 249, 219), fill="navy")  # 150x100 = 15,000 px

    assert changed_box(shot(), shot(large_with_noise)) == (100, 120, 150, 100)
    assert changed_box(shot(), shot(size=(640, 480))) == (0, 0, 640, 480)
    assert changed_box(shot(), shot(origin=(800, 0))) == (800, 0, 800, 600)


@pytest.mark.parametrize(("width", "height"), [(4, 36), (6, 36), (6, 150)])
def test_display_scale_200_filters_caret_at_double_pixel_size(width: int, height: int) -> None:
    def draw_caret(canvas: ImageDraw.ImageDraw) -> None:
        canvas.rectangle((300, 200, 299 + width, 199 + height), fill="black")

    # At 100% display scaling, a 4-6 px wide or 150 px tall bar is too large to be a caret.
    assert difference(shot(), shot(draw_caret)) > 0

    # At 200% display scaling with scale=1.0 (Windows/X11), the same pixel bar is a caret.
    before = shot(scale=1.0, display_scale=2.0)
    after = shot(draw_caret, scale=1.0, display_scale=2.0)
    assert difference(before, after) == 0
    assert difference(before, after, (100, 80, 400, 400)) == 0
    assert changed_box(before, after) is None

    # Exceeding the 200% caret width limit (7 > 3 * 2.0) still counts as a real change.
    wide = shot(
        lambda canvas: canvas.rectangle((300, 200, 306, 235), fill="black"),
        scale=1.0,
        display_scale=2.0,
    )
    assert difference(before, wide) > 0
    assert changed_box(before, wide) == (300, 200, 7, 36)


def test_display_scale_200_filters_taskbar_and_top_bar_clocks_at_double_pixel_size() -> None:
    # Taskbar clock at 200% scaling: sits inside the 96 px bottom bar (y=520..559, outside 1x 48 px)
    # and spans 260x40 px (exceeding 1x 200x24 clock bounds and 1x 5000 px fast-path limit).
    def draw_taskbar_clock(canvas: ImageDraw.ImageDraw) -> None:
        canvas.rectangle((500, 520, 759, 559), fill="black")

    # Top bar clock at 200% scaling: sits inside the 76 px top bar (y=24..63, outside 1x 38 px).
    def draw_top_clock(canvas: ImageDraw.ImageDraw) -> None:
        canvas.rectangle((520, 24, 759, 63), fill="black")

    assert difference(shot(), shot(draw_taskbar_clock)) > 0
    assert difference(shot(), shot(draw_top_clock)) > 0

    before = shot(scale=1.0, display_scale=2.0)
    taskbar = shot(draw_taskbar_clock, scale=1.0, display_scale=2.0)
    top_bar = shot(draw_top_clock, scale=1.0, display_scale=2.0)

    assert difference(before, taskbar) == 0
    assert changed_box(before, taskbar) is None
    assert difference(before, taskbar, (490, 510, 280, 60)) > 0

    assert difference(before, top_bar) == 0
    assert changed_box(before, top_bar) is None

    # A control below the 200% top bar margin (y=80..119) is still detected with mouse-unit bounds.
    toolbar = shot(
        lambda canvas: canvas.rectangle((200, 80, 249, 119), fill="lightblue"),
        scale=1.0,
        display_scale=2.0,
    )
    assert difference(before, toolbar) > 0
    assert changed_box(before, toolbar) == (200, 80, 50, 40)


def test_macos_retina_keeps_large_fast_path_threshold_at_5000_pixels() -> None:
    # A 150x40 (6,000 px > 5,000) block in the top bar on 2x Retina must keep upstream's
    # fast-path behavior instead of expanding _LARGE to 20,000 px.
    before = shot(size=(2880, 1800), scale=2.0)
    after = shot(
        lambda canvas: canvas.rectangle((1000, 10, 1149, 49), fill="black"),
        size=(2880, 1800),
        scale=2.0,
    )
    assert difference(before, after) == pytest.approx(6000 / (2880 * 1800))
    assert changed_box(before, after) == (500, 5, 75, 20)


# A yes belongs to the screen it was given for


def _window(title: str = "Editor", app: str = "Notes") -> Window:
    return Window(1, title, app, box=(0, 0, 400, 300))


def _block(share: float) -> Callable[[ImageDraw.ImageDraw], None]:
    """Paint this share of the 400 x 300 window."""
    height = round(300 * share * 400 / 200)
    return lambda canvas: canvas.rectangle((0, 0, 199, height - 1), fill="black")


def test_the_same_window_and_picture_still_hold_the_approval() -> None:
    assert not moved_on(sign(_window(), shot()), sign(_window(), shot()))


def test_another_title_or_app_moves_on() -> None:
    asked = sign(_window(), shot())
    assert moved_on(asked, sign(_window("Bank"), shot()))
    assert moved_on(asked, sign(_window(app="Bank"), shot()))
    assert moved_on(asked, sign(None, shot()))


def test_a_change_below_the_limit_holds_and_one_above_it_moves_on() -> None:
    asked = sign(_window(), shot())
    below = sign(_window(), shot(_block(APPROVAL_CHANGE_LIMIT / 2)))
    above = sign(_window(), shot(_block(APPROVAL_CHANGE_LIMIT * 4)))
    assert not moved_on(asked, below)
    assert moved_on(asked, above)


def test_a_window_without_a_size_compares_the_whole_screen() -> None:
    nowhere = Window(1, "Editor", "Notes")
    assert sign(nowhere, shot()).box is None
    assert moved_on(sign(nowhere, shot()), sign(nowhere, shot(_block(1.0))))


# The yes is also bound to the control it was given for

_SEND = (300, 250, 80, 24)


def _over_the_button(fill: str) -> Callable[[ImageDraw.ImageDraw], None]:
    """A toast of 100 x 20 over the button: under 2 percent of the window."""
    return lambda canvas: canvas.rectangle((290, 245, 389, 264), fill=fill)


def _label(text: str) -> Callable[[ImageDraw.ImageDraw], None]:
    return lambda canvas: canvas.text((310, 255), text, fill="black")


def test_a_small_change_over_the_control_moves_on_where_the_window_share_does_not() -> None:
    window, place = _window(), (340, 262)
    toast = shot(_over_the_button("gray"))
    relabelled = shot(_label("Pay"))
    assert not moved_on(sign(window, shot()), sign(window, toast))
    assert not moved_on(sign(window, shot(_label("Send"))), sign(window, relabelled))

    asked = sign(window, shot(), place=place, control=("button", "Send", _SEND))
    assert moved_on(asked, sign(window, toast, place=place, control=("button", "Send", _SEND)))
    labelled = sign(window, shot(_label("Send")), place=place, control=("button", "Send", _SEND))
    assert moved_on(
        labelled, sign(window, relabelled, place=place, control=("button", "Send", _SEND))
    )


def test_another_control_at_the_place_moves_on() -> None:
    window, place = _window(), (340, 262)
    asked = sign(window, shot(), place=place, control=("button", "Send", _SEND))

    assert moved_on(asked, sign(window, shot(), place=place, control=("button", "Pay", _SEND)))
    moved = (300, 280, 80, 24)
    assert moved_on(asked, sign(window, shot(), place=place, control=("button", "Send", moved)))
    assert not moved_on(asked, sign(window, shot(), place=place, control=("button", "Send", _SEND)))


def test_a_caret_next_to_the_control_still_holds_the_approval() -> None:
    window, place = _window(), (340, 262)
    caret = shot(lambda canvas: canvas.rectangle((385, 252, 386, 270), fill="black"))

    asked = sign(window, shot(), place=place, control=("textbox", "To", _SEND))
    assert not moved_on(asked, sign(window, caret, place=place, control=("textbox", "To", _SEND)))


def test_one_new_digit_on_the_control_moves_on() -> None:
    window, place, control = _window(), (340, 262), ("button", "Pay", _SEND)
    asked = sign(window, shot(_label("Pay $100")), place=place, control=control)

    assert moved_on(asked, sign(window, shot(_label("Pay $200")), place=place, control=control))


# A part of the window that moves on its own, like a video, does not take every yes away


def _video(frame: int) -> Callable[[ImageDraw.ImageDraw], None]:
    """A video of 100 x 60 in the corner: 5 percent of the window, another frame each time."""
    color = (40 + frame * 37 % 200, 0, 0)
    return lambda canvas: canvas.rectangle((0, 0, 99, 59), fill=color)


def _playing() -> Callable[[], Shot]:
    frames = iter(range(1000))
    return lambda: shot(_video(next(frames)))


def test_what_moves_while_asking_is_left_out_of_the_window_share() -> None:
    window, capture = _window(), _playing()
    first = capture()
    asked = sign(window, first, moving=motion(capture, first, window.box))
    later = capture()
    now = sign(window, later, moving=motion(capture, later, window.box))

    assert asked.moving is not None
    assert not moved_on(asked, now)
    assert moved_on(sign(window, first), sign(window, later))


def test_a_change_outside_of_the_moving_part_still_moves_on() -> None:
    window, capture = _window(), _playing()
    first = capture()
    asked = sign(window, first, moving=motion(capture, first, window.box))
    toast = shot(lambda canvas: canvas.rectangle((200, 100, 399, 159), fill="black"))

    assert moved_on(asked, sign(window, toast))


def test_motion_over_the_control_still_moves_on() -> None:
    window, capture = _window(), _playing()
    first = capture()
    place = (50, 30)
    asked = sign(window, first, place=place, moving=motion(capture, first, window.box))

    assert moved_on(asked, sign(window, capture(), place=place))


def test_motion_over_most_of_the_window_is_never_left_out() -> None:
    window = _window()
    frames = iter(range(1000))

    def capture() -> Shot:
        color = (40 + next(frames) * 37 % 200, 0, 0)
        return shot(lambda canvas: canvas.rectangle((0, 0, 399, 199), fill=color))

    first = capture()
    asked = sign(window, first, moving=motion(capture, first, window.box))

    assert moved_on(asked, sign(window, capture()))


def _reference_pieces(mask: np.ndarray) -> list[tuple[int, int, int, int, int]]:
    """Reference pure-Python 5x5 BFS returning sorted (count, left, top, right, bottom) tuples."""
    rows, cols = np.nonzero(mask)
    points = set(zip(cols.tolist(), rows.tolist(), strict=True))
    stats: list[tuple[int, int, int, int, int]] = []
    while points:
        piece = [points.pop()]
        for x, y in piece:
            near = {(x + dx, y + dy) for dx in range(-2, 3) for dy in range(-2, 3)} & points
            points -= near
            piece.extend(near)
        left = min(x for x, _ in piece)
        right = max(x for x, _ in piece) + 1
        top = min(y for _, y in piece)
        bottom = max(y for _, y in piece) + 1
        stats.append((len(piece), left, top, right, bottom))
    return sorted(stats)


def _vectorized_pieces(mask: np.ndarray) -> list[tuple[int, int, int, int, int]]:
    rows, cols = np.nonzero(mask)
    counts, lefts, tops, rights, bottoms = _pieces(rows, cols, mask.shape[1])
    return sorted(
        zip(
            counts.tolist(),
            lefts.tolist(),
            tops.tolist(),
            rights.tolist(),
            bottoms.tolist(),
            strict=True,
        )
    )


def test_pieces_matches_reference_bfs_on_edge_cases() -> None:
    # 0 pixels
    assert _vectorized_pieces(np.zeros((10, 10), dtype=bool)) == []

    # 1 pixel at top-left and bottom-right corners
    single_tl = np.zeros((10, 10), dtype=bool)
    single_tl[0, 0] = True
    assert _vectorized_pieces(single_tl) == [(1, 0, 0, 1, 1)]

    single_br = np.zeros((10, 10), dtype=bool)
    single_br[9, 9] = True
    assert _vectorized_pieces(single_br) == [(1, 9, 9, 10, 10)]

    # Exact Chebyshev distance <= 2 vs == 3 boundaries (horizontal, vertical, diagonal)
    for coords, expected_groups in [
        ([(4, 4), (4, 6)], 1),  # horizontal gap of 1 px (dx=2) connects
        ([(4, 4), (4, 7)], 2),  # horizontal gap of 2 px (dx=3) stays separate
        ([(4, 4), (6, 4)], 1),  # vertical gap of 1 px (dy=2) connects
        ([(4, 4), (7, 4)], 2),  # vertical gap of 2 px (dy=3) stays separate
        ([(4, 4), (6, 6)], 1),  # diagonal radius=2 (dx=2, dy=2) connects
        ([(4, 6), (6, 4)], 1),  # anti-diagonal radius=2 (dx=-2, dy=2) connects
        ([(4, 4), (6, 7)], 2),  # (dx=3, dy=2) stays separate
        ([(4, 4), (7, 6)], 2),  # (dx=2, dy=3) stays separate
    ]:
        mask = np.zeros((12, 12), dtype=bool)
        for r, c in coords:
            mask[r, c] = True
        got = _vectorized_pieces(mask)
        assert len(got) == expected_groups
        assert got == _reference_pieces(mask)

    # Opposite border pixels across consecutive rows must never wrap/alias
    border = np.zeros((6, 6), dtype=bool)
    border[0, 5] = True
    border[1, 0] = True
    border[3, 5] = True
    border[4, 0] = True
    assert _vectorized_pieces(border) == _reference_pieces(border)
    assert len(_vectorized_pieces(border)) == 4

    # Narrow 1-column and 2-column masks
    narrow1 = np.zeros((10, 1), dtype=bool)
    narrow1[[0, 2, 5, 6, 9], 0] = True
    assert _vectorized_pieces(narrow1) == _reference_pieces(narrow1)

    narrow2 = np.zeros((10, 2), dtype=bool)
    narrow2[0, 1] = True
    narrow2[2, 0] = True
    narrow2[5, 1] = True
    assert _vectorized_pieces(narrow2) == _reference_pieces(narrow2)

    # Winding S-shaped chain requiring multiple union-find compression steps
    snake = np.zeros((15, 15), dtype=bool)
    for c in range(0, 14, 2):
        snake[0, c] = True
        snake[6, c] = True
        snake[12, c] = True
    for r in range(0, 7, 2):
        snake[r, 12] = True
    for r in range(6, 13, 2):
        snake[r, 0] = True
    got_snake = _vectorized_pieces(snake)
    assert len(got_snake) == 1
    assert got_snake == _reference_pieces(snake)


def test_pieces_matches_reference_bfs_on_randomized_masks() -> None:
    rng = np.random.default_rng(12345)
    cases = [
        (5, 5, 0.25),
        (12, 1, 0.4),
        (1, 15, 0.4),
        (20, 20, 0.05),
        (20, 20, 0.15),
        (20, 20, 0.35),
        (48, 64, 0.03),
        (48, 64, 0.10),
        (48, 64, 0.25),
        (60, 80, 0.02),
    ]
    for height, width, density in cases:
        for _ in range(3):
            mask = rng.random((height, width)) < density
            assert _vectorized_pieces(mask) == _reference_pieces(mask)


def test_measure_preserves_5000_pixel_fast_path_boundary() -> None:
    # 5000 pixels (100x50 block) still filters an adjacent blinking caret
    def at_threshold(canvas: ImageDraw.ImageDraw) -> None:
        canvas.rectangle((300, 200, 300, 217), fill="black")  # 18 px caret
        canvas.rectangle((500, 300, 599, 347), fill="black")  # 100x48 = 4800 px block

    assert changed_box(shot(), shot(at_threshold)) == (500, 300, 100, 48)
    assert difference(shot(), shot(at_threshold)) == 4800 / (800 * 600)

    # 5001 pixels crosses _LARGE and takes the full-bounds fast path
    def over_threshold(canvas: ImageDraw.ImageDraw) -> None:
        canvas.rectangle((300, 200, 300, 217), fill="black")  # 18 px
        canvas.rectangle((500, 300, 599, 349), fill="black")  # 100x50 = 5000 px (total 5018 > 5000)

    assert changed_box(shot(), shot(over_threshold)) == (300, 200, 300, 150)
    assert difference(shot(), shot(over_threshold)) == 5018 / (800 * 600)
