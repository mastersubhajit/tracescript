"""Writing one page, pictures first: the page is staged as panels of one instant each, then lettered panel by panel with the
pictures in view, then read once by an editor who may only correct it.

Every step ends in code. What code can settle is settled instead of asked for again: the order of story times, a label the rules
decide, a name written slightly differently, a line that is too long. What is left at the end is checked by
`scriptwriter.check_page`, the same rules as for every other page, so nothing here relaxes what a finished script promises."""
from __future__ import annotations

import copy
import json
import re

from . import scriptwriter as sw

LETTERED = ('speech', 'shout', 'whisper', 'weak', 'electronic', 'offpanel', 'thought', 'caption', 'sfx', 'screen')
PICTURE_WORDS = 45
_SMALL = {'the', 'a', 'an', 'of', 'and', 'his', 'her', 'their', 'old', 'young', 'at', 'in', 'on', 'by', 'near', 'to'}


def dump(value) -> str:
    return json.dumps(value, ensure_ascii=False)


# ---- what code settles --------------------------------------------------------------------------------------------------
def match_name(name, characters: list[str]) -> str | None:
    """The registered character a name means: the same words, or the only one that shares its telling words."""
    wanted = ' '.join(str(name or '').split()).casefold()
    if wanted in characters:
        return wanted
    words = set(sw._tokens(wanted)) - {'the', 'a', 'an'}
    if not words:
        return None
    for test in (lambda c: c == words, lambda c: words <= c or c <= words, lambda c: (words & c) - _SMALL):
        found = [c for c in characters if test(set(sw._tokens(c)) - {'the', 'a', 'an'})]
        if len(found) == 1:
            return found[0]
    return None


def snap_times(panels: list[dict], order: list[str], anchors: list[dict]) -> None:
    """Give every panel its story time. The page's order of times is already decided, so the panels are fitted to it: the
    fitting that disagrees least with the times the model wrote and with the times of the passages each panel shows."""
    told = {a['id']: a.get('time', 'now') for a in anchors if a['kind'] == 'requirement'}
    if len(panels) < len(order):
        return
    same = [k > 0 and p.get('when') == sw.SAME_MOMENT for k, p in enumerate(panels)]
    def cost(k, t):
        times = [told[i] for i in panels[k].get('sources') or [] if i in told]
        return (not same[k] and panels[k].get('when') != order[t]) + 2 * sum(x != order[t] for x in times)
    best = {0: (cost(0, 0), [0])}
    for k in range(1, len(panels)):
        step = {}
        for t, (total, path) in best.items():
            for nxt in (t, t + 1):
                if nxt < len(order) and not (same[k] and nxt != t):
                    option = (total + cost(k, nxt), path + [nxt])
                    if nxt not in step or option[0] < step[nxt][0]:
                        step[nxt] = option
        best = step
    if len(order) - 1 not in best:                      # too many panels were called the same moment
        for p in panels:
            if p.get('when') == sw.SAME_MOMENT: p['when'] = None
        return snap_times(panels, order, anchors)
    for k, (panel, t) in enumerate(zip(panels, best[len(order) - 1][1])):
        panel['when'] = sw.SAME_MOMENT if same[k] else order[t]


def split_line(text: str, limit: int) -> list[str]:
    """A line cut at sentence ends, then at commas and the like, then at the limit."""
    out = []
    for sentence in (m.group().strip() for m in sw._SENTENCE.finditer(text)):
        for part in [sentence] if len(sentence.split()) <= limit else re.split(r'(?<=[,;:])\s+', sentence):
            words = part.split()
            pieces = [' '.join(words[i:i + limit]) for i in range(0, len(words), limit)]
            for piece in pieces:
                if out and len(f'{out[-1]} {piece}'.split()) <= limit: out[-1] = f'{out[-1]} {piece}'
                else: out.append(piece)
    return out or [text]


def settle_label(line: dict, known: set[str]) -> None:
    """The label that claims less wherever the model's answer is not one the record allows."""
    source, anchor = line.get('source'), line.get('anchor')
    fixed = {}
    if source not in sw.SOURCE_TYPES or source == 'invented' or anchor not in known:
        fixed = {'source': 'invented', 'anchor': None}
    elif source == 'verbatim':                                        # called only for text that is no quote of the user
        fixed = {'source': 'adapted'}
    if any(line.get(k) != v for k, v in fixed.items()):
        line.update(fixed, relabelled=True)


def setting(panels: list[dict], before: dict | None) -> None:
    """Every change of place or hour is said where the artist and the reader of the script look: at the start of the picture."""
    last = before or {}
    if panels and not before: panels[0]['elapsed'] = ''          # nothing comes before the first picture
    for panel in panels:
        place, hour = str(panel.get('location') or '').strip().rstrip('.'), panel.get('time_of_day')
        since = str(panel.get('elapsed') or '').strip().rstrip('.')
        panel['shot'] = panel.get('shot') if panel.get('shot') in sw.SHOTS else 'medium'
        said = set(sw._tokens(' '.join(panel['description'].split()[:14])))
        moved = place and place.casefold() != str(last.get('location') or '').strip().rstrip('.').casefold()
        parts = []
        if since and not set(sw._tokens(since)) - _SMALL <= said: parts.append(since)
        if moved and not set(sw._tokens(place)) - _SMALL <= said: parts.append(place)
        if hour not in (None, 'unspecified', last.get('time_of_day')) and hour not in said and hour not in since.casefold(): parts.append(hour)
        framing = sw.shot_phrase(panel.get('shot'), panel.get('camera') if panel.get('camera') != 'eye_level' else None)
        lead = [x for x in (framing, ', '.join(parts)) if x and not panel['description'].casefold().startswith(x.casefold())]
        panel['opening'] = ' '.join(f'{x[0].upper()}{x[1:]}.' for x in lead)
        panel['description'] = f'{panel["opening"]} {panel["description"]}'.strip()
        panel['new_scene'] = bool(moved or since or (last and hour not in (None, 'unspecified', last.get('time_of_day'))) or not last)
        last = {'location': place or last.get('location'), 'time_of_day': hour if hour not in (None, 'unspecified') else last.get('time_of_day')}


# ---- the shape of each answer, for back-ends that can enforce one ------------------------------------------------------
def _list(items: dict, **limits) -> dict:
    return {'type': 'array', 'items': items, **limits}


def _line_fields(ids: list[str], characters: list[str]) -> dict:
    return {'speaker': sw._choice([*characters, 'narrator']), 'text': {'type': 'string'}, 'kind': sw._choice(sw.KINDS),
            'source': sw._choice(sw.SOURCE_TYPES), 'anchor': {'type': ['string', 'null'], 'enum': [*ids, None]}}


def stage_schema(low: int, high: int, ids: list[str], characters: list[str], times: list[str]) -> dict:
    text = {'type': 'string'}
    return sw._object(panels=_list(sw._object(
        when=sw._choice([*dict.fromkeys(times), sw.SAME_MOMENT]), place=text, time_of_day=sw._choice(sw.TIMES_OF_DAY), elapsed=text, description=text,
        characters=_list(sw._object(id=sw._choice(characters), emotion=text)),
        sources=_list(sw._choice(ids)) if ids else _list(text, maxItems=0), shot=sw._choice(sw.SHOTS), size=sw._choice(sw.SIZES),
        camera=sw._choice(sw.CAMERAS), transition=sw._choice(sw.TRANSITIONS), lighting=text, mood=text,
        effects=_list(sw._choice(sw.EFFECTS), maxItems=3)), minItems=low, maxItems=high))


def letter_schema(panels: int, room: int, ids: list[str], characters: list[str]) -> dict:
    return sw._object(panels=_list(sw._object(panel={'type': 'integer'}, need={'type': 'string'}, lines=_list(
        sw._object(**_line_fields(ids, characters)), maxItems=room)), minItems=panels, maxItems=panels))


def edit_schema(ids: list[str], characters: list[str]) -> dict:
    number, line = {'type': 'integer'}, _line_fields(ids, characters)
    return sw._object(lines=_list(sw._object(line=number, **line)), cut=_list(number), add=_list(sw._object(panel=number, **line), maxItems=2),
                      pictures=_list(sw._object(panel=number, description={'type': 'string'})))


# ---- the three calls ----------------------------------------------------------------------------------------------------
def stage(ask, c: dict) -> list[dict]:
    """The page as pictures only."""
    medium, anchors, wanted = c['medium'], c['anchors'], c['wanted']
    passages = [a for a in anchors if a['id'] in wanted and a['kind'] == 'requirement']
    low, high = c['bounds']
    aim = max(low, min(high, max(5, len(passages) + 1)))

    def check(reply):
        n_try = c['attempt'] + 1
        panels = [p for p in reply.get('panels') or [] if isinstance(p, dict)]
        errors = []
        if len(panels) > high and n_try >= c['attempts']: panels = panels[:high]
        if not low <= len(panels) <= high: errors.append(f'{len(panels)} panels: this page takes {low} to {high}')
        reply['panels'] = panels
        shown = set()
        for n, panel in enumerate(panels, 1):
            panel['description'] = sw._plain(panel.get('description'))
            panel['location'] = ' '.join(re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', str(panel.get('place') or panel.get('location') or '')).replace('_', ' ').split())
            panel['time_of_day'] = str(panel.get('time_of_day') or '').strip().casefold()
            if panel['time_of_day'] not in sw.TIMES_OF_DAY: panel['time_of_day'] = 'unspecified'
            panel['sources'] = [i for i in dict.fromkeys(panel.get('sources') or []) if i in {a['id'] for a in passages}]
            shown |= set(panel['sources'])
            drawn = {}
            for x in panel.get('characters') or []:
                x = {'id': x} if isinstance(x, str) else x
                name = match_name(x.get('id'), c['characters'])
                if name: drawn.setdefault(name, {'id': name, 'emotion': str(x.get('emotion') or '')})
            panel['characters'] = list(drawn.values())
            panel['dialogue'] = []
            words = len(panel['description'].split())
            if not words: errors.append(f'panel {n}: no description')
            elif words > PICTURE_WORDS and n_try < 3: errors.append(f'panel {n}: {words} words; one instant fits in 35')
        if n_try < 3:
            errors += [f'no panel shows {a["id"]} ({a["text"]!r}): show it and put {a["id"]} in "sources"' for a in passages if a['id'] not in shown]
        return errors

    reply = ask(f'{c["context"]}\n'
        f'Stage this page as pictures, without any words in them. Use about {aim} panels ({low} to {high}).\n'
        '- One panel is one instant that a single still drawing can hold: one main action by one or two people. If somebody does a '
        'thing and then another, those are two panels, or you show only the one that tells the most.\n'
        '- description: 15 to 35 plain words. Who is there, by name, what they are doing, the face or gesture that shows what they '
        'feel, the light or weather, and one concrete detail of the surroundings that gives the panel its mood. Active verbs, nothing vague. No thoughts, causes or sounds. '
        'The framing goes into shot and camera, not here; vary it from panel to panel.\n'
        '- Together the panels must let a reader who has never seen the story follow it: show who is who early, show each turn of '
        'the events, and show the act that causes the next one. Follow the passages in order, leave no event out, add none that '
        'changes the story.\n'
        '- The first panel in a new place shows the place. A panel in the same place is not described as a new one.\n'
        '- place: a short name for the place, the same name every time the story is there. time_of_day: only what the story allows. '
        'elapsed: only when the story itself jumps in time here, the words for the jump, such as "That evening" or "Six years later"; '
        'empty for the first panel and wherever the action simply goes on, which is most panels.\n'
        f'- when: {" then ".join(c["order"])}, in that order ({sw._WHEN_HELP}).\n'
        '- sources: the ids of the passages that the panel shows.\n'
        f'shot: {list(sw.SHOTS)}; size: {list(sw.SIZES)} (one large panel for the moment that matters most); camera: {list(sw.CAMERAS)}; transition: {list(sw.TRANSITIONS)}; '
        f'time_of_day: {list(sw.TIMES_OF_DAY)}; effects (0 to 2): {list(sw.EFFECTS)}.\n'
        'JSON: {"panels": [{"when": str, "place": str, "time_of_day": str, "elapsed": str, "description": str, "characters": '
        '[{"id": name, "emotion": str}], "sources": [id], "shot": str, "size": str, "camera": str, "transition": str, "lighting": str, '
        '"mood": str, "effects": [str]}]}', check, 'stage', stage_schema(low, high, [a['id'] for a in passages], c['characters'], c['order']))
    panels = reply['panels']
    snap_times(panels, c['order'], anchors)
    setting(panels, c['last'])
    return panels


def view(panels: list[dict], lines: bool = False) -> str:
    out, n = [], 0
    for k, p in enumerate(panels, 1):
        who = ', '.join(x['id'] for x in p['characters']) or 'nobody'
        out.append(f'[panel {k}] {p["description"]} (drawn: {who}; shows {", ".join(p["sources"]) or "no passage"}{"; new place or time" if p.get("new_scene") else ""})')
        for x in p['dialogue'] if lines else []:
            n += 1
            out.append(f'  {n}. {x["speaker"]} ({x["kind"]}): {x["text"]} [{x["source"]}{", " + x["anchor"] if x.get("anchor") else ""}]')
    return '\n'.join(out)


def tidy_lines(panels: list[dict], c: dict, last: bool) -> list[str]:
    """Settle and check the lettering of staged panels. With `last`, faults are removed by code rather than reported."""
    medium, anchors = c['medium'], c['anchors']
    known, quotes = {a['id'] for a in anchors}, [a['text'] for a in anchors if a['kind'] == 'quote']
    mine = [a['text'] for a in anchors if a['kind'] == 'quote' and a['id'] in c['wanted']]
    said, errors = {tuple(sw._tokens(x['text'])) for p in c['earlier'] for x in p['dialogue']}, []
    for n, panel in enumerate(panels, 1):
        kept, drawn = [], [x['id'] for x in panel['characters']]
        for x in panel['dialogue']:
            text = re.sub(r'\*+', '', str(x.get('text') or '')).strip()
            if not text: continue
            x = {'speaker': x.get('speaker'), 'text': text, 'kind': x.get('kind'), 'source': x.get('source'), 'anchor': x.get('anchor'),
                 **{k: x[k] for k in ('relabelled', 'rekinded') if k in x}}
            if x['kind'] not in sw.KINDS: x['kind'] = 'speech'
            bare = sw._unwrap(text)
            if bare not in quotes and (whole := next((q for q in mine if _part_of(bare, q)), None)):
                bare = whole                                          # a quote cut into pieces is put together again; the copies go below
            if bare in quotes:
                x['text'] = text = bare
                if bare not in mine: continue                         # it belongs to another page
            elif again := next((q for q in quotes if sw._copies(text, q)), None):
                if last or c['tries'] > 1: continue
                errors.append(f'panel {n}: {text!r} repeats the quote {again!r}; write that quote once, alone and word for word')
            if x['kind'] in ('caption', 'sfx', 'screen'): x['speaker'] = 'narrator'
            else:
                name = match_name(x['speaker'], c['characters'])
                if name is None:
                    if last and bare not in mine: continue
                    errors.append(f'panel {n}: {x["speaker"]!r} is not in the cast {c["characters"]}')
                    continue
                x['speaker'] = name
                if name not in drawn and x['kind'] != 'electronic':
                    x['kind'] = 'offpanel'
                elif x['kind'] == 'offpanel': x['kind'] = 'speech'
            if x['text'] in mine:
                told = next(a for a in anchors if a['text'] == x['text'] and a['id'] in c['wanted'])
                if told.get('said_by') and x['kind'] not in ('caption', 'sfx', 'screen'):      # the director read the whole story for this
                    x['speaker'] = told['said_by']
                    x['kind'] = x['kind'] if x['speaker'] in drawn and x['kind'] != 'offpanel' else 'speech' if x['speaker'] in drawn else 'offpanel'
            else: settle_label(x, known)
            words = tuple(sw._tokens(text))
            if x['text'] not in mine and len(words) >= 3:
                if words in said: continue
                said.add(words)
            if x['kind'] == 'sfx' and len(text.split()) > 3 and x['text'] not in mine: x.update(kind='caption', rekinded=True)
            if x['text'] in mine or len(text.split()) <= medium.max_words_per_line: kept.append(x)
            elif last or len(text.split()) <= 2 * medium.max_words_per_line and text.count('.') > 1:
                kept += [dict(x, text=t) for t in split_line(text, medium.max_words_per_line)]
            else: errors.append(f'panel {n}: {text!r} is over {medium.max_words_per_line} words: say it shorter')
        room = medium.max_lines_per_panel
        if len(kept) > room and last:
            for x in [y for y in reversed(kept) if y['source'] == 'invented'][:len(kept) - room]: kept.remove(x)
        if len(kept) > room: errors.append(f'panel {n}: {len(kept)} lines, at most {room}')
        panel['dialogue'] = kept
    if last: spread(panels, medium.max_lines_per_panel)
    for q in mine:
        at = [n for n, p in enumerate(panels, 1) for x in p['dialogue'] if x['text'] == q]
        if len(at) > mine.count(q):                                   # the first copy stays
            for p in reversed(panels):
                for x in list(reversed(p['dialogue'])):
                    if x['text'] == q and sum(y['text'] == q for r in panels for y in r['dialogue']) > mine.count(q): p['dialogue'].remove(x)
        elif not at: errors.append(f'the quoted line {q!r} is missing: letter it exactly, in the panel where it is said')
    cited = {i for p in panels for i in p['sources']} | {x['anchor'] for p in panels for x in p['dialogue']}
    lost = [a for a in anchors if a['id'] in c['wanted'] and a['kind'] == 'requirement' and a['id'] not in cited]
    errors += [f'nothing tells {a["id"]} ({a["text"]!r}): tell it in a caption or a line and give that line the anchor {a["id"]}' for a in lost]
    return errors


def _part_of(text: str, quote: str) -> bool:
    words, whole = sw._tokens(text), sw._tokens(quote)
    return 3 <= len(words) < len(whole) and any(whole[i:i + len(words)] == words for i in range(len(whole)))


def spread(panels: list[dict], room: int) -> None:
    """Lines over a panel's limit move to the next panel, or the one before, that has room; nothing changes order."""
    for k in [*range(len(panels) - 1), *range(len(panels) - 1, 0, -1)]:
        step = 1 if panels[k] is not panels[-1] and sum(len(p['dialogue']) for p in panels[k + 1:]) < room * len(panels[k + 1:]) else -1
        while len(panels[k]['dialogue']) > room and 0 <= k + step < len(panels):
            if step == 1: panels[k + 1]['dialogue'].insert(0, panels[k]['dialogue'].pop())
            else: panels[k - 1]['dialogue'].append(panels[k]['dialogue'].pop(0))


def gaps(panels: list[dict], c: dict) -> list[str]:
    """Where correct lettering still reads thin or unclear. Asked for once more, never a failure."""
    out, count = [], sum(len(p['dialogue']) for p in panels)
    if count < len(panels): out.append(f'only {count} pieces of lettering on {len(panels)} panels: let people answer each other')
    for n, p in enumerate(panels, 1):
        if n > 1 and str(p.get('elapsed') or '').strip() and not any(x['kind'] == 'caption' for x in p['dialogue']):
            out.append(f'panel {n} is later ({p["elapsed"]}): open it with a caption that says so')
    people = {x['id'] for p in panels for x in p['characters']}
    spoken = sum(x['speaker'] != 'narrator' for p in panels for x in p['dialogue'])
    if people and spoken < -(-2 * len(panels) // 3):
        out.append(f'only {spoken} lines are spoken or thought by somebody: turn narration into speech, let people talk to each other about what is happening and what they want, '
                   'or let one who is alone think or mutter; at least ' + str(-(-2 * len(panels) // 3)))
    voices = {x['speaker'] for p in panels for x in p['dialogue']} - {'narrator'}
    if len({x['id'] for p in panels for x in p['characters']}) > 1 and len(voices) < 2: out.append('only one character speaks although several are drawn')
    return out


RULES = ('- Read in order, pictures and lettering together must tell the page to somebody who has never seen the story.\n'
         '- Captions are the voice of the storyteller in one short sentence, not a label such as "Forest, morning". Use them where time or place jumps and for what '
         'no picture can show but the reader needs: who somebody is, why it happens, how long it lasted. Never say what the picture shows, never tell in a caption what could be acted out, no poetry. Two or three on a page are enough.\n'
         '- Speech: only people drawn in that panel speak, or somebody just outside it as offpanel. Decide who would really say it at that instant '
         'and to whom. Every line wants something, answers something or refuses something, and follows from the line before it. Give each person their own way of talking, so that one could tell them apart without names. '
         'Nobody tells another what both know, describes what we see, or speaks in general phrases that would fit any story.\n'
         '- Speech carries the story. Where a passage reports what somebody said, asked, warned, promised or felt, let them say all of it that matters, to each '
         'other, in natural whole sentences. From "The baker warned his daughter never to open the oven" comes: baker: "Whatever you smell, that oven stays shut." '
         'daughter: "Even if the bread burns?" A line of one or two words is for a shock or a refusal, not for telling the story.\n'
         '- Lines you invent must stay possible in the story: no new events, places or facts that the passages rule out, and nothing that belongs to a later page.\n'
         '- sfx only for a sound made in that panel, one or two sound words.\n')


def letter(ask, panels: list[dict], c: dict) -> list[dict]:
    """The words, written with the pictures in view."""
    medium = c['medium']
    held = []
    for a in c['anchors']:
        if a['kind'] == 'quote' and a['id'] in c['wanted']:
            home = next((r['id'] for r in c['anchors'] if r['kind'] == 'requirement' and r['start'] <= a['start'] and a['end'] <= r['end']), None)
            at = [n for n, p in enumerate(panels, 1) if home in p['sources']]
            who = f', said by {a["said_by"]}' if a.get('said_by') else ''
            held.append(f'{a["text"]!r} (id {a["id"]}{who}{", said around panel " + " or ".join(map(str, at)) if at else ""})')
    aim = round(len(panels) * 1.6)

    def check(reply):
        n_try = c['tries'] = c['attempt'] + 1
        rows = {int(r.get('panel', 0)): r.get('lines') or [] for r in reply.get('panels') or []}
        if not any(rows.values()): return ['write the lettering of the panels']
        for n, p in enumerate(panels, 1): p['dialogue'] = [dict(x) for x in rows.get(n, []) if isinstance(x, dict)]
        errors = tidy_lines(panels, c, n_try >= c['attempts'] - 1)
        if errors and n_try >= c['attempts'] - 1:
            supply(ask, panels, c); errors = tidy_lines(panels, c, True)
        reply['done'] = copy.deepcopy(panels)
        return errors

    reply = ask(f'{c["context"]}\nTHE PAGE IS DRAWN. Its panels:\n{view(panels)}\n'
        f'Now letter it. For every panel first note in "need" what the reader must learn or feel there that the picture does not give, then write lines that do it. About {aim} pieces of lettering on the page, one or two in most panels, never more than {medium.max_lines_per_panel}, {medium.max_words_per_line} words at most in each. A panel may stay silent.\n'
        + (f'QUOTED LINES, each lettered exactly once, word for word, by the person who says it: {"; ".join(held)}. Lead up to them and let somebody react.\n' if held else '')
        + RULES + f'kind: {list(sw.KINDS)} ({sw.BALLOON_HELP}). speaker: a name from the cast, or "narrator" for captions and sfx.\n'
        'source: "verbatim" for a quoted line; "adapted" when the line carries over something a passage says, in speech or caption, with anchor = the id of that passage; '
        '"invented" when what it says is not in the story, with anchor null.\n'
        'JSON: {"panels": [{"panel": int, "need": str, "lines": [{"speaker": str, "text": str, "kind": str, "source": str, "anchor": id or null}]}]}',
        check, 'letter', letter_schema(len(panels), medium.max_lines_per_panel, list(c['wanted']), c['characters']), lambda r: gaps(r['done'], c))
    return reply['done']


def supply(ask, panels: list[dict], c: dict) -> None:
    """The last resort for a quote or passage the lettering left out: the quote goes where its sentence is shown, spoken by whom
    the model names; the passage becomes narration in its own words, marked as added by code."""
    here = [x['text'] for p in panels for x in p['dialogue']]
    cited = {i for p in panels for i in p['sources']} | {x.get('anchor') for p in panels for x in p['dialogue']}
    own = [a for a in c['anchors'] if a['id'] in c['wanted']]
    for a in own:
        home = next((r['id'] for r in own if r['kind'] == 'requirement' and r['start'] <= a['start'] and a['end'] <= r['end']), None)
        at = next((p for p in panels if home in p['sources']), panels[-1])
        if a['kind'] == 'quote' and a['text'] not in here:
            who = {'speaker': a['said_by']} if a.get('said_by') else ask(f'{c["context"]}\nWho says {a["text"]!r}? One name from the cast.\nJSON: {{"speaker": str}}',
                      lambda r: [] if match_name(r.get('speaker'), c['characters']) else [f'choose from {c["characters"]}'], 'speaker', sw._object(speaker=sw._choice(c['characters'])))
            at['dialogue'].append({'speaker': who['speaker'], 'text': a['text'], 'kind': 'speech', 'source': 'verbatim', 'anchor': a['id']})
        if a['kind'] == 'requirement' and a['id'] not in cited:
            told = sw._QUOTE.sub('', a['text']).strip(' ,')
            place = panels[min(len(panels) - 1, own.index(a) * len(panels) // len(own))]
            place['dialogue'] = [{'speaker': 'narrator', 'text': t, 'kind': 'caption', 'source': 'adapted', 'anchor': a['id']}
                                 for t in split_line(told, c['medium'].max_words_per_line)[:2]] + place['dialogue']


def edit(ask, panels: list[dict], c: dict, valid) -> list[dict]:
    """One reading by an editor who sees the whole page and may correct a line, a picture or the choice of speaker. A correction
    that breaks a rule is not taken."""
    lines = [(k, i) for k, p in enumerate(panels) for i in range(len(p['dialogue']))]

    def apply(reply):
        new = copy.deepcopy(panels)
        for row in reply.get('pictures') or []:
            k = int(row.get('panel', 0)) - 1
            text = sw._plain(row.get('description'))
            text = re.sub(r'\s*\(drawn:.*', '', text)                       # the listing's own notes, copied along
            if 0 <= k < len(new) and 10 <= len(text.split()) <= PICTURE_WORDS + 15:
                start = new[k].get('opening', '')
                for part in re.findall(r'[^.]+\.', start):           # the editor may have kept some of the opening
                    text = text[len(part.strip()):].lstrip() if text.casefold().startswith(part.strip().casefold()) else text
                new[k]['description'] = f'{start} {text}'.strip()
        gone = {int(n) for n in reply.get('cut') or []}
        for row in reply.get('lines') or []:
            n = int(row.get('line', 0)) - 1
            if 0 <= n < len(lines):
                k, i = lines[n]
                if new[k]['dialogue'][i]['source'] != 'verbatim':
                    new[k]['dialogue'][i].update({key: row[key] for key in ('speaker', 'text', 'kind', 'source', 'anchor') if key in row})
                elif row.get('speaker'): new[k]['dialogue'][i]['speaker'] = row['speaker']
        for n in sorted(gone, reverse=True):
            if 0 < n <= len(lines):
                k, i = lines[n - 1]
                if new[k]['dialogue'][i]['source'] != 'verbatim': del new[k]['dialogue'][i]
        for row in reply.get('add') or []:
            k = int(row.get('panel', 0)) - 1
            if 0 <= k < len(new) and len(new[k]['dialogue']) < c['medium'].max_lines_per_panel:
                x = {key: row.get(key) for key in ('speaker', 'text', 'kind', 'source', 'anchor')}
                new[k]['dialogue'].insert(0 if x['kind'] == 'caption' else len(new[k]['dialogue']), x)
        return new

    def check(reply):
        new = apply(reply)
        errors = tidy_lines(new, c, False) or valid(new)
        talk = lambda ps: sum(x['speaker'] != 'narrator' for p in ps for x in p['dialogue'])
        if talk(new) < talk(panels): errors.append('do not cut speech or turn it into narration: replace a bad line of speech with a better one')
        reply['done'] = new
        return errors

    try:
        return ask(f'{c["context"]}\nTHE FINISHED PAGE:\n{view(panels, True)}\n'
            'You are the editor. Read it as somebody who has never seen the story, then as the author of the story. Correct only what is wrong:\n'
            '- a line said by the wrong person, or that does not follow from the line before, or that says something false in this story\n'
            '- a line that is empty talk, repeats another, or describes the picture: write a better one or cut it\n'
            '- a place where the reader cannot tell who somebody is, or when or where we are: add a short caption\n'
            '- an event of the passages that neither picture nor words tell: put it into the caption or line nearest to it\n'
            '- a picture that asks for two actions one after the other: keep the one that matters\n'
            'Leave good lines alone, do not send them back, and add at most two captions. A quoted line (verbatim) keeps its words. Labels: "adapted" with the id of the passage it carries over, or "invented" with anchor null.\n'
            'JSON: {"lines": [{"line": int, "speaker": str, "text": str, "kind": str, "source": str, "anchor": id or null}], "cut": [line numbers], '
            '"add": [{"panel": int, "speaker": str, "text": str, "kind": str, "source": str, "anchor": id or null}], "pictures": [{"panel": int, "description": str}]}; '
            'use empty lists where nothing needs correcting.', check, 'edit', edit_schema(list(c['wanted']), c['characters']), None, 2)['done']
    except ValueError:
        return panels


def write_page(generator, system: str, c: dict) -> list[dict]:
    """The panels of one page. `c` holds the page's context: medium, anchors, wanted, order, bounds, characters, cast, earlier
    (panels already written), story, before, attempts and `valid`, the page check that decides."""
    done, mine = c['done'], [a for a in c['anchors'] if a['id'] in c['wanted'] and a['kind'] == 'requirement']
    c['last'] = next(({'location': p.get('location'), 'time_of_day': p.get('time_of_day')} for p in reversed(c['earlier'])), None)
    c['tries'] = 1
    c['context'] = (f'CAST: {dump(c["cast"] or c["characters"])}\n'
        + (f'THE STORY BEFORE THIS PAGE: {dump(done)}\nTHE LAST PANELS OF THE PAGE BEFORE:\n{view(c["earlier"][-4:], True)}\n' if done or c['earlier'] else '')
        + f'PAGE {c["n"]} OF {c["pages"]}. THE PASSAGES IT TELLS, with their ids: {dump([{"id": a["id"], "text": a["text"]} for a in mine]) if mine else dump(c["beat"])}\n'
        + (f'PLAN FOR THIS PAGE: {dump(c["beat"])} Where the plan disagrees with the passages, follow the passages.\n' if mine else '')
        + (f'NOT YET, it comes on a later page: {dump(c["after"])}\n' if c['after'] else 'This is the last page: it reaches the last event, and may close on one panel, in the same place with the same people a moment later, that shows how it lands on them. It settles nothing the story leaves open and brings in nobody new.\n')
        + (f'It is told through the eyes of {" then ".join(c["views"])}.\n' if c['views'] else ''))

    def counted(prompt):
        c['attempt'] = prompt['attempt']                              # an unreadable reply uses up a try as well
        return generator(prompt)

    def ask(user, check, task, schema, soft=None, attempts=None):
        return sw._ask(counted, system, user, schema, check, attempts or c['attempts'], soft=soft, polish=1, task=task)
    panels = letter(ask, stage(ask, c), c)
    errors = c['valid'](panels)
    if errors: raise ValueError('page failed validation: ' + '; '.join(errors))
    return edit(ask, panels, c, c['valid']) if c['editor'] else panels
