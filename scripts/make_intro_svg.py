"""Render the README intro animation to a self-contained animated SVG (docs/intro.svg).

A little robot glides across the tracescript panel from left to right and *builds the logo* in its
wake: the "tracescript" wordmark is wiped into view under the robot's build beam, and the taglines
fade in once it finishes. It reuses the real paths from docs/logo.svg, so the built logo is exactly
the one on GitHub. The motion uses SMIL, which animates on GitHub and in browsers; where animation
is unavailable the final frame (the full logo) shows.

Usage: python scripts/make_intro_svg.py [out.svg]
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GREEN = '#39ff6a'
AMBER = '#ffc53d'
PANEL = '#06140b'

DUR = '4.8s'                                             # one loop
SWEEP = 0.70                                             # fraction of the loop spent crossing
HOLD_TAG = 0.82                                          # when the taglines have fully faded in
LEFT, RIGHT = 60, 742                                    # x the robot travels between (inside the panel)


def _attr(element: str, name: str) -> str:
    m = re.search(rf'{name}="([^"]*)"', element)
    return m.group(1) if m else ''


def robot() -> str:
    """A small build-bot, drawn around a nozzle at local (0, 150): head up top, beam reaching down."""
    return (
        '<g>'
        # build beam from the nozzle down through the wordmark (kept inside the panel)
        f'<rect x="-2" y="150" width="4" height="40" fill="{AMBER}" opacity="0.28"/>'
        f'<rect x="-0.8" y="150" width="1.6" height="40" fill="{AMBER}" opacity="0.65"/>'
        # antenna
        f'<line x1="0" y1="86" x2="0" y2="100" stroke="{GREEN}" stroke-width="2"/>'
        f'<circle cx="0" cy="84" r="3.5" fill="{GREEN}"><animate attributeName="opacity" '
        'values="1;0.3;1" dur="0.9s" repeatCount="indefinite"/></circle>'
        # head
        f'<rect x="-22" y="100" width="44" height="40" rx="9" fill="{PANEL}" stroke="{GREEN}" stroke-width="2.5"/>'
        f'<rect x="-15" y="110" width="30" height="13" rx="4" fill="{AMBER}"/>'          # visor
        f'<rect x="-9" y="112" width="6" height="9" rx="2" fill="{PANEL}"/>'            # eye
        f'<rect x="3" y="112" width="6" height="9" rx="2" fill="{PANEL}"/>'             # eye
        # little feet / wheels
        f'<circle cx="-12" cy="142" r="4" fill="none" stroke="{GREEN}" stroke-width="2"/>'
        f'<circle cx="12" cy="142" r="4" fill="none" stroke="{GREEN}" stroke-width="2"/>'
        # nozzle pointing down to what it is drawing
        f'<path d="M-7 140 L7 140 L0 152 Z" fill="{AMBER}"/>'
        f'<circle cx="0" cy="154" r="3.5" fill="{AMBER}"><animate attributeName="r" values="3.5;5.5;3.5" '
        'dur="0.5s" repeatCount="indefinite"/></circle>'
        # travel across, in step with the reveal, then park at the end
        f'<animateTransform attributeName="transform" type="translate" '
        f'values="{LEFT} 0;{RIGHT} 0;{RIGHT} 0" keyTimes="0;{SWEEP};1" dur="{DUR}" '
        'calcMode="spline" keySplines="0.45 0 0.2 1;0 0 1 1" repeatCount="indefinite"/>'
        '</g>')


def build() -> str:
    logo = (ROOT / 'docs' / 'logo.svg').read_text(encoding='utf-8')
    view = _attr(logo, 'viewBox') or '0 0 760 200'
    w, h = view.split()[2], view.split()[3]
    rects = re.findall(r'<rect[^>]*/>', logo)
    paths = re.findall(r'<path[^>]*/>', logo)
    frame = ''.join(rects[:2])                           # black background + bordered panel
    wordmark = ''.join(p for p in paths if _attr(p, 'fill') in ('#0a5c22', GREEN))   # letters + shadow
    taglines = ''.join(p for p in paths if _attr(p, 'fill') not in ('#0a5c22', GREEN))

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view}" width="{w}" height="{h}" '
        'role="img" aria-label="A robot builds the tracescript logo">\n'
        f'<title>tracescript</title>\n'
        '<defs><clipPath id="wipe">'
        f'<rect x="6" y="6" height="188" width="{RIGHT}">'
        f'<animate attributeName="width" values="0;{RIGHT};{RIGHT}" keyTimes="0;{SWEEP};1" '
        f'dur="{DUR}" calcMode="spline" keySplines="0.45 0 0.2 1;0 0 1 1" repeatCount="indefinite"/>'
        '</rect></clipPath></defs>\n'
        f'{frame}\n'
        f'<g clip-path="url(#wipe)">{wordmark}</g>\n'
        f'<g opacity="0"><animate attributeName="opacity" values="0;0;1;1" '
        f'keyTimes="0;{SWEEP};{HOLD_TAG};1" dur="{DUR}" repeatCount="indefinite"/>{taglines}</g>\n'
        f'{robot()}\n'
        '</svg>\n')


if __name__ == '__main__':
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'docs' / 'intro.svg'
    out.write_text(build(), encoding='utf-8')
    print(f'wrote {out} ({out.stat().st_size:,} bytes)')
