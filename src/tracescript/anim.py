"""A tiny, zero-dependency terminal animation for the command line.

A little scribbler runs back and forth along the story timeline, between two stacks of pages,
dragging a comet trail and cheering each time it reaches an end, in tracescript's colours. It
plays when you run ``tracescript`` with no command, ``tracescript intro``, or at the start of
``tracescript write`` (so ``uvx tracescript`` greets you too).

It writes to stderr, so piping stdout stays clean, and it quietly does nothing when the output
is not a terminal, or when ``NO_COLOR``, ``TRACESCRIPT_NO_ANIM`` or ``CI`` is set. Nothing here
is imported by the library's hot paths; it costs nothing until it is called.
"""
from __future__ import annotations

import os
import shutil
import sys
import time

# tracescript's terminal palette (the same greens and amber as the Space).
GREEN = (57, 255, 106)
DIM = (34, 102, 58)
AMBER = (255, 197, 61)
ORANGE = (255, 120, 40)
INK = (210, 240, 220)
RESET = '\x1b[0m'

# The runner, three rows tall, facing each way, plus a cheer it does at either end.
RUN_RIGHT = ('(\\_/)', '(\u2022\u1d25\u2022)', 'o/ \u270e')      # o/ ✎
RUN_LEFT = ('(\\_/)', '(\u2022\u1d25\u2022)', '\u270e \\o')      # ✎ \o
CHEER = ('(\\_/)', '\\(^\u1d25^)/', ' o   o')
RUNNER_W = 7                                                      # widest runner row (the cheer)
BOOK = ('\u250c\u2500\u2510', '\u2502\u2261\u2502', '\u2514\u2500\u2518')  # ┌─┐ │≡│ └─┘
TRAIL = ('\u2726', '*', '+', '\u00b7')                           # ✦ * + ·  (newest to oldest)


def _rgb(colour) -> str:
    return '\x1b[38;2;{};{};{}m'.format(*colour)


def supported(stream=None) -> bool:
    """Whether to animate: a real terminal, and no request to stay quiet."""
    stream = stream if stream is not None else sys.stderr
    if os.environ.get('TRACESCRIPT_NO_ANIM') or os.environ.get('NO_COLOR') or os.environ.get('CI'):
        return False
    if os.environ.get('TERM', '') in ('', 'dumb'):
        return False
    try:
        return bool(stream.isatty())
    except Exception:
        return False


def _cell(grid, colour, row, col, text, width):
    """Place `text` at (row, col) in the grid of (char, colour) cells, clipped to the width."""
    for i, char in enumerate(text):
        at = col + i
        if 0 <= at < width and char != ' ':
            grid[row][at] = (char, colour)


def _grid(t: float, width: int, span_speed: float) -> list[list[tuple]]:
    """The scene at time `t` seconds, as four rows of (char, colour) cells."""
    left = 4                                             # after the left book and a gap
    right = width - 4 - RUNNER_W                         # before the right book
    span = max(1, right - left)
    phase = (t * span_speed) % 2.0                       # 0..2: out and back
    going_right = phase < 1.0
    along = phase if going_right else 2.0 - phase        # 0..1 triangle wave
    x = left + along * span
    at_end = along < 0.06 or along > 0.94                # cheering at a page stack

    rows = [[(' ', INK) for _ in range(width)] for _ in range(4)]

    # The ground: the story's timeline.
    for col in range(width):
        rows[3][col] = ('\u2500', DIM)                  # ─
    _cell(rows, DIM, 3, 1, 'past', width)
    _cell(rows, DIM, 3, width - 4, 'now', width)

    # A stack of pages at each end — what the scribbler runs between.
    for r in range(3):
        _cell(rows, GREEN, r, 0, BOOK[r], width)
        _cell(rows, GREEN, r, width - 3, BOOK[r], width)

    # The comet trail of drawn panels, streaming out behind the runner (the way it came from).
    body = int(round(x))
    start, step = (body - 1, -1) if going_right else (body + 5, 1)
    for k in range(1, 13):
        col = start + step * (k - 1)
        if not left <= col <= right + RUNNER_W:
            continue
        glyph = TRAIL[min(len(TRAIL) - 1, (k - 1) * len(TRAIL) // 12)]
        colour = AMBER if k <= 3 else (ORANGE if k <= 7 else DIM)
        _cell(rows, colour, 2, col, glyph, width)

    # The runner.
    art = CHEER if at_end else (RUN_RIGHT if going_right else RUN_LEFT)
    for r, line in enumerate(art):
        _cell(rows, GREEN if at_end else INK, r, int(round(x)), line, width)

    return rows


def _frame(t: float, width: int, span_speed: float) -> list[str]:
    """One frame at time `t` seconds, as four ready-to-print coloured rows."""
    out = []
    for row in _grid(t, width, span_speed):
        parts, pen = [], None
        for char, colour in row:
            if colour != pen:
                parts.append(_rgb(colour))
                pen = colour
            parts.append(char)
        out.append(''.join(parts) + RESET)
    return out


def play(seconds: float = 3.2, fps: int = 24, stream=None) -> None:
    """Play the animation in place, then leave the final frame. A no-op when not supported."""
    stream = stream if stream is not None else sys.stderr
    if not supported(stream):
        return
    width = max(30, min(shutil.get_terminal_size((80, 24)).columns - 1, 76))
    span_speed = 0.8                                     # timeline crossings per second
    delay = 1.0 / max(1, fps)
    stream.write('\x1b[?25l')                            # hide the cursor
    stream.write('\n' * 4)                               # reserve four rows
    try:
        for i in range(max(1, int(seconds * fps))):
            stream.write('\x1b[4F')                      # back to the top of the block
            for line in _frame(i * delay, width, span_speed):
                stream.write('\x1b[2K' + line + '\n')    # clear the row, then draw it
            stream.flush()
            time.sleep(delay)
    except (KeyboardInterrupt, OSError):
        pass
    finally:
        stream.write(RESET + '\x1b[?25h')               # restore the cursor
        stream.flush()


def banner(stream=None) -> None:
    """A one-line signature printed under the animation (or on its own when not animating)."""
    stream = stream if stream is not None else sys.stderr
    if supported(stream):
        stream.write(_rgb(GREEN) + 'tracescript' + _rgb(INK) + ' \u2014 chronological, non-linear comic & manga scripts' +
                     RESET + '\n')
    else:
        stream.write('tracescript - chronological, non-linear comic & manga scripts\n')
    stream.flush()


def splash(seconds: float = 1.3, stream=None) -> None:
    """A short play used at the start of a run."""
    play(seconds=seconds, stream=stream)
