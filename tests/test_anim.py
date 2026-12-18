"""The terminal intro animation: it renders frames, and stays silent when it should."""
import io

from tracescript import anim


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
    grid = anim._grid(0.4, 56, 0.8)
    assert len(grid) == 4 and all(len(row) == 56 for row in grid)
    char, colour = grid[0][0]
    assert isinstance(char, str) and len(char) == 1
    assert isinstance(colour, tuple) and len(colour) == 3


def test_frame_rows_are_coloured_and_reset():
    rows = anim._frame(0.4, 56, 0.8)
    assert len(rows) == 4
    assert all(row.endswith(anim.RESET) for row in rows)
    assert '\x1b[38;2;' in rows[0]                            # at least one truecolour run


def test_runner_and_books_appear_across_the_run():
    """Over a full out-and-back, the runner shows both faces and the page stacks are always there."""
    seen = set()
    for i in range(60):
        rows = [r for r in anim._frame(i * 0.05, 56, 0.8)]
        joined = '\n'.join(rows)
        if '\u1d25' in joined:                               # the ᴥ mouth, running or cheering
            seen.add('runner')
        if '\u250c' in joined and '\u2518' in joined:        # both page stacks (┌ and ┘)
            seen.add('books')
    assert seen == {'runner', 'books'}


def test_play_is_silent_without_a_terminal():
    out = io.StringIO()
    anim.play(seconds=0.1, stream=out)                       # not a tty -> no-op
    assert out.getvalue() == ''


def test_banner_plain_without_a_terminal():
    out = io.StringIO()
    anim.banner(stream=out)
    assert 'tracescript' in out.getvalue() and '\x1b[' not in out.getvalue()
