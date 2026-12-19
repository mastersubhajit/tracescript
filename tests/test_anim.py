"""The terminal intro animation: a robot builds the wordmark, and it stays silent when it should."""
import io
import re
import types

import pytest

from tracescript import anim

PLAIN = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]')


def _plain(rows):
    return [PLAIN.sub('', r) for r in rows]


class _FakeTTY(io.StringIO):
    def isatty(self):
        return True


def test_not_supported_without_a_terminal():
    assert anim.supported(io.StringIO()) is False            # a plain pipe


def test_not_supported_when_asked_to_be_quiet(monkeypatch):
    monkeypatch.setenv('TERM', 'xterm-256color')
    monkeypatch.setenv('NO_COLOR', '1')
    assert anim.supported(_FakeTTY()) is False
    monkeypatch.delenv('NO_COLOR')
    monkeypatch.setenv('TRACESCRIPT_NO_ANIM', '1')
    assert anim.supported(_FakeTTY()) is False


def test_supported_on_a_colour_terminal(monkeypatch):
    for var in ('NO_COLOR', 'TRACESCRIPT_NO_ANIM', 'CI'):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv('TERM', 'xterm-256color')
    assert anim.supported(_FakeTTY()) is True


def test_grid_shape_and_cells():
    grid = anim._grid(1.0, 46, 8.0)
    assert len(grid) == anim.ROWS and all(len(row) == 46 for row in grid)
    char, colour = grid[1][0]
    assert isinstance(char, str) and len(char) == 1
    assert isinstance(colour, tuple) and len(colour) == 3


def test_frame_rows_are_coloured_and_reset():
    rows = anim._frame(1.0, 46, 8.0)
    assert len(rows) == anim.ROWS
    assert all(row.endswith(anim.RESET) for row in rows)
    assert '\x1b[38;2;' in rows[1]                            # at least one truecolour run


def test_wordmark_builds_up_then_completes():
    rate = 8.0
    early = ''.join(_plain(anim._frame(0.2, 46, rate)))
    late = ''.join(_plain(anim._frame(5.0, 46, rate)))        # well past the end: parked
    assert anim.WORD not in early                             # not written yet
    assert anim.WORD in late                                  # fully built
    # the wordmark row grows over time
    def letters(t):
        row = _plain(anim._frame(t, 46, rate))[3].replace('\u2588', '').strip()
        return len(row)
    assert letters(0.4) < letters(1.0) <= len(anim.WORD)


def test_robot_is_present_and_cheers_when_done():
    running = ''.join(_plain(anim._frame(0.5, 46, 8.0)))
    done = ''.join(_plain(anim._frame(6.0, 46, 8.0)))
    assert '\u257d' in running and '\u257d' in done           # the build nozzle ╽ is always there
    assert '\u2022\u203f\u2022' in running                    # [•‿•] while working
    assert '^\u203f^' in done                                 # [^‿^] once finished


def test_play_is_silent_without_a_terminal():
    out = io.StringIO()
    anim.play(seconds=0.1, stream=out)                       # not a tty -> no-op
    assert out.getvalue() == ''


def _colour_env(monkeypatch):
    for var in ('NO_COLOR', 'TRACESCRIPT_NO_ANIM', 'CI'):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv('TERM', 'xterm-256color')


def test_play_skips_a_terminal_too_narrow_to_fit(monkeypatch):
    _colour_env(monkeypatch)
    monkeypatch.setattr(anim.shutil, 'get_terminal_size',
                        lambda *a: types.SimpleNamespace(columns=anim.END + 2, lines=24))
    out = _FakeTTY()
    anim.play(seconds=0.1, stream=out)
    assert out.getvalue() == ''                              # nothing drawn, cursor never hidden


def test_play_lets_ctrl_c_through_but_restores_the_cursor(monkeypatch):
    _colour_env(monkeypatch)

    class _InterruptingTTY(_FakeTTY):
        _n = 0
        def write(self, s):
            self._n += 1
            if self._n == 4:                                 # part way through the first frame
                raise KeyboardInterrupt
            return super().write(s)

    out = _InterruptingTTY()
    with pytest.raises(KeyboardInterrupt):
        anim.play(seconds=0.5, stream=out)
    assert '\x1b[?25h' in out.getvalue()                     # the finally block restored the cursor


def test_banner_plain_without_a_terminal():
    out = io.StringIO()
    anim.banner(stream=out)
    assert 'tracescript' in out.getvalue() and '\x1b[' not in out.getvalue()
