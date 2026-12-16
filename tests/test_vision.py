import pytest

import tracescript
from tracescript import scriptkit, tools as tt
from tracescript.vision import BOXED_KINDS, check_page, reading_order, shot_from_boxes, shot_phrase


def _script():
    """A two-panel manga page and a one-panel comic page, written by hand so each check has a known answer."""
    def panel(shot, cast, kinds):
        return {'shot': shot, 'camera': 'low_angle', 'description': 'x', 'characters': [{'id': c, 'emotion': ''} for c in cast],
                'dialogue': [{'speaker': cast[0] if cast else 'n', 'text': 't', 'kind': k} for k in kinds]}
    return {'medium': 'manga', 'pages': [
        {'panels': [panel('close', ['mei'], ['speech', 'sfx']), panel('wide', ['mei', 'ren'], ['caption', 'whisper', 'screen'])]},
        {'panels': [panel('establishing', [], [])]}]}


def test_shot_phrase_is_the_art_prompt_opening():
    assert shot_phrase('extreme_close', 'birds_eye') == 'extreme close shot, birds eye'
    assert shot_phrase('close') == 'close shot' and shot_phrase('nonsense', 'low_angle') == ''
    panel = {'shot': 'close', 'camera': 'low_angle', 'description': 'Mei looks up.', 'characters': []}
    assert tracescript.art_prompt(panel).startswith(shot_phrase('close', 'low_angle') + '. ')


def test_shot_from_boxes_grows_with_the_subject():
    frame = [0, 0, 100, 100]
    assert shot_from_boxes(frame, []) == 'establishing'
    assert shot_from_boxes(frame, [[45, 80, 50, 90]]) == 'establishing'
    assert shot_from_boxes(frame, [[40, 60, 50, 90]]) == 'wide'
    assert shot_from_boxes(frame, [[30, 10, 50, 95]]) == 'medium'
    assert shot_from_boxes(frame, [[10, 10, 80, 100]]) == 'close'
    assert shot_from_boxes(frame, [[0, 0, 100, 100]]) == 'extreme_close'
    assert shot_from_boxes(frame, [[30, 10, 50, 95]], [[20, 20, 60, 60]]) == 'close'
    assert shot_from_boxes([0, 0, 0, 10], []) is None


def test_reading_order_follows_the_medium():
    boxes = [[0.5, 0, 1, 0.5], [0, 0, 0.5, 0.5], [0, 0.5, 1, 1]]
    assert reading_order(boxes, 'ltr') == [1, 0, 2]
    assert reading_order(boxes, 'rtl') == [0, 1, 2]


def test_a_page_that_matches_its_script_passes():
    detections = {'panel': [[0, 0, 500, 500], [500, 0, 1000, 500]],          # manga: right panel first
                  'character': [[550, 50, 950, 480], [100, 300, 160, 460], [300, 320, 350, 470]],
                  'face': [[600, 80, 800, 260], [110, 300, 140, 330]],
                  'text': []}
    report = check_page(_script(), detections, page=1, size=(1000, 1000))
    assert report['ok'], report['problems']
    assert report['score'] == 1.0 and [p['characters'] for p in report['panels']] == [1, 2]
    assert {c['check'] for c in report['checks']} == {'panels', 'characters', 'faces', 'stray_text', 'shot'}


def test_mismatches_are_named_per_panel():
    detections = {'panel': [[0, 0, 0.5, 0.5], [0.5, 0, 1, 0.5]], 'character': [[0.1, 0.1, 0.2, 0.2]],
                  'text': [[0.6, 0.1, 0.7, 0.2]], 'balloon': [[0.6, 0.1, 0.7, 0.2]]}
    report = check_page(_script(), detections, page=1)
    assert not report['ok'] and 0 < report['score'] < 1
    assert 'panel 1: characters expected 1, found 0' in report['problems']
    assert 'panel 1: stray_text expected 0, found 1' in report['problems']
    lettered = check_page(_script(), detections, page=1, lettered=True)
    boxed = [c for c in lettered['checks'] if c['check'] == 'balloons']
    assert [c['expected'] for c in boxed] == [1, 2] and 'stray_text' not in {c['check'] for c in lettered['checks']}
    assert 'sfx' not in BOXED_KINDS and 'screen' not in BOXED_KINDS


def test_wrong_panel_count_skips_per_panel_checks_and_bad_input_is_refused():
    report = check_page(_script(), {'panel': [[0, 0, 1, 1]], 'character': []}, page=1)
    assert report['checks'] == [{'check': 'panels', 'panel': None, 'expected': 2, 'found': 1, 'ok': False}]
    assert any('skipped' in p for p in report['problems'])
    assert check_page(_script(), {'character': []}, page=2)['ok']             # one panel: the page is the frame
    with pytest.raises(ValueError):
        check_page(_script(), {'panel': []}, page=3)
    with pytest.raises(ValueError):
        check_page(_script(), {'speech': []})
    with pytest.raises(ValueError):
        check_page(_script(), {'panel': [[0, 0, 500, 500]]})                  # pixels without a size


def test_check_page_is_a_tool():
    result = tt.call('check_page', {'script': _script(), 'detections': '{"character": []}', 'page': 2})
    assert result['ok'] and result['score'] == 1.0
