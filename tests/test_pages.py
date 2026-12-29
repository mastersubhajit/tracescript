"""The default way of writing a page: pictures, then lettering, then an editor. A scripted model stands in for a real one."""
import json

import pytest

from tracescript import pages, scriptkit, scriptwriter as sw

BRIEF = ('Long ago there lived a miller and his son. The son slept all day beside the mill. One evening the miller woke him and said he must '
         'find work. "I will go at dawn," said the son. He walked to the town and knocked at a large door.')


def model(spoil=None, seen=None):
    ids = {a['text'][:12]: a['id'] for a in sw.extract_anchors(BRIEF)}
    req = [a['id'] for a in sw.extract_anchors(BRIEF) if a['kind'] == 'requirement']

    def panel(k, sources, **kw):
        return {'when': 'now', 'place': 'the_mill', 'time_of_day': 'evening', 'elapsed': '', 'sources': sources, 'shot': 'medium', 'size': 'medium',
                'description': f'The miller lifts his lantern number {k} and looks down at his sleeping son in the straw.', 'characters': [{'id': 'miller', 'emotion': 'stern'}, 'the son'], **kw}

    def reply(p):
        if seen is not None: seen.append(p['task'])
        if p['task'] == 'director':
            r = {'characters': [{'name': 'miller', 'look': 'old'}, {'name': 'son', 'look': 'young'}], 'sentences': [{'id': i, 'time': 'now', 'viewpoint': 'none'} for i in req],
                 'quotes': [{'id': next(a['id'] for a in sw.extract_anchors(BRIEF) if a['kind'] == 'quote'), 'speaker': 'son'}]}
        elif p['task'] == 'outline': r = {'pages': [{'beat': 'The miller sends his son away.', 'talk': ['go', 'no'], 'pace': 'splash'}]}
        elif p['task'] == 'stage': r = {'panels': [panel(k, [i]) for k, i in enumerate(req)]}
        elif p['task'] == 'letter':
            r = {'panels': [{'panel': 1, 'lines': [{'speaker': 'the miller', 'text': 'Up with you, sleeper.', 'kind': 'speech', 'source': 'invented', 'anchor': req[1]}]},
                            {'panel': 2, 'lines': [{'speaker': 'son', 'text': 'Five more minutes, father.', 'kind': 'speech', 'source': 'said', 'anchor': None}]},
                            {'panel': 3, 'lines': [{'speaker': 'miller', 'text': 'You must find work.', 'kind': 'speech', 'source': 'adapted', 'anchor': req[2]}]},
                            {'panel': 4, 'lines': [{'speaker': 'miller', 'text': '"I will go at dawn,"', 'kind': 'speech', 'source': 'adapted', 'anchor': req[3]}]},
                            {'panel': 5, 'lines': [{'speaker': 'narrator', 'text': '**KNOCK**', 'kind': 'sfx', 'source': 'invented', 'anchor': None}]}]}
        else: r = {'lines': [], 'cut': [1], 'add': [], 'pictures': []}
        if spoil: spoil(p, r)
        return json.dumps(r)
    return reply


def write(**kw):
    return sw.write_script(BRIEF, model(**kw), medium='comic', pages=1)


def test_a_page_is_staged_lettered_and_edited_and_the_record_verifies():
    seen = []
    script = write(seen=seen)
    assert seen[:4] == ['director', 'outline', 'stage', 'letter'] and set(seen[4:]) == {'edit'}
    assert scriptkit.verify(script) == []
    lines = [x for p in script['pages'][0]['panels'] for x in p['dialogue']]
    quote = next(x for x in lines if x['text'] == 'I will go at dawn,')
    assert quote['source'] == 'verbatim' and quote['speaker'] == 'son'                  # the director knows who says it
    assert lines[0]['source'] == 'invented' and lines[0]['anchor'] is None and lines[0]['relabelled']
    assert lines[1]['source'] == 'invented' and 'KNOCK' in {x['text'] for x in lines}
    assert lines[0]['text'] == 'Up with you, sleeper.'                                  # an editor may not cut speech for nothing
    assert script['pages'][0]['panels'][0]['description'].startswith('Evening') or 'mill' in script['pages'][0]['panels'][0]['description'].casefold()


def test_a_quote_and_a_passage_the_model_never_letters_are_supplied_by_code():
    def spoil(p, r):
        if p['task'] == 'letter': r['panels'] = r['panels'][:3]
        if p['task'] == 'stage': r['panels'][4]['sources'] = []
    script = write(spoil=spoil)
    lines = [x for p in script['pages'][0]['panels'] for x in p['dialogue']]
    assert sum(x['text'] == 'I will go at dawn,' for x in lines) == 1
    assert any(x['kind'] == 'caption' and 'knocked at a large door' in x['text'] and x['source'] == 'adapted' for x in lines)
    assert scriptkit.verify(script) == []


def test_a_model_that_never_answers_fails():
    with pytest.raises(ValueError):
        sw.write_script(BRIEF, lambda p: '[]', medium='comic', pages=1, characters=['son'])


def test_times_are_fitted_to_the_page_and_the_passages_shown():
    anchors = [{'id': 'a1', 'kind': 'requirement', 'time': 'now'}, {'id': 'a2', 'kind': 'requirement', 'time': 'past'}]
    panels = [{'when': 'now', 'sources': ['a1']}, {'when': 'now', 'sources': ['a2']}, {'when': 'same_moment', 'sources': []}, {'when': 'future', 'sources': ['a1']}]
    pages.snap_times(panels, ['now', 'past', 'now'], anchors)
    assert [p['when'] for p in panels] == ['now', 'past', 'same_moment', 'now']


def test_names_and_long_lines_and_crowded_panels():
    cast = ['old father', 'bear chief', 'young prince', 'house elder']
    assert [pages.match_name(x, cast) for x in ('Father', 'the bear', 'Prince', 'old', 'nobody', None)] == ['old father', 'bear chief', 'young prince', 'old father', None, None]
    assert all(len(x.split()) <= 5 for x in pages.split_line('One two three four, five six seven eight nine ten eleven.', 5))
    crowd = [{'dialogue': list('abcde')}, {'dialogue': ['f']}, {'dialogue': []}]
    pages.spread(crowd, 3)
    assert [len(p['dialogue']) for p in crowd] == [3, 3, 0] and ''.join(x for p in crowd for x in p['dialogue']) == 'abcdef'


def test_a_story_that_opens_long_ago_is_not_a_flashback():
    assert [a['time'] for a in sw.extract_anchors(BRIEF) if a['kind'] == 'requirement'][0] == 'now'
    assert sw.extract_anchors('Ten years ago Joel left. Now he is back.')[0]['time'] == 'past'


def test_a_quote_cut_into_pieces_is_put_together_again():
    def spoil(p, r):
        if p['task'] == 'letter':
            r['panels'][3]['lines'][0].update(text='I will go', source='verbatim')
            r['panels'][4]['lines'].append({'speaker': 'son', 'text': 'go at dawn', 'kind': 'speech', 'source': 'verbatim', 'anchor': r['panels'][3]['lines'][0]['anchor']})
    script = write(spoil=spoil)
    texts = [x['text'] for p in script['pages'][0]['panels'] for x in p['dialogue']]
    assert texts.count('I will go at dawn,') == 1 and 'I will go' not in texts and 'go at dawn' not in texts


def test_unreadable_replies_count_as_tries_and_a_short_piece_of_a_quote_is_not_called_verbatim():
    calls = []
    def spoil(p, r):
        if p['task'] == 'letter':
            calls.append(1)
            r['panels'][1]['lines'].append({'speaker': 'son', 'text': 'at dawn', 'kind': 'speech', 'source': 'verbatim', 'anchor': r['panels'][3]['lines'][0]['anchor']})
            r['panels'] = r['panels'][:3]
    good = model(spoil=spoil)
    broken = lambda p: '{"panels": [' if p['task'] == 'letter' and p['attempt'] < 2 else good(p)
    script = sw.write_script(BRIEF, broken, medium='comic', pages=1)
    lines = [x for p in script['pages'][0]['panels'] for x in p['dialogue']]
    assert next(x for x in lines if x['text'] == 'at dawn')['source'] == 'adapted'
    assert sum(x['text'] == 'I will go at dawn,' for x in lines) == 1 and scriptkit.verify(script) == []


def test_every_request_carries_the_shape_of_its_answer():
    shapes = {}
    good = model()
    def keep(p):
        shapes[p['task']] = p['schema']
        return good(p)
    sw.write_script(BRIEF, keep, medium='comic', pages=1)
    assert set(shapes) >= {'director', 'outline', 'stage', 'letter', 'edit'}
    assert 'quotes' in shapes['director']['properties'] and all(s['properties'] for s in shapes.values())
    line = shapes['letter']['properties']['panels']['items']['properties']['lines']['items']['properties']
    assert line['speaker']['enum'] == ['miller', 'son', 'narrator'] and None in line['anchor']['enum']


def test_the_earlier_order_and_a_page_without_an_editor_can_be_asked_for():
    seen = []
    sw.write_script(BRIEF, model(seen=seen), medium='comic', pages=1, editor=False)
    assert 'edit' not in seen
    with pytest.raises(ValueError, match='flow must be'):
        sw.write_script(BRIEF, model(), medium='comic', pages=1, flow='sideways')


def test_an_edited_picture_keeps_its_opening_once():
    def spoil(p, r):
        if p['task'] == 'edit':
            r.update(cut=[], pictures=[{'panel': 1, 'description': 'The mill, evening. The miller shakes his son awake while the lantern swings above the straw.'}])
    first = write(spoil=spoil)['pages'][0]['panels'][0]['description']
    assert first == 'Medium shot. The mill, evening. The miller shakes his son awake while the lantern swings above the straw.'
