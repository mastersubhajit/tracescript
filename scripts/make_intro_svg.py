"""Render tracescript's terminal intro animation to a self-contained animated SVG (docs/intro.svg).

The SVG shows the same scene as `tracescript intro`, so the README can show it off. It uses the
grid from tracescript.anim, groups each row into coloured runs, and plays the frames with a CSS
step animation (one group per frame, revealed in turn), which animates on GitHub and in browsers.

Usage: python scripts/make_intro_svg.py [out.svg]
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from tracescript import anim                                     # noqa: E402

COLS = 58
FRAMES = 40
FPS = 14
CW = 9.6                                                         # monospace character advance, px
LINE = 22
PAD_X = 16
PAD_TOP = 40                                                    # room for the title bar
PAD_BOTTOM = 14
FONT = "ui-monospace, 'DejaVu Sans Mono', 'Courier Prime', 'Courier New', monospace"
BG = '#020703'
BORDER = '#10301a'
GREEN = '#39ff6a'
AMBER = '#ffc53d'


def _hex(colour) -> str:
    return '#{:02x}{:02x}{:02x}'.format(*colour)


def _xml(text: str) -> str:
    return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def _runs(row):
    """Contiguous non-space cells of one colour -> (start_col, colour, text)."""
    runs, col = [], 0
    while col < len(row):
        char, colour = row[col]
        if char == ' ':
            col += 1
            continue
        start, chars = col, []
        while col < len(row) and row[col][0] != ' ' and row[col][1] == colour:
            chars.append(row[col][0])
            col += 1
        runs.append((start, colour, ''.join(chars)))
    return runs


def build() -> str:
    width = int(COLS * CW + 2 * PAD_X)
    height = int(PAD_TOP + 4 * LINE + PAD_BOTTOM)
    dur = FRAMES / FPS
    step = 100.0 / FRAMES

    groups = []
    for f in range(FRAMES):
        grid = anim._grid(f / FPS, COLS, 0.8)
        lines = []
        for r, row in enumerate(grid):
            y = PAD_TOP + r * LINE + LINE - 6
            for start, colour, text in _runs(row):
                x = PAD_X + start * CW
                lines.append(
                    f'<text x="{x:.1f}" y="{y}" fill="{_hex(colour)}" textLength="{len(text) * CW:.1f}" '
                    f'lengthAdjust="spacingAndGlyphs">{_xml(text)}</text>')
        delay = -f * dur / FRAMES
        groups.append(f'<g class="fr" style="animation-delay:{delay:.3f}s">\n' + '\n'.join(lines) + '\n</g>')

    # A keyframe that shows each group only for its 1/FRAMES slice of the loop.
    css = (
        f'.fr{{opacity:0;animation:ts {dur:.3f}s steps(1) infinite}}'
        f'@keyframes ts{{0%{{opacity:1}}{step:.4f}%{{opacity:1}}{step + 0.0001:.4f}%{{opacity:0}}'
        f'100%{{opacity:0}}}}'
        f'@media (prefers-reduced-motion: reduce){{.fr{{animation:none}}.fr:first-of-type{{opacity:1}}}}'
        f'text{{font-family:{FONT};font-size:16px;white-space:pre}}')

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="tracescript terminal animation">\n'
        f'<style>{css}</style>\n'
        f'<rect width="{width}" height="{height}" rx="8" fill="{BG}" stroke="{BORDER}"/>\n'
        f'<circle cx="18" cy="20" r="5" fill="#ff5f56"/><circle cx="36" cy="20" r="5" fill="{AMBER}"/>'
        f'<circle cx="54" cy="20" r="5" fill="{GREEN}"/>\n'
        f'<text x="{width - PAD_X}" y="25" text-anchor="end" fill="#577a62" '
        f'font-family="{FONT}" font-size="12px">tracescript</text>\n'
        + '\n'.join(groups) + '\n</svg>\n')


if __name__ == '__main__':
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / 'docs' / 'intro.svg'
    out.write_text(build(), encoding='utf-8')
    print(f'wrote {out} ({out.stat().st_size:,} bytes, {FRAMES} frames)')
