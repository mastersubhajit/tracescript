"""A tiny, zero-dependency terminal animation for the command line.

A little robot runs across the terminal and builds the tracescript logo in its wake: the wordmark is
typed out letter by letter under the robot's build beam, in tracescript's colours, with a blinking
cursor just like the logo. It mirrors the animated logo in the README (docs/intro.svg).

It plays when you run ``tracescript`` with no command, ``tracescript intro``, or at the start of
``tracescript write`` (so ``uvx tracescript`` greets you too). It writes to stderr, so piping stdout
stays clean, and does nothing when the output is not a terminal, or when ``NO_COLOR``,
``TRACESCRIPT_NO_ANIM`` or ``CI`` is set. Nothing here is imported by the library's hot paths.
"""
from __future__ import annotations

import os
import shutil
import sys
import time

# tracescript's terminal palette (the same greens and amber as the logo).
GREEN = (57, 255, 106)
DIM = (34, 102, 58)
AMBER = (255, 197, 61)
INK = (210, 240, 220)
RESET = '\x1b[0m'

WORD = 'tracescript'
WORDSTART = 2                                            # column where the wordmark begins
END = WORDSTART + len(WORD)                              # column just past the last letter
ROWS = 5                                                 # robot (3) + wordmark + baseline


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


def _grid(t: float, width: int, rate: float) -> list[list[tuple]]:
    """The scene at time `t` seconds, as five rows of (char, colour) cells. `rate` is columns/second."""
    rows = [[(' ', INK) for _ in range(width)] for _ in range(ROWS)]
    x = max(2.0, min(float(END + 1), t * rate))          # the robot's centre column; parks at the word's end
    here = int(round(x))
    done = here >= END
    revealed = max(0, min(len(WORD), here - WORDSTART))   # letters already written (left of the beam)

    for col in range(width):                             # the baseline
        rows[4][col] = ('\u2500', DIM)                   # ─

    for i in range(revealed):                            # the wordmark, built so far
        fresh = i == revealed - 1 and not done
        _cell(rows, AMBER if fresh else GREEN, 3, WORDSTART + i, WORD[i], width)

    cursor = END if done else min(END, here)             # a block cursor, like the logo's
    if (not done) or int(t * 2) % 2 == 0:
        _cell(rows, AMBER, 3, cursor, '\u2588', width)   # █

    left = here - 2                                       # robot is 5 wide, beam at its centre
    eyes = '^\u203f^' if done else '\u2022\u203f\u2022'   # [^‿^] when finished, else [•‿•]
    _cell(rows, GREEN, 0, left, '  \u2577  ', width)      # antenna  ╷
    _cell(rows, GREEN, 1, left, '[' + eyes + ']', width)  # head
    _cell(rows, AMBER, 1, left + 1, eyes[0], width)       # left eye
    _cell(rows, AMBER, 1, left + 3, eyes[2], width)       # right eye
    _cell(rows, AMBER, 2, left + 2, '\u257d', width)      # the build nozzle  ╽
    if int(t * 3) % 2 == 0:
        _cell(rows, AMBER, 0, left + 2, '\u2577', width)  # the antenna tip blinks

    return rows


def _frame(t: float, width: int, rate: float) -> list[str]:
    """One frame at time `t` seconds, as ready-to-print coloured rows."""
    out = []
    for row in _grid(t, width, rate):
        parts, pen = [], None
        for char, colour in row:
            if colour != pen:
                parts.append(_rgb(colour))
                pen = colour
            parts.append(char)
        out.append(''.join(parts) + RESET)
    return out


def play(seconds: float = 2.6, fps: int = 24, stream=None) -> None:
    """Play the animation in place, then leave the finished logo. A no-op when not supported."""
    stream = stream if stream is not None else sys.stderr
    if not supported(stream):
        return
    avail = shutil.get_terminal_size((80, 24)).columns - 1
    if avail < END + 6:                                  # too narrow to draw in place -> skip
        return
    width = min(avail, 46)
    rate = (END + 1) / max(0.3, seconds * 0.55)          # finish writing about halfway through
    delay = 1.0 / max(1, fps)
    try:
        stream.write('\x1b[?25l')                        # hide the cursor
        stream.write('\n' * ROWS)                        # reserve the rows
        for i in range(max(1, int(seconds * fps))):
            stream.write(f'\x1b[{ROWS}F')                # back to the top of the block
            for line in _frame(i * delay, width, rate):
                stream.write('\x1b[2K' + line + '\n')    # clear the row, then draw it
            stream.flush()
            time.sleep(delay)
    except OSError:                                      # e.g. a closed pipe; let Ctrl-C through
        pass
    finally:
        try:
            stream.write(RESET + '\x1b[?25h')            # restore the cursor
            stream.flush()
        except OSError:
            pass


def banner(stream=None) -> None:
    """A one-line signature printed under the animation (or on its own when not animating)."""
    stream = stream if stream is not None else sys.stderr
    if supported(stream):
        stream.write(_rgb(GREEN) + 'tracescript' + _rgb(INK) + ' \u2014 chronological, non-linear comic & manga scripts' +
                     RESET + '\n')
    else:
        stream.write('tracescript - chronological, non-linear comic & manga scripts\n')
    stream.flush()


def splash(seconds: float = 1.6, stream=None) -> None:
    """A short play used at the start of a run."""
    play(seconds=seconds, stream=stream)
