"""Thumbnail pages of a script as SVG (what manga artists call the name): the panel layout, the reading order, each balloon
in its own shape, sound effects, and the art direction written where the drawing goes. No artwork is generated."""
from __future__ import annotations

import math
from pathlib import Path
from xml.sax.saxutils import escape

from tracescript import scriptwriter as sw

WIDTH, HEIGHT, MARGIN, GUTTER = 840, 1188, 30, 12
_FONT = 'font-family="Helvetica, Arial, sans-serif"'


def _wrap(text: str, width: float, size: int) -> list[str]:
    """Lines that fit `width`, by words; scripts without spaces are cut by characters."""
    limit = max(4, int(width / (size * 0.56)))
    lines, line = [], ''
    for word in str(text).split():
        while len(word) > limit:
            if line:
                lines.append(line)
                line = ''
            lines.append(word[:limit])
            word = word[limit:]
        if line and len(line) + 1 + len(word) > limit:
            lines.append(line)
            line = word
        else:
            line = f'{line} {word}'.strip()
    return lines + [line] if line else lines


def _text(lines: list[str], x: float, y: float, size: int, extra: str = '') -> str:
    return ''.join(f'<text x="{x:.1f}" y="{y + i * size * 1.2:.1f}" font-size="{size}" {_FONT} {extra}>{escape(line)}</text>'
                   for i, line in enumerate(lines))


def _spikes(cx: float, cy: float, rx: float, ry: float, count: int = 18) -> str:
    points = []
    for i in range(count * 2):
        angle, reach = math.pi * i / count, 1.0 if i % 2 == 0 else 1.3
        points.append(f'{cx + rx * reach * math.cos(angle):.1f},{cy + ry * reach * math.sin(angle):.1f}')
    return f'<polygon points="{" ".join(points)}" fill="#fff" stroke="#111" stroke-width="1.6"/>'


def _balloon(line: dict, cx: float, cy: float, width: float, height: float) -> str:
    kind, rx, ry = line['kind'], width / 2, height / 2
    box = f'x="{cx - rx:.1f}" y="{cy - ry:.1f}" width="{width:.1f}" height="{height:.1f}"'
    oval = f'cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="#fff" stroke="#111"'
    tail = f'<path d="M{cx - 8:.1f} {cy + ry - 3:.1f} L{cx:.1f} {cy + ry + 16:.1f} L{cx + 8:.1f} {cy + ry - 3:.1f}" fill="#fff" stroke="#111"/>'
    if kind == 'caption':
        return f'<rect {box} fill="#fff8d6" stroke="#111" stroke-width="1.4"/>'
    if kind == 'offpanel':
        return f'<rect {box} rx="14" fill="#fff" stroke="#111"/>'
    if kind == 'shout':
        return _spikes(cx, cy, rx * .8, ry * .86)
    if kind == 'electronic':
        return _spikes(cx, cy, rx * .78, ry * .82, 30) + tail
    if kind == 'whisper':
        return tail + f'<ellipse {oval} stroke-dasharray="5 4"/>'
    if kind == 'thought':
        bubbles = ''.join(f'<circle cx="{cx + 6 * i:.1f}" cy="{cy + ry + 6 + 9 * i:.1f}" r="{6 - 2 * i}" fill="#fff" stroke="#111"/>' for i in range(3))
        return f'<rect {box} rx="{ry:.1f}" fill="#fff" stroke="#111"/>' + bubbles
    if kind == 'weak':
        points = [(cx + rx * (1 + .06 * math.sin(a * 9)) * math.cos(a), cy + ry * (1 + .06 * math.sin(a * 9)) * math.sin(a))
                  for a in (2 * math.pi * i / 90 for i in range(90))]
        return tail + f'<polygon points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in points)}" fill="#fff" stroke="#555"/>'
    return tail + f'<ellipse {oval} stroke-width="1.4"/>'


def _panel(panel: dict, box: tuple, number: int, rtl: bool) -> str:
    x, y, w, h = box
    time = panel.get('time', panel.get('when', 'now')).split('_')[0]
    dash = {'past': ' stroke-dasharray="2 5"', 'dream': ' stroke-dasharray="10 6"'}.get(time, '')
    out = [f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="#fff" stroke="#111" stroke-width="{5 if time == "future" else 2.5}"{dash}/>',
           f'<clipPath id="c{number}-{int(x)}-{int(y)}"><rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}"/></clipPath>',
           f'<g clip-path="url(#c{number}-{int(x)}-{int(y)})">']
    head = ' · '.join(filter(None, (str(number), panel['shot'].replace('_', ' '), panel.get('camera', '').replace('_', ' '),
                                    None if time == 'now' else time.upper())))
    out.append(_text([head], x + 8, y + 15, 11, 'fill="#c2410c" font-weight="bold"'))
    lines, gap = panel['dialogue'], 8
    lettering = [x_ for x_ in lines if x_['kind'] != 'sfx']
    cursor = y + 24
    bw = min(w * (.82 if w < 260 else .55), 300)
    for i, line in enumerate(lettering):
        said = _wrap(line['text'], bw * .74, 13)
        bh = len(said) * 16 + (24 if line['kind'] in ('caption', 'offpanel') else 40)
        side = (i % 2 == 0) == rtl                           # the first balloon sits where the reader starts
        cx = x + w - bw / 2 - 16 if side else x + bw / 2 + 16
        cx = x + w / 2 if w < bw * 1.6 else cx
        cy = cursor + bh / 2 + 4
        out.append(_balloon(line, cx, cy, bw, bh))
        out.append(_text(said, cx, cy - len(said) * 8 + 11, 13, 'text-anchor="middle" fill="#111"'))
        if line['kind'] not in ('caption',):
            out.append(_text([line['speaker']], cx, cy - bh / 2 - 2, 9, 'text-anchor="middle" fill="#666"'))
        cursor += bh + gap + (12 if line['kind'] not in ('caption', 'offpanel') else 0)
    for i, line in enumerate(x_ for x_ in lines if x_['kind'] == 'sfx'):
        size = {'impact': 40, 'sharp': 32, 'rumble': 34}.get(line.get('style'), 24)
        sx, sy = x + (w * .25 if rtl else w * .65), y + h - 16 - i * (size + 6)
        out.append(f'<text x="{sx:.1f}" y="{sy:.1f}" font-size="{size}" {_FONT} font-weight="900" font-style="italic" fill="#111" '
                   f'stroke="#fff" stroke-width="3" paint-order="stroke" transform="rotate(-9 {sx:.1f} {sy:.1f})">{escape(line["text"])}</text>')
    floor = y + h - 6 - sum({'impact': 46, 'sharp': 38, 'rumble': 40}.get(x_.get('style'), 30) for x_ in lines if x_['kind'] == 'sfx')
    art = _wrap(sw.art_prompt(panel), w - 24, 10)
    room = max(0, int((floor - max(cursor, y + 30)) / 12))
    if room and art:
        art = art[:room]
        out.append(_text(art, x + 12, floor - len(art) * 12, 10, 'fill="#888"'))
    out.append('</g>')
    return ''.join(out)


def page_svg(page: dict, medium: str, number: int = 1) -> str:
    """One page, its tiers read top to bottom and, in manga, right to left."""
    rtl = sw.MEDIA[medium].reading_direction == 'rtl'
    panels = page['panels']
    counts, weights = sw.tiers([p['size'] for p in panels], [p.get('polyptych') for p in panels])
    body, index, top = [], 0, MARGIN
    usable = HEIGHT - 2 * MARGIN - GUTTER * (len(counts) - 1)
    for count, weight in zip(counts, weights):
        height = usable * weight / sum(weights)
        width = (WIDTH - 2 * MARGIN - GUTTER * (count - 1)) / count
        for column in range(count):
            place = count - 1 - column if rtl else column
            body.append(_panel(panels[index], (MARGIN + place * (width + GUTTER), top, width, height), index + 1, rtl))
            index += 1
        top += height + GUTTER
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" width="{WIDTH}" height="{HEIGHT}">'
            f'<rect width="{WIDTH}" height="{HEIGHT}" fill="#fafafa"/>{"".join(body)}'
            + _text([f'{number}  ·  read {"right to left" if rtl else "left to right"}'], WIDTH / 2, HEIGHT - 10, 11, 'text-anchor="middle" fill="#888"')
            + '</svg>')


def save_pages(script: dict, folder) -> list[Path]:
    """page_1.svg, page_2.svg, ... of a script."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for n, page in enumerate(script['pages'], 1):
        paths.append(folder / f'page_{n}.svg')
        paths[-1].write_text(page_svg(page, script['medium'], n), encoding='utf-8')
    return paths
