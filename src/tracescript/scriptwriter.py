"""Chronological, non-linear story script writing: a user's text becomes a comic or manga script, one page at a time, in any
story-time order, with every panel placed in time against an earlier one.

Information extraction (e.g. LangExtract) maps a document to records grounded in it. This goes the other way: a short
brief becomes a longer script. Grounding is kept in that direction too. Code decides what it can: it cuts the brief into
anchors, gives each page its anchors and its order of story times, packs the panels into tiers, picks balloons and
flashback borders, derives the relation between panels and checks every claim the model makes. The model writes the beats,
the pictures and the lettering, and declares each line `verbatim`, `adapted` or `invented`.

What code cannot check: that an `adapted` line or a panel really means what its anchor says, that a flashback explains
anything, or that a line does not say one of the user's quotes again in other words. That needs people or a separate judge.

`generator` is any callable taking {'system', 'user', 'schema', 'attempt'} and returning JSON text, as in story_direction.
It may ignore the schema. One that samples with a fixed seed should add `attempt` to it, or a retry repeats itself.
Nothing here contacts a service.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

FLOW = 'pictures_first'      # how a page is written unless write_script is told otherwise
SOURCE_TYPES = ('verbatim', 'adapted', 'invented')
# The script's kind of line -> (the renderer's kind, balloon shape). Code chooses the balloon, so the convention always holds.
LETTERING = {'speech': ('speech', 'oval'), 'shout': ('speech', 'burst'), 'whisper': ('speech', 'whisper'),
             'weak': ('speech', 'cloud'), 'electronic': ('speech', 'rectangle'), 'offpanel': ('unboxed', 'auto'),
             'thought': ('thought', 'cloud'), 'caption': ('caption', 'rectangle'), 'sfx': ('sfx', 'auto'),
             'screen': ('unboxed', 'rectangle')}
KINDS = tuple(LETTERING)
VOICED = ('speech', 'shout', 'whisper', 'weak', 'electronic', 'thought')     # said by someone drawn in the panel
BALLOON_HELP = ('speech = normal balloon; shout = spiked burst; whisper = dashed; weak = wavy, faint or crying; electronic = jagged box, '
                'phone or radio; offpanel = the speaker is not in the picture; thought = cloud; caption = narration box; '
                'screen = text shown on a phone, sign or letter; sfx = a drawn sound word')
# What an artist needs for a panel besides its action. All are drawing directions: an unknown value becomes the first one.
CAMERAS = ('eye_level', 'high_angle', 'low_angle', 'birds_eye', 'worms_eye', 'over_shoulder', 'point_of_view', 'tilted')
TRANSITIONS = ('action', 'moment', 'subject', 'scene', 'aspect', 'non_sequitur')    # McCloud's panel-to-panel transitions
TIMES_OF_DAY = ('unspecified', 'dawn', 'morning', 'noon', 'afternoon', 'evening', 'night')
EFFECTS = ('speed_lines', 'focus_lines', 'impact_frame', 'screentone_shadow', 'silhouette', 'motion_blur', 'sweat_drop',
           'anger_mark', 'sparkle', 'rain', 'snow', 'white_out')
SFX_STYLES = ('soft', 'sharp', 'impact', 'rumble', 'ambient', 'electronic')
SHOTS = ('establishing', 'wide', 'medium', 'close', 'extreme_close', 'insert')
# The words a prompt opens with ("close shot, low angle"): one vocabulary for every prompt and caption.
SHOT_WORDS = {shot: f'{shot.replace("_", " ")} shot' for shot in SHOTS}
CAMERA_WORDS = {camera: camera.replace('_', ' ') for camera in CAMERAS}
SIZES = {'small': (2, 1.0), 'medium': (3, 1.3), 'large': (6, 2.0)}      # (share of a tier out of 6, tier height weight)
SAME_MOMENT = 'same_moment'     # the instant of the panel before, from another view
# A panel's story time is a label: now, past, past_2, ..., future, meanwhile, dream, loop_2, loop_3, ...
TIME_KINDS = ('past', 'now', 'meanwhile', 'future', 'dream', 'loop')
STRUCTURES = ('auto', 'linear', 'flashback', 'cold_open', 'crosscut', 'dream', 'time_loop')
BORDERS = {'past': 'dotted', 'future': 'double', 'dream': 'dashed'}
# A page's pacing -> (fewest, most) panels; None is the medium's maximum. The outline picks one per page, from the story.
PACES = {'splash': (1, 1), 'calm': (2, 3), 'steady': (3, 5), 'rush': (5, None), 'polyptych': (3, None)}
PACE_HELP = ('splash = one big moment fills the page; calm = 2-3 panels, quiet or emotional; steady = 3-5 panels, ordinary scene; '
             'rush = 5 or more quick panels, action or a fast exchange; polyptych = one row split into 2-4 sub-panels of a single '
             'place or moment in which every character drawn speaks')
# Lines a panel should carry on average, per pace; many panels are silent. Missing a target never fails a script.
LINES_PER_PANEL = {'splash': 0.0, 'calm': 0.6, 'steady': 1.2, 'rush': 0.9, 'polyptych': 1.2}
RECENT_PANELS = 36      # a picture or line must not repeat one from about the last six pages; a long book may echo earlier ones
# Wording that moves a sentence out of the main story, per kind, in several languages. Matched in this order. `cues` adds more.
_TIME_CUES = {
    'loop': (r'\btime loop\b|\bloops? (?:back|again|resets?)\b|\bthe same (?:day|morning|night) (?:again|repeats|starts over)\b|'
             r'\bwakes? (?:up )?(?:again|to the same)\b|\bresets?\b',
             r'タイムループ|ループ|同じ(?:朝|日|夜)が(?:また|繰り返)|时间循环|循环|又回到同一|타임루프|bucle temporal|boucle temporelle|Zeitschleife|फिर वही दिन|আবার সেই দিন'),
    'dream': (r'\bdreams? (?:of|that|about)\b|\bdream(?:ed|t|ing)\b|\bin (?:a|her|his|their) dream\b|\bnightmare\b|\bimagin(?:es|ed|ing)\b|'
              r'\bdaydream\w*|\bfantasi[sz]\w*', r'夢|悪夢|想像|梦|噩梦|幻想|꿈|상상|sueña|soñó|imagina|rêve|cauchemar|träumt|Albtraum|sonha|सपना|सपने|কল্পনা|স্বপ্ন'),
    'past': (r'\b(?:earlier|ago|in the past|as a child|childhood|remember(?:s|ed|ing)?|memor(?:y|ies)|flashback|back when|'
             r'(?:years|months|weeks|days|hours) before|the (?:night|day|week) before)\b',
             r'年前|日前|前に|昔|かつて|思い出|回想|以前|从前|回忆|記憶|记忆|전에|예전|기억|hace \w+ (?:años|días|meses)|antes|recuerda|de niñ[oa]|'
             r'il y a \w+ (?:ans|jours|mois)|autrefois|se souvient|vor \w+ (?:Jahren|Tagen|Monaten)|früher|erinnert sich|há \w+ (?:anos|dias)|lembra|साल पहले|याद|আগে|মনে পড়'),
    'future': (r'\b(?:years from now|in the future|flash[- ]?forward|someday)\b',
               r'年後の未来|いつの日か|将来|未来|미래|en el futuro|dans le futur|in der Zukunft|no futuro|भविष्य में|ভবিষ্যতে'),
    'meanwhile': (r'\b(?:meanwhile|elsewhere|at the same time|simultaneously|across town)\b',
                  r'一方|その頃|同じ頃|与此同时|同时|另一边|한편|그 시각|mientras tanto|pendant ce temps|unterdessen|währenddessen|enquanto isso|इसी बीच|এদিকে|ইতিমধ্যে'),
}


_OPENING = re.compile(r'\s*(?:once upon a time,?\s*)?(?:once\b[^,.]*?\bago\b|(?:a )?(?:very )?long,?(?: long)?(?: time)? ago\b|(?:many|hundreds of|a hundred|a thousand|some) (?:\w+ )?years ago\b)', re.IGNORECASE)


@dataclass(frozen=True)
class Medium:
    name: str
    reading_direction: str
    color_mode: str
    max_words_per_line: int
    max_lines_per_panel: int
    max_panels_per_page: int
    voice: str
    craft: str
    captions_mark_time: bool          # whether every change of story time must open with a caption
    min_panels: int = 3               # fewer and the page is one crowded picture, not sequential art (no splash pages yet)


# The limits and craft notes are design choices to be tuned and ablated, not measured norms of either tradition.
MEDIA = {
    'manga': Medium('manga', 'rtl', 'greyscale', 18, 3, 7,
                    'Short balloons split at breaths. Silent panels, reaction shots and thought balloons carry feeling. Sound '
                    'effects are part of the art. Keep honorifics and verbal habits only if the brief uses them.',
                    'Vary size with the beat: small panels for quick reactions, one large panel for the moment that matters. '
                    'Move close to eyes and hands. Let a panel stay silent. Show a memory or an explanation as a picture instead of saying '
                    'it. End a page on something that makes the reader turn it, and end the last page quietly on the brief\'s last '
                    'event, adding nothing after it.',
                    False),
    'comic': Medium('comic', 'ltr', 'rgb', 30, 3, 6,
                    'Balloons are complete, concise and distinct to each speaker. Captions carry time, place or first-person '
                    'voice, never what the art already shows. Sound effects are bold and placed on the action.',
                    'Open a scene with an establishing shot and give each panel one clear action. Use a large panel for the '
                    'reveal. End a page on a question.',
                    True),
}

_QUOTE = re.compile(r'"([^"\n]+)"|„([^“\n]+)“|“([^”\n]+)”|「([^」\n]+)」|『([^』\n]+)』|«\s*([^»\n]+?)\s*»')
_SENTENCE = re.compile(r'[^.!?。！？।\n]+(?:[.!?。！？।]+|$)')
# Screenplay lines. The name is in capitals, so an ordinary "Note: ..." in prose is not taken for dialogue.
_SCRIPT_LINE = re.compile(r"^[ \t]*([A-Z][A-Z0-9 .'\-]{0,30}?)(?:[ \t]*\(([^)\n]*)\))?[ \t]*:[ \t]*(\S[^\n]*?)[ \t]*$", re.MULTILINE)
_HOW = {'shout': 'shout', 'shouting': 'shout', 'yelling': 'shout', 'whisper': 'whisper', 'whispering': 'whisper', 'thought': 'thought',
        'thinking': 'thought', 'weak': 'weak', 'crying': 'weak', 'phone': 'electronic', 'radio': 'electronic', 'off': 'offpanel',
        'o.s.': 'offpanel', 'off-panel': 'offpanel', 'offpanel': 'offpanel'}
_CJK = '぀-ヿ㐀-鿿豈-﫿'
_TOKEN = re.compile(f'[{_CJK}]|[^\\W{_CJK}]+')
_WRAPPERS = (('"', '"'), ('“', '”'), ('「', '」'), ('『', '』'), ("'", "'"), ('‘', '’'))


def extract_anchors(brief: str, cues: dict | None = None) -> list[dict]:
    """Quoted lines (the user's own dialogue) and the sentences around them, with exact offsets into `brief` and the story
    time each one's wording asks for. A time cue covers its own sentence only; words inside quotes are not cues."""
    anchors, spoken = [], []
    for m in _SCRIPT_LINE.finditer(brief):
        name, how, text = m.group(1).strip(), (m.group(2) or '').strip().casefold(), m.group(3)
        anchor = {'kind': 'quote', 'start': m.start(3), 'end': m.end(3), 'text': text,
                  'speaker': {'CAPTION': 'narrator', 'SFX': 'sfx'}.get(name, name.casefold())}
        hint = {'CAPTION': 'caption', 'SFX': 'sfx'}.get(name) or _HOW.get(how)
        if hint:
            anchor['kind_hint'] = hint
        anchors.append(anchor)
        spoken.append((m.start(3), m.end(3)))
    for m in _QUOTE.finditer(brief):
        g = m.lastindex
        if not any(m.start(g) < end and start < m.end(g) for start, end in spoken):
            anchors.append({'kind': 'quote', 'start': m.start(g), 'end': m.end(g), 'text': m.group(g)})
    # Sentences are found with quotes blanked out, so punctuation inside a quote never splits one.
    def blank(m):
        inner = next(x for x in m.groups() if x is not None)
        # A quote that ends in a full stop also ends the sentence when a new one (a capital, or nothing) follows it.
        after = brief[m.end():].lstrip()
        ends = inner[-1] in '.!?。！？' and (not after or not after[0].islower())
        return '_' * (len(m.group(0)) - ends) + '.' * ends
    blanked = _QUOTE.sub(blank, brief)
    for start, end in spoken:                       # a screenplay line is one sentence however it is punctuated
        blanked = blanked[:start] + '_' * (end - start) + blanked[end:]
    for m in _SENTENCE.finditer(blanked):
        start, end = m.start(), m.end()
        while start < end and brief[start].isspace(): start += 1
        while end > start and brief[end - 1].isspace(): end -= 1
        rest = blanked[start:end].replace('_', '').replace('.', '')
        if any(c.isalnum() for c in rest):
            anchors.append({'kind': 'requirement', 'start': start, 'end': end, 'text': brief[start:end]})
    anchors.sort(key=lambda a: (a['start'], a['end']))
    run, pasts, previous = 1, 0, None
    for a in anchors:
        if a['kind'] != 'requirement':
            continue
        told = _QUOTE.sub(' ', a['text'])
        opening = _OPENING.match(told) if a['start'] == next(s['start'] for s in anchors if s['kind'] == 'requirement') else None
        if opening:                                         # "Long ago there lived" places the story itself, not a memory in it
            told = told[opening.end():]
        kind = next((k for k, found in _TIME_CUES.items()
                     if any(re.search(cue, told, re.IGNORECASE) for cue in (*found, *(cues or {}).get(k, ())))), 'now')
        if kind == 'loop':                                  # the story goes on inside the new run
            run, kind = run + 1, 'now'
        if kind == 'past':                                  # sentences in a row share a past; a later flashback is its own
            pasts += previous != 'past'
            a['time'] = 'past' if pasts == 1 else f'past_{pasts}'
        elif kind == 'now':
            a['time'] = 'now' if run == 1 else f'loop_{run}'
        else:
            a['time'] = kind
        previous = kind
    for a in anchors:
        if a['kind'] == 'quote':
            a['time'] = next((s['time'] for s in anchors if s['kind'] == 'requirement' and s['start'] <= a['start'] and a['end'] <= s['end']), 'now')
    return [{'id': f'a{i}', **a} for i, a in enumerate(anchors, 1)]


def suggest_pages(anchors: list[dict]) -> int:
    """A page for about every three things the story does, when the user does not say how long it is."""
    events = sum(a['kind'] == 'requirement' for a in anchors) or len(anchors)
    return max(1, -(-events // 3))


def assign_anchors(anchors: list[dict], pages: int) -> list[list[str]]:
    """Which anchors each page delivers. Code decides this, not the model: the brief's own order, a quote staying with the
    sentence around it, and every page getting something whenever there is enough to go round."""
    units = []                                  # [where the sentence ends, ids]: what has to stay on one page
    for a in anchors:
        if a['kind'] == 'quote' and units and a['end'] <= units[-1][0]:
            units[-1][1].append(a['id'])
        else:
            units.append([a['end'] if a['kind'] == 'requirement' else -1, [a['id']]])
    plan = [[] for _ in range(pages)]
    for k, (_, ids) in enumerate(units):
        plan[k * pages // len(units)] += ids
    return plan


# A time change's caption when the model left it out: conventional lettering code can supply, and marks as added.
MARKS = {'past': 'EARLIER.', 'now': 'NOW.', 'meanwhile': 'MEANWHILE.', 'future': 'SOON.', 'dream': 'A DREAM.', 'loop': 'AGAIN.'}


def _join_parts(page: dict, times: list[str]) -> None:
    """A constrained reply has one list per time segment (part1_..., part2_...), so its order cannot be wrong. Make it one list."""
    keys = sorted((k for k in page if re.fullmatch(r'part\d+_\w+', k)), key=lambda k: int(k[4:k.index('_')]))
    if 'panels' not in page and keys:
        page['panels'] = [dict(panel, when=times[min(n, len(times) - 1)]) for n, k in enumerate(keys) for panel in page.pop(k)]


def _collapse(times: list[str]) -> list[str]:
    return [t for i, t in enumerate(times) if i == 0 or t != times[i - 1]]


def _kind(label: str) -> str:
    return label.split('_')[0]


def plan_times(anchors: list[dict], plan: list[list[str]], structure: str = 'auto') -> list[list[str]]:
    # The order of story times on each page: the brief's own wording, plus the move `structure` asks for where the brief has none.
    if structure not in STRUCTURES:
        raise ValueError(f'structure must be one of {STRUCTURES}')
    time = {a['id']: a['time'] for a in anchors}
    pages, main = [], 'now'
    for ids in plan:
        pages.append(_collapse([time[i] for i in ids]) or [main])
        main = next((t for t in reversed(pages[-1]) if _kind(t) in ('now', 'loop')), main)
    used = {_kind(t) for page in pages for t in page}
    turn = min(1, len(pages) - 1)               # the second page, where turning the page can spring the move
    lead = ['now'] if len(pages) == 1 else []
    if structure == 'linear' and used != {'now'}:
        raise ValueError('the brief asks for a time jump, a cross-cut, a dream or a loop, which structure "linear" forbids')
    if structure == 'flashback':
        if 'past' not in used:
            pages[turn] = _collapse(lead + ['past'] + pages[turn])
        if _kind(pages[-1][-1]) == 'past':
            pages[-1] = pages[-1] + [main]
    if structure == 'dream' and 'dream' not in used:
        pages[turn] = _collapse(lead + ['dream'] + pages[turn])
    if structure == 'cold_open' and pages[0][0] != 'future':
        pages[0] = ['future'] + pages[0]
    if structure == 'crosscut' and 'meanwhile' not in used:
        pages[turn] = _collapse(pages[turn] + ['meanwhile', main])
    if structure == 'time_loop' and 'loop' not in used:
        if len(pages) == 1:
            pages[0] = pages[0] + ['loop_2']
        else:
            pages[turn:] = [_collapse(['loop_2' if t == 'now' else t for t in page]) for page in pages[turn:]]
    return pages


def link_times(whens: list[str]) -> list[tuple]:
    # (relation, index of the panel it relates to) for every panel in reading order. Each panel relates to at most one earlier
    # one, so the result cannot contradict itself. Two different pasts get no relation to each other: the brief orders neither.
    # A dream is outside story time. A loop's next run is later in the order the character lives it.
    times = []
    for when in whens:
        times.append(when if when != SAME_MOMENT else times[-1] if times else 'now')
    links, last, main, literal = [], {}, None, None
    for k, (when, time) in enumerate(zip(whens, times)):
        kind = _kind(time)
        anchor = main if main is not None else literal
        if when == SAME_MOMENT and k:
            link = ('PERSPECTIVE', k - 1)
        elif kind == 'dream' or literal is None:
            link = (None, None)
        elif kind == 'meanwhile' and _kind(times[literal]) != 'meanwhile':
            link = ('CONCURRENT', literal)
        elif time in last:
            link = ('NEXT', last[time])
        elif kind == 'past':
            link = ('FLASHBACK', anchor) if _kind(times[anchor]) != 'past' else (None, None)
        elif kind == 'future':
            link = ('FLASHFORWARD', anchor)
        else:
            was = _kind(times[anchor])
            link = ({'past': 'FLASHFORWARD', 'future': 'FLASHBACK'}.get(was, 'NEXT'), anchor)
        links.append(link)
        last[time] = k
        if kind != 'dream':
            literal = k
        if kind in ('now', 'loop'):
            main = k
    return links


def _tokens(text: str) -> list[str]:
    """Words, with each Chinese or Japanese character counted on its own. Punctuation, case and spacing do not matter."""
    return _TOKEN.findall(unicodedata.normalize('NFKC', text).casefold())


def _copies(text: str, quote: str) -> bool:
    """True when `text` letters the user's quote again: the same words whatever the punctuation, or those words inside a
    longer line. Inside a longer line a very short quote is ordinary phrasing ("No."), so there it is not counted."""
    words, wanted = _tokens(text), _tokens(quote)
    if not wanted:
        return text.strip() == quote            # a quote of punctuation only
    if words == wanted:
        return True
    long_enough = len(wanted) >= (6 if re.search(f'[{_CJK}]', quote) else 3)
    return long_enough and any(words[i:i + len(wanted)] == wanted for i in range(len(words)))


def _cut_quotes(beat: str, quotes: list[str]) -> str:
    """The beat without these quotes, so a page is never told to write a line it may not letter."""
    beat = _QUOTE.sub(lambda m: '…' if any(_copies(next(g for g in m.groups() if g is not None), q) for q in quotes) else m[0], beat)
    for quote in quotes:                        # written without quotation marks
        if len(_tokens(quote)) >= 3:
            beat = re.sub(re.escape(quote.rstrip('.!?。！？…')), '…', beat, flags=re.IGNORECASE)
    return beat


def parse_reply(reply) -> dict:
    if isinstance(reply, str):
        reply = reply.strip()
        if reply.startswith('```'):
            reply = reply.split('\n', 1)[1].rsplit('```', 1)[0]
        try:
            reply = json.loads(reply)
        except ValueError:                          # words around the object are ignored
            if '{' not in reply: raise
            reply = json.loads(reply[reply.index('{'):reply.rindex('}') + 1])
    if not isinstance(reply, dict):
        raise ValueError('reply must be a JSON object')
    return reply


def panel_bounds(medium: Medium, pace: str, times: int = 1) -> tuple[int, int]:
    low, high = PACES[pace]
    high = medium.max_panels_per_page if high is None else high
    if pace == 'splash':
        return 1, 1
    return max(low, times), max(high, times)


def _group_polyptychs(panels: list[dict]) -> None:
    """Panels marked polyptych and standing together form one; a group is 2 to 4 sub-panels in one row."""
    run, group = [], 0
    for panel in [*panels, {}]:
        if panel.get('polyptych'):
            run.append(panel)
            continue
        while run:
            take, run = run[:4], run[4:]
            if len(take) > 1:
                group += 1
                for member in take:
                    member['polyptych'] = group
            else:
                take[0].pop('polyptych')
        panel.pop('polyptych', None)


def craft_gaps(page: dict, anchors: list[dict], medium: Medium, pace: str) -> list[str]:
    """Where a valid page still reads thinner than a published one. These are reasons to try again, never to fail."""
    panels = page.get('panels') or []
    lines = [x for panel in panels for x in panel.get('dialogue', [])]
    gaps = []
    wanted = math.ceil(len(panels) * LINES_PER_PANEL.get(pace, 1.0))
    if len(lines) < wanted:
        gaps.append(f'only {len(lines)} pieces of lettering on {len(panels)} panels; write at least {wanted}: questions and answers, '
                    'short reactions such as "..." or "!?", thoughts and sound words')
    voices = {x.get('speaker') for x in lines if x.get('kind') in (*VOICED, 'offpanel')}
    drawn = {c.get('id') for panel in panels for c in panel.get('characters') or []}
    if len(drawn) > 1 and len(voices) < 2:
        gaps.append('only one character speaks although several are on the page: make it a conversation')
    if medium.name == 'manga' and pace != 'splash' and len(panels) >= 3 and not any(x.get('kind') == 'sfx' for x in lines):
        gaps.append('no sound word: letter at least one movement or sound as sfx')
    told = [a['text'] for a in anchors if a['kind'] == 'requirement']
    if any(x.get('kind') == 'caption' and any(_copies(x.get('text', ''), t) for t in told) for x in lines):
        gaps.append("a narration box repeats the brief: show it in the picture and let the characters say it in their own words")
    return gaps


def talk_schema(low: int, high: int, ids: list[str], characters: list[str]) -> dict:
    string = {'type': 'string'}
    line = _object(speaker=_choice(characters), text=string, kind=_choice([k for k in KINDS if k not in ('sfx', 'caption')]),
                   source=_choice(SOURCE_TYPES if ids else ['invented']),
                   anchor={'type': ['string', 'null'], 'enum': [*ids, None]} if ids else {'type': 'null'})
    return _object(lines={'type': 'array', 'minItems': low, 'maxItems': high, 'items': line})


def _split_long(line: dict, limit: int) -> list[dict]:
    """An over-long line of the model's own becomes connected balloons, cut between sentences. A user's quote is never cut."""
    text = str(line.get('text', ''))
    if line.get('source') == 'verbatim' or len(text.split()) <= limit:
        return [line]
    parts, current = [], ''
    for sentence in (m.group().strip() for m in _SENTENCE.finditer(text)):
        if current and len(f'{current} {sentence}'.split()) > limit:
            parts.append(current)
            current = ''
        current = f'{current} {sentence}'.strip()
    return [dict(line, text=part) for part in [*parts, current] if part]


def later_words(anchors: list[dict], later: list[str], known: list[str]) -> set[str]:
    """Words that only a later page's events use. A line that says two of them is telling the story ahead of time."""
    def words(ids):
        return {w for a in anchors if a['id'] in ids for w in _tokens(a['text']) if len(w) > 3}
    return words(later) - words([a['id'] for a in anchors if a['id'] not in later]) - set(known)


def drop_repeats(page: dict, earlier: list[dict]) -> None:
    """The last resort for a page: a line of the model's own that was already said is removed and counted, not asked for again."""
    said = {tuple(_tokens(x.get('text', ''))) for panel in earlier for x in panel.get('dialogue') or []}
    removed = page.setdefault('removed', [])
    for panel in page.get('panels') or []:
        for x in list(panel.get('dialogue') or []):
            words = tuple(_tokens(x.get('text', '')))
            if x.get('source') != 'verbatim' and len(words) >= 3:
                if words in said:
                    panel['dialogue'].remove(x)
                    removed.append(x.get('text'))
                said.add(words)


def check_talk(reply: dict, anchors: list[dict], wanted: list[str], medium: Medium, low: int, characters: list[str],
               ahead: set[str] = frozenset(), before: list[dict] = ()) -> list[str]:
    """The conversation of one page, before it has panels. The same provenance rules as on the finished page."""
    lines = reply.get('lines')
    if not isinstance(lines, list) or len(lines) < low or not all(isinstance(x, dict) for x in lines):
        return [f'write at least {low} lines']
    page = {'panels': [{'description': 'x', 'dialogue': lines, 'characters': []}]}
    settle(page, anchors, wanted, characters)
    reply['lines'] = lines = page['panels'][0]['dialogue']
    said, errors = set(), []
    quotes = [a['text'] for a in anchors if a['kind'] == 'quote']
    # A model that tells the story ahead of time tends to do it again when asked, so code removes those lines instead.
    early = [x for x in lines if x.get('source') != 'verbatim' and len(ahead & set(_tokens(x.get('text', '')))) >= 2]
    if early:
        reply['dropped'] = [x.get('text') for x in early]
        reply['lines'] = lines = [x for x in lines if x not in early]
        if len(lines) < 2:
            errors.append(f'{reply["dropped"]} tell what happens on a later page: say only what this page knows')
    reply['lines'] = lines = [part for x in lines for part in _split_long(x, medium.max_words_per_line)]
    # Staging cannot change a written line, so one already said on an earlier page is removed here, not found out there.
    old = {tuple(_tokens(x.get('text', ''))) for panel in before for x in panel.get('dialogue') or []}
    again = [x for x in lines if x.get('source') != 'verbatim' and len(_tokens(x.get('text', ''))) >= 3 and tuple(_tokens(x.get('text', ''))) in old]
    if again:
        reply['lines'] = lines = [x for x in lines if x not in again]
        if len(lines) < 2:
            errors.append(f'{[x.get("text") for x in again]} was said on an earlier page: write new lines')
    for x in lines:
        words = tuple(_tokens(x.get('text', '')))
        if x.get('speaker') not in (*characters, 'narrator'): errors.append(f'unknown speaker {x.get("speaker")!r}')
        # Staging cannot change a written line, so a label the page check would refuse has to be refused here.
        if x.get('kind') not in KINDS: errors.append(f'{x.get("text")!r}: unknown kind {x.get("kind")!r}')
        if x.get('source') not in SOURCE_TYPES: errors.append(f'{x.get("text")!r}: source must be one of {SOURCE_TYPES}')
        elif x['source'] == 'invented' and x.get('anchor'): errors.append(f'{x.get("text")!r}: an invented line cannot cite an anchor')
        elif x['source'] != 'invented' and x.get('anchor') not in {a['id'] for a in anchors}:
            errors.append(f'{x.get("text")!r}: {x["source"]} needs a known anchor')
        if x.get('source') != 'verbatim' and len(str(x.get('text', '')).split()) > medium.max_words_per_line:
            errors.append(f'{x.get("text")!r} is over {medium.max_words_per_line} words: split it into two lines')
        if x.get('source') != 'verbatim' and any(_copies(x.get('text', ''), q) for q in quotes):
            errors.append(f'{x.get("text")!r} repeats a quote of the user')
        if len(words) >= 3 and words in said: errors.append(f'{x.get("text")!r} is said twice')
        said.add(words)
    needed = [a['text'] for a in anchors if a['kind'] == 'quote' and a['id'] in wanted]
    errors += [f'include the line {q!r} exactly, once' for q in needed if sum(x.get('text') == q for x in lines) != 1]
    return errors


def place_lines(page: dict, lines: list[dict], medium: Medium) -> None:
    """Put the written conversation into the panels, in order. The model says which lines go in which panel; code keeps the
    reading order and leaves none out, so staging can never lose or reorder dialogue. Sound words and captions stay as drawn."""
    panels = page.get('panels') or []
    at, chosen = 0, []
    extras = [[x for x in p.get('dialogue') or [] if x.get('kind') in ('sfx', 'caption', 'screen')] for p in panels]
    for i in range(len(lines)):
        picked = next((n for n, panel in enumerate(panels) if n >= at and i in (panel.get('lines') or [])), None)
        if picked is None:                      # not placed by the model: spread evenly, never backwards
            picked = min(len(panels) - 1, max(at, i * len(panels) // len(lines)))
        while picked < len(panels) - 1 and sum(c == picked for c in chosen) + len(extras[picked]) >= medium.max_lines_per_panel:
            picked += 1
        chosen.append(picked)
        at = picked
    for n, panel in enumerate(panels):
        panel['dialogue'] = [dict(x) for i, x in enumerate(lines) if chosen[i] == n] + [
            x for x in extras[n] if x.get('kind') != 'caption' or x.get('source') == 'verbatim' or medium.captions_mark_time]
        panel.pop('lines', None)


def check_outline(outline: dict, pages: int) -> list[str]:
    plan = outline.get('pages')
    if not isinstance(plan, list) or len(plan) != pages or not all(isinstance(p, dict) for p in plan):
        return [f'outline must have exactly {pages} pages']
    return [f'page {n} has no beat' for n, p in enumerate(plan, 1) if not str(p.get('beat', '')).strip()]


def _plain(text: str) -> str:
    """A description or beat without the "Panel 2:" a model likes to put in front."""
    return re.sub(r'^\s*(?:panel|page)\s*\d+\s*[:.\-—]\s*', '', str(text or ''), flags=re.IGNORECASE).strip()


def _unwrap(text: str) -> str:
    text = text.strip()
    for left, right in _WRAPPERS:
        if len(text) > 1 and text[0] == left and text[-1] == right:
            return text[1:-1].strip()
    return text


def settle(page: dict, anchors: list[dict], wanted: list[str] = (), characters: list[str] = ()) -> None:
    """Correct what code can decide, before anything is checked. A line whose label code changes is marked `relabelled`, so a
    study can count how often the model got its own provenance wrong: a line that is word for word one of the user's quotes
    (quotation marks around it aside) is `verbatim`, and a `verbatim` or `adapted` line that cites nothing is `invented`, the
    label that claims less. A registered character who speaks in a panel is drawn in it, once."""
    ids: dict[str, list[str]] = {}
    for a in anchors:
        if a['kind'] == 'quote':
            ids.setdefault(a['text'], []).append(a['id'])
    mine = {text: [i for i in found if i in wanted] or found[:1] for text, found in ids.items()}
    used: Counter = Counter()
    need = Counter(a['text'] for a in anchors if a['kind'] == 'quote' and a['id'] in wanted)
    page.setdefault('removed', [])
    for panel in page.get('panels', []):
        panel.setdefault('shot', 'medium')
        panel.setdefault('size', 'medium')
        panel['description'] = _plain(panel.get('description'))
        for key, allowed in (('camera', CAMERAS), ('transition', TRANSITIONS), ('time_of_day', TIMES_OF_DAY)):
            if panel.get(key) not in allowed: panel[key] = allowed[0]
        panel['effects'] = [x for x in dict.fromkeys(panel.get('effects') or []) if x in EFFECTS][:3]
        for key in ('location', 'lighting', 'mood'):
            panel[key] = str(panel.get(key) or '').strip()
        if panel['shot'] not in SHOTS: panel['shot'] = 'medium'      # drawing hints, not claims: an unknown one is not worth a rewrite
        if panel['size'] not in SIZES: panel['size'] = 'medium'
        drawn = {}
        for c in panel.get('characters') or []:
            c = {'id': c} if isinstance(c, str) else c
            drawn.setdefault(c.get('id'), c)
        lines = panel.setdefault('dialogue', [])
        for line in list(lines):
            line.setdefault('speaker', 'narrator')
            if line.get('kind') == 'sfx':
                if line.get('style') not in SFX_STYLES: line['style'] = SFX_STYLES[0]
                line['sound'] = str(line.get('sound') or '').strip()
            if line.get('kind') == 'sfx':
                sound = re.sub(r'^\s*sfx\s*[:\-]\s*', '', str(line.get('text', '')), flags=re.IGNORECASE)
                line['text'] = sound
                if len(sound.split()) > 3 and sound not in mine:    # a sentence is narration, so it is lettered as a caption
                    line.update(kind='caption', speaker='narrator', rekinded=True)
            if line.get('kind') in VOICED and line.get('speaker') == 'narrator':       # narration lettered as speech is a caption
                line.update(kind='caption', rekinded=True)
            if line.get('kind') in VOICED and line.get('speaker') in characters:
                drawn.setdefault(line['speaker'], {'id': line['speaker']})
            written = line.get('text')
            text = written if written in mine else _unwrap(str(written or ''))
            if text in mine:
                if used[text] >= need[text]:        # the user's line is lettered once, on its own page: extra copies go
                    lines.remove(line)
                    page['removed'].append(text)
                    continue
                fixed = {'text': text, 'source': 'verbatim', 'anchor': mine[text][min(used[text], len(mine[text]) - 1)]}
                used[text] += 1
                told = next(a for a in anchors if a['id'] == fixed['anchor'])
                if told.get('kind_hint'):
                    fixed['kind'] = told['kind_hint']
                if told.get('speaker') in ('narrator', 'sfx'):
                    fixed['speaker'] = 'narrator'
                elif speaker := next((c for c in characters if c.casefold() == str(told.get('speaker')).casefold()), None):
                    fixed['speaker'] = speaker
                    if fixed.get('kind', line.get('kind')) in VOICED:
                        drawn.setdefault(speaker, {'id': speaker})
            elif line.get('source') in ('verbatim', 'adapted') and not line.get('anchor'):
                fixed = {'source': 'invented', 'anchor': None}
            elif line.get('source') == 'verbatim' and not any(line.get('anchor') in found for found in ids.values()):
                fixed = {'source': 'adapted'}       # it cites a plain sentence, so none of the user's speech is being quoted
            else:
                continue
            if any(line.get(k) != v for k, v in fixed.items()):
                line.update(fixed, relabelled=True)
        panel['characters'] = list(drawn.values())


def check_page(page: dict, wanted: list[str], anchors: list[dict], medium: Medium, characters: list[str],
               times: list[str] = ('now',), before: str = 'now', earlier: list[dict] = (), splash: bool = False,
               pace: str | None = None) -> list[str]:
    """Every violation on one page. `wanted` are the anchor ids this page must deliver, `times` the story times its panels run
    through in order, `before` the story time of the last panel of the page before, `earlier` the panels already written."""
    _join_parts(page, list(times))
    panels = page.get('panels')
    if not isinstance(panels, list) or not panels:
        return ['page has no panels']
    by_id = {a['id']: a for a in anchors}
    settle(page, anchors, wanted, characters)
    splash = splash or pace == 'splash'
    _group_polyptychs(panels)
    quotes = [a['text'] for a in anchors if a['kind'] == 'quote']
    errors, delivered, lettered, shown_at = [], set(), {}, {}
    running, previous = [], before
    drawn = {tuple(_tokens(x['description'])) for x in earlier[-RECENT_PANELS:]}
    said = {tuple(_tokens(line['text'])) for x in earlier[-RECENT_PANELS:] for line in x['dialogue']}
    if splash:
        low, high = 1, 1
    elif pace:
        low, high = panel_bounds(medium, pace, len(times))
    else:
        low, high = medium.min_panels, medium.max_panels_per_page
    if not low <= len(panels) <= high:
        errors.append(f'{len(panels)} panel(s): this page takes {low if low == high else f"{low} to {high}"}'
                      + (f' ({pace or "splash"} pacing)' if pace or splash else '') + ', one moment in each')
    if pace == 'polyptych' and not any(x.get('polyptych') for x in panels):
        errors.append('this page needs a polyptych: set "polyptych": true on 2 to 4 panels in a row')
    for n, panel in enumerate(panels, 1):
        picture = tuple(_tokens(panel['description']))
        if not picture: errors.append(f'panel {n}: no description')
        elif picture in drawn: errors.append(f'panel {n}: the same picture as an earlier panel; show something new')
        drawn.add(picture)
        if panel['shot'] not in SHOTS: errors.append(f'panel {n}: shot must be one of {SHOTS}')
        if panel['size'] not in SIZES: errors.append(f'panel {n}: size must be one of {tuple(SIZES)}')
        errors += [f'panel {n}: {c.get("id")!r} is not a registered character' for c in panel['characters'] if c.get('id') not in characters]
        cited = set()
        for i in panel.get('sources') or []:
            if i not in by_id: errors.append(f'panel {n}: unknown anchor {i}')
            else: cited.add(i)
        lines = panel['dialogue']
        inside = len(panel['characters']) if panel.get('polyptych') else 0
        own = sum(not x.get('added') for x in lines)     # a time caption that code added is not the writer's excess
        if own > max(medium.max_lines_per_panel, inside + 1):
            errors.append(f'panel {n}: {own} lines, limit {medium.max_lines_per_panel}')
        if panel.get('polyptych'):
            speaking = {x.get('speaker') for x in lines if x.get('kind') in VOICED}
            errors += [f'panel {n}: in a polyptych every character drawn speaks; {c.get("id")!r} has no speech or thought'
                       for c in panel['characters'] if c.get('id') not in speaking]
            if not panel['characters']:
                errors.append(f'panel {n}: a polyptych sub-panel draws at least one speaking character')
        for line in lines:
            where = f'panel {n}: line {line.get("text", "")!r}'
            text, kind, source, anchor = str(line.get('text', '')), line.get('kind'), line.get('source'), line.get('anchor')
            if not text.strip(): errors.append(f'panel {n}: empty line')
            if kind not in KINDS: errors.append(f'{where}: unknown kind {kind!r}')
            if kind in VOICED and line.get('speaker') not in characters:
                errors.append(f'{where}: speaker is not a registered character')
            if source not in SOURCE_TYPES: errors.append(f'{where}: source must be one of {SOURCE_TYPES}')
            elif source == 'invented':
                if anchor: errors.append(f'{where}: an invented line cannot cite an anchor')
            elif anchor not in by_id:
                errors.append(f'{where}: {source} needs a known anchor')
            else:
                cited.add(anchor)
                if source == 'verbatim' and text != by_id[anchor]['text']: errors.append(f'{where}: not the exact text of {anchor}')
            if source == 'verbatim' and text in quotes:
                lettered.setdefault(text, []).append(n)
            elif again := next((q for q in quotes if _copies(text, q)), None):
                errors.append(f'{where}: repeats the user quote {again!r}, which is lettered once only, alone and word for word')
            words = tuple(_tokens(text))
            if source != 'verbatim' and len(words) >= 3:            # short cries and sound words may well recur
                if words in said: errors.append(f'{where}: already written earlier; write a new line or leave the panel silent')
                said.add(words)
            # The user's own words are never cut to fit the balloon budget.
            if source != 'verbatim' and len(text.split()) > medium.max_words_per_line:
                errors.append(f'{where}: over {medium.max_words_per_line} words')
            if kind == 'sfx' and source != 'verbatim' and len(text.split()) > 3:
                errors.append(f'{where}: a sound effect is a sound word or two (such as RUSTLE), not a sentence')
        delivered |= cited
        when = panel.get('when')
        if len(times) == 1 and _kind(str(when)) not in TIME_KINDS and when != SAME_MOMENT:
            when = times[0]                                 # the page has one story time, so nothing else can be meant
        panel['when'] = when
        if when != SAME_MOMENT:
            if _kind(str(when)) not in TIME_KINDS:
                errors.append(f'panel {n}: "when" must be one of {(*times, SAME_MOMENT)}')
                continue
            running.append(when)
            if medium.captions_mark_time and when != previous and not any(x.get('kind') == 'caption' for x in lines):
                lines.insert(0, {'speaker': 'narrator', 'text': MARKS[_kind(when)], 'kind': 'caption', 'source': 'invented',
                                 'anchor': None, 'added': True})
            previous = when
        for i in cited:
            shown_at.setdefault(i, set()).add(previous)
    shown = _collapse(running)
    returned = len(shown) == len(times) + 1 and shown[:-1] == list(times) and _kind(shown[-1]) in ('now', 'loop')   # coming back is fine
    if shown != list(times) and not returned:
        errors.append(f'the panels must run through these times in this order: {" then ".join(times)}; '
                      f'yours run {" then ".join(_collapse(running)) or "through none"}')
    need = Counter(by_id[i]['text'] for i in wanted if by_id[i]['kind'] == 'quote')
    for text, count in need.items():
        at = lettered.get(text, [])
        if len(at) != count:
            fix = f' (panels {at}): delete the extra lines' if len(at) > count else ': add a line with exactly that text'
            errors.append(f'the user quote {text!r} must be lettered {count} time(s) on this page, not {len(at)}{fix}')
    errors += [f'panel {n}: the user quote {text!r} belongs to another page; delete that line'
               for text, at in lettered.items() if text not in need for n in at]
    for i in wanted:
        anchor = by_id[i]
        if anchor['kind'] != 'quote' and i not in delivered:
            errors.append(f'anchor {i} ({anchor["text"]!r}) is not delivered: show it and put {i} in that panel\'s sources')
        elif i in shown_at and anchor.get('time', 'now') != 'now' and anchor['time'] not in shown_at[i]:
            errors.append(f'anchor {i} ({anchor["text"]!r}) happens in the "{anchor["time"]}": show it in a panel with that "when"')
    return errors


def _object(**fields) -> dict:
    return {'type': 'object', 'properties': fields, 'required': list(fields)}


def _choice(values) -> dict:
    return {'type': 'string', 'enum': list(values)}


def outline_schema(pages: int) -> dict:
    page = _object(beat={'type': 'string'}, talk={'type': 'array', 'minItems': 2, 'maxItems': 6, 'items': {'type': 'string'}},
                   pace=_choice(PACES))
    return _object(pages={'type': 'array', 'minItems': pages, 'maxItems': pages, 'items': page})


def page_schema(medium: Medium, ids: list[str], characters: list[str], times: list[str] = ('now',), splash: bool = False,
                pace: str | None = None) -> dict:
    """The shape a backend with constrained output can enforce, for a page that delivers `ids`. check_page still verifies everything."""
    string = {'type': 'string'}
    cited = {'type': 'array', 'items': _choice(ids)} if ids else {'type': 'array', 'maxItems': 0, 'items': string}
    line = _object(speaker=_choice([*characters, 'narrator']), text=string, kind=_choice(KINDS), style=_choice(SFX_STYLES), sound=string,
                   source=_choice(SOURCE_TYPES if ids else ['invented']),
                   anchor={'type': ['string', 'null'], 'enum': [*ids, None]} if ids else {'type': 'null'})
    panel = _object(when=_choice([*dict.fromkeys(times), SAME_MOMENT]), shot=_choice(SHOTS), size=_choice(SIZES),
                    camera=_choice(CAMERAS), transition=_choice(TRANSITIONS), location=string, time_of_day=_choice(TIMES_OF_DAY),
                    lighting=string, mood=string, effects={'type': 'array', 'maxItems': 3, 'items': _choice(EFFECTS)}, description=string,
                    characters={'type': 'array', 'items': _object(id=_choice(characters), emotion=string)}, sources=cited,
                    dialogue={'type': 'array', 'maxItems': medium.max_lines_per_panel, 'items': line})
    splash = splash or pace == 'splash'
    lowest, highest = panel_bounds(medium, pace, len(times)) if pace else (medium.min_panels, medium.max_panels_per_page)
    if pace == 'polyptych':
        panel['properties']['polyptych'] = {'type': 'boolean'}
        panel['required'].append('polyptych')
        panel['properties']['dialogue']['maxItems'] = medium.max_lines_per_panel + 1
    if splash or len(times) == 1:
        low, high = (1, 1) if splash else (lowest, highest)
        return _object(panels={'type': 'array', 'minItems': low, 'maxItems': high, 'items': panel})
    # Several story times: one list each, in order. `when` is then decided by which list a panel is in.
    del panel['properties']['when']
    panel['required'].remove('when')
    low, high = -(-lowest // len(times)), max(1, highest // len(times))
    return _object(**{f'part{n}_{time}': {'type': 'array', 'minItems': low, 'maxItems': max(low, high), 'items': panel}
                      for n, time in enumerate(times, 1)})


def _with_lines(schema: dict, staged: bool) -> dict:
    """When the dialogue is already written, a panel names which lines it holds instead of writing them."""
    if staged:
        for part in schema['properties'].values():
            item = part['items']
            item['properties']['lines'] = {'type': 'array', 'items': {'type': 'integer'}}
            if 'lines' not in item['required']:
                item['required'].append('lines')
    return schema


def _ask(generator, system: str, user: str, schema: dict, check, attempts: int, soft=None, polish: int = 2, task: str = '') -> dict:
    """Ask until `check` passes. Each prompt carries `task` (director, outline, stage, letter, edit, or talk and page) and an empty `verdict` dict that is
    filled in once the answer is judged ({"accepted": bool, "problems": [...]}), so a wrapper such as recorder.Recorder can
    keep answers together with what the checkers said about them."""
    problems, rejected, best = [], '', None
    for attempt in range(attempts):
        note = ''
        if problems:
            # The rejected answer is shown once, to be repaired. A model that could not repair it tends to copy it, so later
            # attempts write afresh and are only told what went wrong.
            before = f'Your previous answer was rejected:\n{rejected}\n' if attempt == 1 else 'Earlier answers were rejected. '
            note = f'\n{before}Write the complete JSON again without these problems:\n- ' + '\n- '.join(problems)
        verdict = {}
        raw = generator({'system': system, 'user': user + note, 'schema': schema, 'attempt': attempt, 'task': task, 'verdict': verdict})
        try:
            reply = parse_reply(raw)
            problems = check(reply)
        except (ValueError, TypeError, KeyError, AttributeError, IndexError) as error:
            problems = [f'invalid reply: {error}']
        verdict.update(accepted=not problems, problems=list(problems))
        if not problems:
            gaps = soft(reply) if soft else []
            verdict['gaps'] = list(gaps)
            if not gaps:
                return reply
            if best is None or len(gaps) < len(best[1]):
                best = (reply, gaps)
            if attempt >= polish:                   # enough extra tries for style
                break
            problems = gaps
        rejected = str(raw)[:4000]
    if best:
        best[0]['gaps'] = best[1]
        return best[0]
    raise ValueError('script model failed validation: ' + '; '.join(problems))


def _system(medium: Medium) -> str:
    return (f'You write {medium.name} scripts. Reading direction: {medium.reading_direction}. Voice: {medium.voice} '
            'Never claim that a line comes from the user when you made it up. Return JSON only.')


_WHEN_HELP = ('past, past_2 = separate flashbacks; now = the main story; future = a glimpse of what comes later; meanwhile = another place '
              'at the same moment; dream = a dream or imagining, not real; loop_2 = the same stretch of time lived again; '
              f'{SAME_MOMENT} = the instant of the panel before, from another view')


# ---- the director: who is in the story, when each sentence happens and through whose eyes ------------------------------
DIRECTED_TIMES = ('now', 'past', 'past_2', 'meanwhile', 'future', 'dream', 'loop')


def _names(found) -> list[str]:
    """Character ids from whatever was typed or answered: trimmed, lower case, no repeats, never a lettering voice."""
    out = [' '.join(str(x).split()).casefold()[:40] for x in found or ()]
    return [x for x in dict.fromkeys(out) if x and x not in ('narrator', 'sfx', 'caption', 'none')]


def direct(brief: str, generator, *, characters: list[str] = (), cues: dict | None = None, attempts: int = 3, chunk: int = 24,
           quotes: bool = False) -> dict:
    """Read the whole brief before any page is planned. Returns {'characters': [names], 'looks': {name: text},
    'sentences': {anchor id: {'text', 'time', 'view'}}}. There is no limit on characters or on the length of the brief:
    a long one is read `chunk` sentences at a time, each call knowing the cast found so far. With `quotes` it also returns
    'quotes': {anchor id: name}, who says each quoted line."""
    sentences = [a for a in extract_anchors(brief, cues) if a['kind'] == 'requirement']
    cast, looks, told, voices = _names(characters), {}, {}, {}
    string = {'type': 'string'}
    for start in range(0, len(sentences), chunk):
        part = sentences[start:start + chunk]
        schema = _object(characters={'type': 'array', 'items': _object(name=string, look=string)},
                         sentences={'type': 'array', 'minItems': len(part), 'items': _object(
                             id=_choice([a['id'] for a in part]), time=_choice(DIRECTED_TIMES), viewpoint=string)})
        spoken = [a for a in extract_anchors(brief, cues) if a['kind'] == 'quote' and any(p['start'] <= a['start'] and a['end'] <= p['end'] for p in part)]
        ask_quotes = (f'QUOTED LINES: {json.dumps([{"id": a["id"], "text": a["text"]} for a in spoken], ensure_ascii=False)}\n'
                      'quotes: for every quoted line the name, from characters, of the one who says it.\n') if spoken and quotes else ''
        if ask_quotes:
            schema['properties']['quotes'] = {'type': 'array', 'items': _object(id=_choice([a['id'] for a in spoken]), speaker=string)}
            schema['required'].append('quotes')
        reply = _ask(generator, 'You direct a comic or manga before it is drawn. Answer with JSON only.',
                     f'Read this brief as its director.\nSENTENCES: {json.dumps([{"id": a["id"], "text": a["text"]} for a in part], ensure_ascii=False)}\n'
                     + ask_quotes +
                     f'CHARACTERS ALREADY KNOWN: {json.dumps(cast, ensure_ascii=False)}\n'
                     'characters: everyone who appears or speaks here, by the name the brief uses, or a short role such as "old man" '
                     'when unnamed, each with one line on how they look: never make up a personal name, and call two people who share a role by what tells them apart, such as "father" and "innkeeper". '
                     'Do not list places or things.\n'
                     'sentences: for every id give time (now = the main story; past = a flashback; past_2 = a different, later '
                     'flashback; meanwhile = happening at the same moment somewhere else; future = a flash-forward; dream = imagined; '
                     'loop = the same stretch of time starting over) and viewpoint (the character through whose eyes it is told, or '
                     '"none"). A story told in the past tense is still "now": use another time only when the story really leaves its own present.\n'
                     'JSON: {"characters": [{"name": str, "look": str}], "sentences": [{"id": str, "time": str, "viewpoint": str}]'
                     + (', "quotes": [{"id": str, "speaker": str}]}' if ask_quotes else '}'),
                     schema, lambda r: [] if isinstance(r.get('sentences'), list) and isinstance(r.get('characters'), list)
                     else ['give both "characters" and "sentences"'], attempts, task='director')
        for c in reply['characters']:
            if isinstance(c, dict) and _names([c.get('name')]):
                name = _names([c.get('name')])[0]
                cast = list(dict.fromkeys([*cast, name]))
                looks.setdefault(name, _plain(c.get('look')))
        for row in reply.get('quotes') or []:
            if isinstance(row, dict) and row.get('id') in {a['id'] for a in spoken} and (_names([row.get('speaker')]) or [None])[0] in cast:
                voices[row['id']] = _names([row['speaker']])[0]
        texts = {a['id']: a['text'] for a in part}
        for row in reply['sentences']:
            if isinstance(row, dict) and row.get('id') in texts:
                view = (_names([row.get('viewpoint')]) or [None])[0]
                told[row['id']] = {'text': texts[row['id']], 'view': view if view in cast else None,
                                   'time': row.get('time') if row.get('time') in DIRECTED_TIMES else 'now'}
    return {'characters': cast, 'looks': looks, 'sentences': told, **({'quotes': voices} if voices else {})}


def apply_direction(anchors: list[dict], direction: dict, structure: str = 'auto') -> None:
    """Put the director's (or the user's edited) choices on the anchors. A time the brief states in words is kept: those are
    the user's own. `structure="linear"` keeps one timeline."""
    said = direction.get('sentences') or {}
    for a in anchors:
        choice = said.get(a['id']) if a['kind'] == 'requirement' else None
        if not choice:
            continue
        a['view'] = choice.get('view')
        time = choice.get('time', 'now')
        if structure != 'linear' and a['time'] == 'now' and time in DIRECTED_TIMES and time != 'now':
            a['time'], a['directed'] = 'loop_2' if time == 'loop' else time, True
    for a in anchors:
        if a['kind'] == 'quote':
            a['time'] = next((r['time'] for r in anchors if r['kind'] == 'requirement' and r['start'] <= a['start'] and a['end'] <= r['end']), a['time'])
            if a['id'] in (direction.get('quotes') or {}):
                a['said_by'] = direction['quotes'][a['id']]


def relate(written: list[dict], anchors: list[dict], structure: str) -> None:
    """Write story time, relation, source panel and evidence on every panel. All four follow from the panels' "when"."""
    by_id = {a['id']: a for a in anchors}
    flat = [(n, i, panel) for n, page in enumerate(written) for i, panel in enumerate(page['panels'])]
    for (n, i, panel), (relation, source) in zip(flat, link_times([panel['when'] for _, _, panel in flat])):
        panel['time'] = panel['when'] if panel['when'] != SAME_MOMENT else flat[source][2]['time'] if source is not None else 'now'
        if _kind(panel['time']) == 'loop':
            panel['recurrence'] = panel['time']
        cue = next((by_id[a]['text'] for a in written[n]['anchors'] if by_id[a]['time'] == panel['time']), None)
        jump = relation in ('FLASHBACK', 'FLASHFORWARD', 'CONCURRENT')
        panel['relation'] = relation
        panel['source'] = None if source is None else f'page_{flat[source][0]}_p{flat[source][1]}'
        panel['evidence'] = None if relation is None else cue if jump and cue else f'written this way (structure {structure})'


def write_script(brief: str, generator, *, medium: str, pages: int | None = None, characters: list[str] | None = None, structure: str = 'auto',
                 direction: dict | None = None,
                 attempts: int = 5, splash_pages: tuple = (), examples: tuple = (), cues: dict | None = None,
                 max_brief_chars: int = 6000, flow: str | None = None, editor: bool = True, descriptions: dict | None = None, paces: dict | None = None, outline_chunk: int = 8, resume: dict | None = None,
                 on_page=None, polish: int = 2, dialogue_first: bool = True) -> dict:
    """Outline the story in chunks, then write and verify one page at a time; only a failing page is rewritten.

    Each page's pacing (how many panels, or a polyptych) is chosen in the outline; `paces` {page: pace} overrides it. For long
    books no request grows with the number of pages: the outline is made `outline_chunk` pages at a time, and a page is told
    only the nearby beats and the last lines. `flow` 'pictures_first' stages a page as pictures, letters it with them in view and has an editor
    read it (see `pages`); 'words_first' writes the conversation first and draws around it. `on_page(state)` is called after every page and `resume=state` continues."""
    if not brief.strip(): raise ValueError('nonempty brief required')
    flow = flow or FLOW
    if flow not in ('pictures_first', 'words_first'): raise ValueError('flow must be pictures_first or words_first')
    if pages is not None and pages < 1: raise ValueError('at least one page required')
    style = MEDIA[medium]
    direction = direction or (resume or {}).get('direction')
    if direction is None and not characters:                # nobody named a cast: the director reads the story first
        try:
            direction = direct(brief, generator, cues=cues, attempts=attempts, quotes=flow == 'pictures_first')
        except ValueError:
            direction = {'characters': [], 'looks': {}, 'sentences': {}}
    if not characters:
        spoken = [a['speaker'] for a in extract_anchors(brief, cues) if a.get('speaker')]
        characters = _names([*(direction or {}).get('characters', []), *spoken]) or ['protagonist']
        looks = (direction or {}).get('looks') or {}
        descriptions = descriptions or ({c: looks.get(c, '') for c in characters} if any(looks.values()) else None)
    cast = {c: descriptions.get(c, '') for c in characters} if descriptions else None     # looks and manner, the same on every page
    anchors = extract_anchors(brief, cues)
    if direction:
        apply_direction(anchors, direction, structure)
    by_id = {a['id']: a for a in anchors}
    pages = pages or suggest_pages(anchors)
    plan = assign_anchors(anchors, pages)
    times = plan_times(anchors, plan, structure)
    for n in splash_pages:
        if not 1 <= n <= pages or len(times[n - 1]) > 1:
            raise ValueError(f'splash page {n} must exist and show one moment (it shows {times[n - 1] if 1 <= n <= pages else "nothing"})')
    shown = [{'description': x['description'], 'dialogue': x['dialogue']} for e in examples for x in e['panels']]   # not to be copied
    listing = lambda value: json.dumps(value, ensure_ascii=False)
    paces = {**(paces or {}), **{n: 'splash' for n in splash_pages}}
    if any(p not in PACES or not 1 <= n <= pages for n, p in paces.items()):
        raise ValueError(f'paces maps page numbers to one of {tuple(PACES)}')
    state = resume or {'beats': [], 'paces': [], 'pages': []}
    beats, chosen = list(state['beats']), list(state['paces'])
    talks = list(state.get('talks') or [[] for _ in beats])
    while len(beats) < pages:
        start, count = len(beats), min(outline_chunk, pages - len(beats))
        decided = '\n'.join(f'page {n}: story time {" then ".join(times[n - 1])}; delivers '
                            f'{listing([by_id[i]["text"] for i in plan[n - 1]]) if plan[n - 1] else "nothing new, it develops the story"}'
                            + (f'; pacing {paces[n]}' if n in paces else '') for n in range(start + 1, start + count + 1))
        # a long brief is not repeated whole for every chunk either
        summary = brief if len(brief) <= max_brief_chars else brief[:max_brief_chars // 2] + ' … ' + brief[-max_brief_chars // 2:]
        so_far = f'THE STORY SO FAR (last beats): {listing(beats[-4:])}\n' if beats else ''
        outline = _ask(generator, _system(style),
                       f'BRIEF:\n{summary}\nCHARACTERS: {characters}\n{so_far}'
                       f'This is a book of {pages} pages. Now plan pages {start + 1} to {start + count}. What each delivers and its order of '
                       f'story time are already decided ({_WHEN_HELP}):\n{decided}\n'
                       f'Plan exactly {count} pages: for each a beat (a sentence or two of what happens, no panel list), talk (2 to 6 short notes '
                       'on what is asked, answered, felt or decided in the conversation on that page, building on the page before; invent the '
                       'detail a scene needs, without contradicting the brief) '
                       f'and a pace that fits it ({PACE_HELP}).\n'
                       'JSON: {"pages": [{"beat": str, "talk": [str], "pace": str}]}',
                       outline_schema(count), lambda r, count=count: check_outline(r, count), attempts, task='outline')
        beats += [_plain(p['beat']) for p in outline['pages']]
        talks += [[str(x) for x in p.get('talk') or []][:6] for p in outline['pages']]
        chosen += [p.get('pace') if p.get('pace') in PACES else 'steady' for p in outline['pages']]
    for n in range(1, pages + 1):
        if chosen[n - 1] == 'calm' and len(talks[n - 1] if n <= len(talks) else []) >= 3:
            chosen[n - 1] = 'steady'                        # a page with that much to say needs the panels for it
        chosen[n - 1] = paces.get(n, chosen[n - 1])
        if chosen[n - 1] == 'splash' and n not in paces and flow == 'pictures_first':
            chosen[n - 1] = 'steady'                            # one picture cannot tell what a page was given; a splash is the user's call
        if chosen[n - 1] == 'splash' and len(times[n - 1]) > 1:
            chosen[n - 1] = 'calm'                              # a splash shows one moment
    written, before = list(state['pages']), 'now'
    for page in written:
        before = next((x['when'] for x in reversed(page['panels']) if x['when'] != SAME_MOMENT), before)
    for n, (wanted, order) in enumerate(zip(plan, times), 1):
        if n <= len(written):
            continue
        pace = chosen[n - 1]
        elsewhere = [a['text'] for a in anchors if a['kind'] == 'quote' and a['id'] not in wanted]
        quotes = [by_id[i]['text'] for i in wanted if by_id[i]['kind'] == 'quote']
        near = range(max(0, n - 4), min(pages, n + 1))             # the last pages, this one and the next
        story = {f'page {k + 1}': _cut_quotes(beats[k], elsewhere) for k in near}
        low, high = panel_bounds(style, pace, len(order))
        here = [{k: by_id[i][k] for k in ('id', 'kind', 'text')} for i in wanted]
        earlier = [f'{x["speaker"]}: {x["text"]}' for p in written for panel in p['panels'] for x in panel['dialogue']][-12:]
        talk = [f'CONVERSATION on this page, to be played out as dialogue: {listing([_cut_quotes(x, elsewhere) for x in talks[n - 1]])}. '
                'Characters ask, answer and react in turns. Split a long speech into two balloons of the same speaker. Use reaction '
                'balloons ("...", "!?") and sound words. Do not copy the brief into narration boxes.'] if talks[n - 1] else []
        notes = [f'Letter each of these quotes in exactly one line, word for word, without quotation marks around it: {listing(quotes)}'] if quotes else []
        notes += talk
        notes += [f'These quotes belong to other pages; do not write them here: {listing(elsewhere)}'] if elsewhere else []
        notes += [f'{by_id[i]["text"]!r} happens in the "{by_id[i]["time"]}": show it in a panel with that "when".'
                  for i in wanted if by_id[i]['kind'] == 'requirement' and by_id[i]['time'] != 'now']
        notes.append(f'STORY TIME: the panels run through {" then ".join(order)}, in that order ({_WHEN_HELP}). '
                     'If the answer format has part1_, part2_ lists, write that time\'s panels in each; otherwise set each panel\'s "when".')
        if style.captions_mark_time and (order[0] != before or len(order) > 1):
            notes.append('Open every change of story time with a caption that says when it is, such as TEN YEARS EARLIER, NOW or MEANWHILE.')
        # A long brief is not repeated whole for every page: only what this page and its neighbours deliver.
        told = brief if len(brief) <= max_brief_chars else '\n'.join(
            by_id[i]['text'] for ids in plan[max(0, n - 2):n + 1] for i in ids if by_id[i]['kind'] == 'requirement')
        splash = pace == 'splash'
        if examples:
            notes.append(f'EXAMPLES of good panels (learn the form, do not copy the words): {listing(examples)}')
        notes.append(f'PACING: {pace}, {low if low == high else f"{low} to {high}"} panels. {PACE_HELP}.')
        if pace == 'polyptych':
            notes.append('Set "polyptych": true on 2 to 4 consecutive panels and false on the others; in each of those give every '
                         'character drawn their own speech or thought line.')
        views = list(dict.fromkeys(by_id[i]['view'] for i in wanted if by_id[i].get('view')))
        if flow == 'pictures_first' and not splash:
            from .pages import write_page
            fixed = pace if n in paces else None            # a pace the user set is a rule; the outline's own is only a plan
            bounds = panel_bounds(style, pace, len(order)) if fixed else (max(style.min_panels, len(order)), max(style.max_panels_per_page, len(order)))
            before_page = [x for p in written for x in p['panels']]
            events = lambda ids: [by_id[i]['text'] for i in ids if by_id[i]['kind'] == 'requirement']
            valid = lambda ps: check_page({'panels': ps}, wanted, anchors, style, characters, order, before, shown + before_page, False, fixed)
            panels = write_page(generator, _system(style), {
                'medium': style, 'anchors': anchors, 'wanted': wanted, 'order': order, 'bounds': bounds, 'characters': list(characters), 'cast': cast,
                'earlier': before_page, 'done': events([i for ids in plan[:n - 1] for i in ids])[-12:], 'after': events([i for ids in plan[n:] for i in ids])[:4],
                'beat': story[f'page {n}'], 'views': views, 'n': n, 'pages': pages, 'attempts': max(2, attempts - 1), 'editor': editor, 'valid': valid})
            page = {'panels': panels}
            errors = check_page(page, wanted, anchors, style, characters, order, before, shown + before_page, False, fixed)
            if errors: raise ValueError('script model failed validation: ' + '; '.join(errors))
            written.append({'beat': beats[n - 1], 'views': views, 'anchors': wanted, 'times': order, 'splash': False, 'pace': fixed, 'removed': page['removed'],
                            'gaps': [], 'panels': panels})
            before = next((x['when'] for x in reversed(panels) if x['when'] != SAME_MOMENT), before)
            if on_page:
                on_page({'beats': beats, 'talks': talks, 'paces': chosen, 'pages': written, 'direction': direction})
            continue
        if views:
            notes.append(f'POINT OF VIEW: this page is told through {" then ".join(views)}. Frame panels from their side and let '
                         'only the one whose view it is have thought balloons.')
        conversation = []
        if dialogue_first and pace != 'splash' and talks[n - 1]:
            floor = max(len(quotes), min(len(wanted) * 2 + 1, math.ceil(low * LINES_PER_PANEL.get(pace, 1.0)) + 1), 2)
            ceiling = max(floor, min(high * style.max_lines_per_panel, floor + 6))
            done = [i for ids in plan[:n - 1] for i in ids]
            after = [i for ids in plan[n:] for i in ids]
            ahead = later_words(anchors, after, [w for c in characters for w in _tokens(c)])
            events = lambda ids: [by_id[i]['text'] for i in ids if by_id[i]['kind'] == 'requirement']
            try:
                spoken = _ask(generator, _system(style),
                          f'CHARACTERS: {listing(cast) if cast else characters}\n'
                          f'THE STORY BEFORE THIS PAGE: {listing(events(done)[-6:]) if done else "nothing: it starts here"}\n'
                          f'WHAT HAPPENS ON THIS PAGE, each passage with its id: {listing([{k: by_id[i][k] for k in ("id", "text")} for i in wanted]) if wanted else story[f"page {n}"]}\n'
                          f'NOT YET, it comes on a later page, so nobody may say, ask or hint at it: {listing(events(after)[:4])}\n'
                          f'ALREADY SAID: {listing(earlier)}\n'
                          + (f'Include each of these lines exactly, once, as "verbatim": {listing(quotes)}\n' if quotes else '')
                          + f'Write only the conversation of page {n} of {pages}, {floor} to {ceiling} short lines, in order. People '
                          'talk, not narrate: each line answers or reacts to the one before, often by repeating a word of it as a '
                          'question; one character may answer with only "...", "?" or "!"; a private thought shows what is not said '
                          'aloud; split long speech into two lines; never say again what was already said; never read the events '
                          'aloud as narration.\n'
                          f'kind: {[k for k in KINDS if k not in ("sfx", "caption")]}; source: {list(SOURCE_TYPES)}; anchor is null for '
                          'invented lines, and for the others the id of the passage they come from.\n'
                          'JSON: {"lines": [{"speaker": id, "text": str, "kind": str, "source": str, "anchor": id or null}]}',
                          talk_schema(floor, ceiling, list(wanted), list(characters)),
                          lambda r, wanted=wanted, floor=floor, ahead=ahead: check_talk(r, anchors, wanted, style, floor, characters, ahead,
                                                                                        shown + [x for p in written for x in p['panels']]),
                          attempts, task='talk')
                conversation = spoken['lines']
            except ValueError:
                conversation = []                           # no usable conversation: the page writes its own dialogue
        if conversation:
            notes.append('THE DIALOGUE IS ALREADY WRITTEN, numbered from 0: ' + listing([f'{i}: {x["speaker"]}: {x["text"]}' for i, x in enumerate(conversation)])
                         + '. In each panel give "lines": the numbers spoken there, in order, and draw who is speaking. In "dialogue" '
                         'write only sound words (sfx) and on-screen text. Show what happens while they speak.')

        strip = []                                          # filled for the last try only

        def judge(reply, strip=strip, wanted=wanted, order=order, before=before, splash=splash, pace=pace, conversation=conversation):
            if conversation:
                _join_parts(reply, list(order))
                place_lines(reply, conversation, style)
            if strip:
                _join_parts(reply, list(order))
                drop_repeats(reply, shown + [x for p in written for x in p['panels']])
            return check_page(reply, wanted, anchors, style, characters, order, before,
                              shown + [x for p in written for x in p['panels']], splash, pace)
        def stage_page():
            return _ask(generator, _system(style),
                        f'BRIEF:\n{told}\nCHARACTERS: {listing(cast) if cast else characters}\nPAGE {n} OF {pages}\nNEARBY BEATS: {listing(story)}\nLINES SO FAR: {listing(earlier)}\n'
                        f'Write page {n}: {story[f"page {n}"]}\nThe brief is the truth: where a beat disagrees with it, follow the brief. Do not show '
                        'what a later page shows, and do not repeat an arrival or introduction from an earlier one. Descriptions say only what '
                        f'can be drawn.\nANCHORS FOR THIS PAGE, to be delivered in this order: {listing(here)}\n'
                        + '\n'.join(notes) +
                        f'\nPAGE CRAFT: {style.craft}\nEvery panel is a new picture; never repeat a line. '
                        f'{style.max_lines_per_panel} lines per panel, {style.max_words_per_line} words per line. shot: {list(SHOTS)}; '
                        f'size: {list(SIZES)}; camera: {list(CAMERAS)}; transition from the panel before: {list(TRANSITIONS)}; '
                        f'time_of_day: {list(TIMES_OF_DAY)}; effects (0 to 3): {list(EFFECTS)}; kind: {list(KINDS)} ({BALLOON_HELP}); '
                        f'for sfx, text is the sound word, sound says what makes it and style is one of {list(SFX_STYLES)}; source: {list(SOURCE_TYPES)}; '
                        'anchor is null for invented lines.\n'
                        'description is what we see happen: who is where, doing what, with which expression and background.\n'
                        'JSON: {"panels": [{"when": str, "shot": str, "size": str, "camera": str, "transition": str, "location": str, '
                        '"time_of_day": str, "lighting": str, "mood": str, "effects": [str], "description": str, "characters": '
                        '[{"id": id, "emotion": str}], "sources": [id], "dialogue": [{"speaker": id or "narrator", "text": str, '
                        '"kind": str, "style": str, "sound": str, "source": str, "anchor": id or null}]}]}',
                        _with_lines(page_schema(style, list(wanted), list(characters), order, splash, pace), bool(conversation)),
                        judge, attempts, soft=(lambda r, pace=pace: craft_gaps(r, anchors, style, pace)) if polish else None, polish=polish,
                        task='page')
        try:
            page = stage_page()
        except ValueError:
            if conversation:
                conversation.clear()                        # the judge and the schema now expect the page's own dialogue
                del notes[-1]
                try:
                    page = stage_page()
                except ValueError:
                    strip.append(True)
                    page = stage_page()
            else:
                strip.append(True)
                page = stage_page()
        if splash:
            page['panels'][0]['size'] = 'large'
        written.append({'beat': beats[n - 1], 'views': views, 'anchors': wanted, 'times': order, 'splash': splash, 'pace': pace, 'removed': page['removed'],
                        'gaps': page.get('gaps', []),
                        'panels': page['panels']})
        before = next((x['when'] for x in reversed(page['panels']) if x['when'] != SAME_MOMENT), before)
        if on_page:
            on_page({'beats': beats, 'talks': talks, 'paces': chosen, 'pages': written, 'direction': direction})

    relate(written, anchors, structure)
    return {'medium': medium, 'structure': structure, 'brief': brief, 'anchors': anchors, 'characters': list(characters), 'pages': written,
            **({'direction': direction} if direction else {})}


def craft(panels: list[dict]) -> dict:
    """The same measures taken on published pages, so a script can be set beside them."""
    counts = [len(p['dialogue']) for p in panels] or [0]
    return {'lettering_per_panel': round(sum(counts) / len(counts), 2), 'silent_panel_share': round(counts.count(0) / len(counts), 2),
            'sfx': sum(x['kind'] == 'sfx' for p in panels for x in p['dialogue']),
            'words_per_balloon': round(sum(len(x['text'].split()) for p in panels for x in p['dialogue']) / max(1, sum(counts)), 1)}


def report(script: dict) -> dict:
    """What can be said from the structure alone: how much of the lettering is the user's, adapted or invented, and which
    time relations the script uses."""
    panels = [panel for p in script['pages'] for panel in p['panels']]
    lines = [x for panel in panels for x in panel['dialogue']]
    by_id = {a['id']: a for a in script['anchors']}
    traced = [{'text': x['text'], 'source': x['source'], 'span': None if not x.get('anchor') else [by_id[x['anchor']]['start'], by_id[x['anchor']]['end']]}
              for x in lines]
    return {'lines': len(lines), **{s: sum(x['source'] == s for x in lines) for s in SOURCE_TYPES},
            'relabelled': sum(bool(x.get('relabelled')) for x in lines), 'rekinded': sum(bool(x.get('rekinded')) for x in lines),
            'craft': craft(panels), 'style_shortfalls': sum(len(p.get('gaps', ())) for p in script['pages']),
            'added_captions': sum(bool(x.get('added')) for x in lines),
            'removed_copies': sum(len(p.get('removed', ())) for p in script['pages']),
            'relations': dict(Counter(p['relation'] for p in panels if p.get('relation'))), 'trace': traced}


def tiers(sizes: list[str], groups: list | None = None) -> tuple[list[int], list[float]]:
    """(panels per tier, tier height weights) in reading order: a large panel takes a tier of its own, small ones sit side by side."""
    counts, weights, room, previous = [], [], 0, None
    for size, group in zip(sizes, groups or [None] * len(sizes)):
        share, weight = SIZES[size]
        if group:                                   # the sub-panels of a polyptych share one row, alone
            share = 0
            if group != previous:
                counts.append(0); weights.append(weight); room = 0
        elif previous or share > room:
            counts.append(0); weights.append(weight); room = 6
        previous = group
        counts[-1] += 1
        room -= share
        weights[-1] = max(weights[-1], weight)
    return counts, weights


def shot_phrase(shot: str | None, camera: str | None = None) -> str:
    """'close shot, low angle': how a prompt names a framing, and the prefix a training caption gets for the same framing.
    An unknown shot gives '' (say nothing rather than something wrong); an unknown camera is left out."""
    if shot not in SHOT_WORDS:
        return ''
    return SHOT_WORDS[shot] + (f', {CAMERA_WORDS[camera]}' if camera in CAMERA_WORDS else '')


def art_prompt(panel: dict) -> str:
    """One line describing the picture, for an artist or an image model. Lettering is left out: it is added afterwards."""
    say = lambda value: str(value or '').replace('_', ' ')
    acting = ', '.join(f'{c["id"]} {c["emotion"]}' for c in panel['characters'] if str(c.get('emotion') or '').strip())
    framing = shot_phrase(panel['shot'], panel.get('camera') or 'eye_level') or f'{say(panel["shot"])} shot'
    if panel['description'].casefold().startswith(framing.split(',')[0]):
        framing = ''                                            # the description already opens with it
    parts = (framing, panel['description'].rstrip('.'), acting,
             panel.get('location'), say(panel.get('time_of_day')).replace('unspecified', ''), panel.get('lighting'), panel.get('mood'),
             ', '.join(say(x) for x in panel.get('effects', [])))
    return '. '.join(str(p) for p in parts if p) + '.'


def to_storyboard(script: dict) -> dict:
    """The JSON the existing StoryScriptParser reads and compile_story_specs compiles."""
    medium = MEDIA[script['medium']]
    pages = []
    for n, page in enumerate(script['pages']):
        panels = []
        for panel in page['panels']:
            entry = {'prompt': art_prompt(panel),
                     'characters': [c['id'] for c in panel['characters']],
                     'states': {c['id']: {'emotion': str(c['emotion']).strip()} for c in panel['characters'] if str(c.get('emotion') or '').strip()},
                     'dialogue': [[x['speaker'], x['text'], *LETTERING[x['kind']]] for x in panel['dialogue']],
                     'border_style': BORDERS.get(_kind(panel.get('time', 'now')), 'solid')}
            if _kind(panel.get('time', 'now')) == 'dream':
                entry['branch'] = 'dream'                      # outside the literal chronology
            if page.get('splash'):
                entry['layout_type'] = 'splash'
            if panel.get('relation'):
                entry.update(temporal_relation=panel['relation'], temporal_source=panel['source'], temporal_evidence=panel['evidence'])
            if panel.get('polyptych'):
                entry.update(layout_type='polyptych_divided', composition_group=f'page_{n}_polyptych_{panel["polyptych"]}')
            panels.append(entry)
        counts, weights = tiers([panel['size'] for panel in page['panels']], [panel.get('polyptych') for panel in page['panels']])
        pages.append({'page_id': f'page_{n}', 'color_mode': medium.color_mode, 'reading_direction': medium.reading_direction,
                      'screentone': medium.name == 'manga', 'tier_counts': counts, 'tier_weights': weights, 'panels': panels})
    return {'pages': pages}


def to_screenplay(script: dict) -> str:
    """The script as a writer would hand it to an artist."""
    direction = 'right to left' if MEDIA[script['medium']].reading_direction == 'rtl' else 'left to right'
    marks = {'past': 'FLASHBACK', 'future': 'FLASH-FORWARD', 'meanwhile': 'MEANWHILE', 'dream': 'DREAM', 'loop': 'LOOP'}
    out = [f'# {script["medium"].title()} script (read {direction})']
    for n, page in enumerate(script['pages'], 1):
        out.append(f'\n## Page {n}')
        for i, panel in enumerate(page['panels'], 1):
            kind, _, number = panel.get('time', 'now').partition('_')
            mark = ' '.join(filter(None, (marks.get(kind), number, f'POLYPTYCH {panel["polyptych"]}' if panel.get('polyptych') else None)))
            words = lambda key: str(panel.get(key) or '').replace('_', ' ')
            out.append(f'\n**Panel {i}** ({panel["size"]}, {words("shot")}, {words("camera") or "eye level"})' + (f' **{mark}**' if mark else ''))
            setting = ', '.join(filter(None, (words('location'), words('time_of_day').replace('unspecified', ''), words('lighting'))))
            notes = '; '.join(f'{label}: {value}' for label, value in (
                ('Setting', setting), ('Mood', words('mood')), ('Effects', ', '.join(x.replace('_', ' ') for x in panel.get('effects', []))),
                ('Transition', words('transition'))) if value)
            if notes:
                out.append(f'_{notes}_')
            acting = ', '.join(f'{c["id"]}: {c["emotion"]}' for c in panel['characters'] if str(c.get('emotion') or '').strip())
            out.append(panel['description'] + (f' _({acting})_' if acting else ''))
            out.append('')
            for x in panel['dialogue']:
                label = {'caption': 'CAPTION', 'sfx': 'SFX'}.get(x['kind']) or x['speaker'].upper() + ('' if x['kind'] == 'speech' else f' ({x["kind"]})')
                detail = ', '.join(filter(None, (x.get('sound'), x.get('style')))) if x['kind'] == 'sfx' else ''
                out.append(f'- **{label}:** {x["text"]}' + (f' _[{detail}]_' if detail else '') + (' _(your words)_' if x['source'] == 'verbatim' else ''))
    return '\n'.join(out) + '\n'
