"""The picture side of a script, with no dependencies: the shot and camera words every prompt starts with, a rough shot
class from boxes, and `check_page`, which reads a drawn page back against its script.

    import tracescript
    report = tracescript.check_page(script, detections, page=1)
    report['score'], report['problems']

`detections` are boxes from any detector, in pixels or 0..1, as [x0, y0, x1, y1]:

    {'panel': [...], 'character': [...], 'balloon': [...], 'text': [...], 'face': [...]}

Each class is optional; a check whose class is missing is skipped, not failed. The detectors themselves live outside
tracescript, so this module only counts and compares.
"""
from __future__ import annotations

from tracescript.scriptwriter import CAMERA_WORDS, CAMERAS, LETTERING, MEDIA, SHOT_WORDS, SHOTS, shot_phrase

# Lines drawn inside a balloon or a caption box. sfx is drawn art; screen text sits on an object; offpanel is unboxed.
BOXED_KINDS = tuple(kind for kind, (_, shape) in LETTERING.items() if shape != 'auto' and kind != 'screen')
CLASSES = ('panel', 'character', 'balloon', 'text', 'face')
__all__ = ['SHOT_WORDS', 'CAMERA_WORDS', 'CAMERAS', 'SHOTS', 'shot_phrase', 'shot_from_boxes', 'reading_order', 'check_page']


def _area(box) -> float:
    return max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])


def _clip(box, frame):
    return [max(box[0], frame[0]), max(box[1], frame[1]), min(box[2], frame[2]), min(box[3], frame[3])]


def _overlap(box, frame) -> float:
    """The share of `box` that lies inside `frame`."""
    area = _area(box)
    return _area(_clip(box, frame)) / area if area else 0.0


def shot_from_boxes(panel_box, character_boxes, face_boxes=()) -> str | None:
    """A rough shot class from how much of the frame the biggest subject fills, or None when the boxes cannot tell.

    Framing is defined by subject size, so boxes give a usable weak label: a face filling most of the frame is an extreme
    close-up, a figure cut at the chest is a close shot, a figure filling the height a medium shot, small figures a wide
    shot, and a frame with no figure an establishing shot. The thresholds are judgement, not fitted: they are a starting
    label for a classifier trained on panels, never a measurement in their own right. 'insert' (an object close-up) has
    no box signature and is never returned."""
    frame = [float(v) for v in panel_box]
    width, height = frame[2] - frame[0], frame[3] - frame[1]
    if width <= 0 or height <= 0:
        return None
    people = [_clip(b, frame) for b in character_boxes if _overlap(b, frame) > 0.5]
    faces = [_clip(b, frame) for b in face_boxes if _overlap(b, frame) > 0.5]
    if not people and not faces:
        return 'establishing'
    face_share = max((_area(f) / (width * height) for f in faces), default=0.0)
    tallest = max(((b[3] - b[1]) / height for b in people), default=0.0)
    biggest = max((_area(b) / (width * height) for b in people), default=0.0)
    if face_share >= 0.35 or biggest >= 0.8:
        return 'extreme_close'
    if face_share >= 0.12 or biggest >= 0.45:
        return 'close'
    if tallest >= 0.55:
        return 'medium'
    if tallest >= 0.2:
        return 'wide'
    return 'establishing'


def _normalise(boxes, size):
    """Boxes as 0..1 page fractions, whether they came in pixels (with `size`) or already as fractions."""
    out = []
    for box in boxes or ():
        box = [float(v) for v in (box['box'] if isinstance(box, dict) else box)]
        if len(box) != 4:
            raise ValueError('a box is [x0, y0, x1, y1]')
        if max(box) > 1.5:
            if not size:
                raise ValueError('boxes are in pixels: pass size=(width, height)')
            box = [box[0] / size[0], box[1] / size[1], box[2] / size[0], box[3] / size[1]]
        out.append(box)
    return out


def reading_order(boxes, direction: str = 'ltr') -> list[int]:
    """Indices of panel boxes in reading order: rows from the top (a box joins a row when its vertical middle falls inside
    the row's first box), then left to right, or right to left for 'rtl'."""
    rows: list[list[int]] = []
    for i in sorted(range(len(boxes)), key=lambda i: (boxes[i][1], boxes[i][0])):
        middle = (boxes[i][1] + boxes[i][3]) / 2
        for row in rows:
            first = boxes[row[0]]
            if first[1] <= middle <= first[3]:
                row.append(i)
                break
        else:
            rows.append([i])
    sign = -1 if direction == 'rtl' else 1
    return [i for row in rows for i in sorted(row, key=lambda i: sign * (boxes[i][0] + boxes[i][2]))]


def _assign(children, panels):
    """For each panel, the children (boxes) whose largest share lies inside it; children outside every panel are dropped."""
    out = [[] for _ in panels]
    for child in children:
        shares = [_overlap(child, panel) for panel in panels]
        if shares and max(shares) > 0.5:
            out[shares.index(max(shares))].append(child)
    return out


def check_page(script: dict, detections: dict, page: int = 1, size=None, lettered: bool = False) -> dict:
    """Read a drawn page back against page `page` (from 1) of `script`.

    Checks, each skipped when its detector class is missing: the panel count; per panel in reading order, the number of
    characters drawn against the panel's cast, and faces found when the cast is not empty; the number of balloons and
    caption boxes against the boxed lines when the page is `lettered`, or no stray text at all when it is not (the
    produce path letters pages itself, so model-drawn text is a fault); and the shot each panel's boxes suggest against
    the shot the script asked for. Returns {'ok', 'score' (share of checks passed), 'checks', 'problems', 'panels'}."""
    pages = script.get('pages') or []
    if not 1 <= page <= len(pages):
        raise ValueError(f'page must be 1 to {len(pages)}')
    unknown = set(detections) - set(CLASSES)
    if unknown:
        raise ValueError(f'unknown detection classes {sorted(unknown)}; known: {list(CLASSES)}')
    wanted = pages[page - 1]['panels']
    direction = MEDIA[script['medium']].reading_direction if script.get('medium') in MEDIA else 'ltr'
    found = {name: _normalise(detections.get(name), size) for name in CLASSES if name in detections}
    checks: list[dict] = []

    def check(name, panel, expected, got, passed=None):
        checks.append({'check': name, 'panel': panel, 'expected': expected, 'found': got,
                       'ok': expected == got if passed is None else passed})

    panels = found.get('panel')
    if panels is not None:
        check('panels', None, len(wanted), len(panels))
        panels = [panels[i] for i in reading_order(panels, direction)]
    else:
        panels = [[0.0, 0.0, 1.0, 1.0]] if len(wanted) == 1 else None   # one panel: the page is its frame
    per_panel = []
    if panels is not None and len(panels) == len(wanted):
        inside = {name: _assign(found[name], panels) for name in ('character', 'balloon', 'text', 'face') if name in found}
        for n, (want, frame) in enumerate(zip(wanted, panels), 1):
            cast = len(want.get('characters') or [])
            boxed = sum(line.get('kind') in BOXED_KINDS for line in want.get('dialogue') or [])
            got = {name: len(boxes[n - 1]) for name, boxes in inside.items()}
            if 'character' in got:
                check('characters', n, cast, got['character'])
            if 'face' in got and cast:
                check('faces', n, f'at least 1 of {cast}', got['face'], passed=got['face'] >= 1)
            if lettered and 'balloon' in got:
                check('balloons', n, boxed, got['balloon'])
            if not lettered and 'text' in got:
                check('stray_text', n, 0, got['text'])
            if 'character' in inside:
                guess = shot_from_boxes(frame, inside['character'][n - 1], inside.get('face', [[]] * len(panels))[n - 1])
                if guess and want.get('shot') in SHOTS and want['shot'] != 'insert':
                    near = abs(SHOTS.index(guess) - SHOTS.index(want['shot'])) <= 1
                    check('shot', n, want['shot'], guess, passed=near)
            per_panel.append({'panel': n, 'box': frame, 'shot': want.get('shot'), **{f'{k}s': v for k, v in got.items()}})
    passed = sum(c['ok'] for c in checks)
    problems = [f"{'page' if c['panel'] is None else 'panel ' + str(c['panel'])}: {c['check']} expected {c['expected']}, found {c['found']}"
                for c in checks if not c['ok']]
    if panels is None or len(panels) != len(wanted):
        problems.append('panel boxes do not match the script, so per-panel checks were skipped')
    return {'ok': not problems, 'score': passed / len(checks) if checks else 0.0, 'checks': checks,
            'problems': problems, 'panels': per_panel}
