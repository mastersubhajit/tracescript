import io
import json
import urllib.request
import xml.dom.minidom

import pytest

from tracescript import cli, render, scriptkit
from tracescript import scriptwriter as sw
from tracescript.providers import OpenAICompatibleModel

BRIEF = 'Mei opens the trunk. Mei says "You knew." Ren leaves.'


def fake(prompt):
    if 'Plan exactly' in prompt['user']:
        return json.dumps({'pages': [{'beat': 'the trunk', 'pace': 'steady'}]})
    base = {'characters': [{'id': 'mei', 'emotion': 'shaken'}], 'sources': ['a1', 'a2', 'a4'], 'location': 'attic', 'time_of_day': 'night'}
    kinds = ['shout', 'whisper', 'weak', 'electronic', 'offpanel', 'thought', 'caption']
    lines = [{'speaker': 'mei', 'text': f'balloon number {i} <&>', 'kind': k, 'source': 'invented', 'anchor': None} for i, k in enumerate(kinds)]
    said = {'speaker': 'mei', 'text': 'You knew.', 'kind': 'speech', 'source': 'verbatim', 'anchor': 'a3'}
    boom = {'speaker': 'narrator', 'text': 'SLAM', 'kind': 'sfx', 'style': 'impact', 'sound': 'the lid', 'source': 'invented', 'anchor': None}
    return json.dumps({'panels': [{**base, 'description': 'the trunk', 'dialogue': [said, boom]},
                                  {**base, 'description': 'her face', 'dialogue': lines[:3]},
                                  {**base, 'description': 'the phone', 'dialogue': lines[3:6]},
                                  {**base, 'description': 'the door', 'dialogue': lines[6:]}]})


@pytest.fixture
def script():
    return scriptkit.write(BRIEF, fake, medium='manga', pages=1, characters=['mei'])


def test_the_screenplay_says_how_everything_looks_and_sounds(script):
    text = sw.to_screenplay(script)
    for expected in ('Setting: attic, night', 'SFX:** SLAM _[the lid, impact]_', 'MEI (whisper)', 'MEI (offpanel)', 'eye level'):
        assert expected in text, expected


def test_pages_are_drawn_as_valid_svg_with_every_balloon_escaped(script, tmp_path):
    [path] = render.save_pages(script, tmp_path)
    page = xml.dom.minidom.parse(str(path))
    words = ' '.join(t.firstChild.nodeValue for t in page.getElementsByTagName('text') if t.firstChild)
    assert 'SLAM' in words and 'You knew.' in words and '<&>' in words
    assert page.getElementsByTagName('ellipse') and page.getElementsByTagName('polygon')


def test_the_command_line_writes_verifies_and_draws(tmp_path, capsys):
    scriptkit.register('fake')(lambda name, **options: fake)
    brief = tmp_path / 'brief.txt'
    brief.write_text(BRIEF)
    out = tmp_path / 'out'
    assert cli.main(['write', str(brief), '--model', 'fake:x', '--characters', 'mei', '--pages', '1', '--out', str(out)]) == 0
    assert (out / 'pages' / 'page_1.svg').is_file() and (out / 'script.md').is_file()
    assert cli.main(['verify', str(out / 'scripts.jsonl')]) == 0
    assert cli.main(['draw', str(out / 'scripts.jsonl'), '--out', str(tmp_path / 'again')]) == 0
    assert cli.main(['write', str(brief), '--model', 'nobody:x', '--characters', 'mei']) == 1
    assert 'prefix' in capsys.readouterr().err


def test_hosted_models_take_keys_from_the_environment_only(monkeypatch):
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    with pytest.raises(ValueError, match='OPENAI_API_KEY'):
        OpenAICompatibleModel('m')
    monkeypatch.setenv('OPENAI_API_KEY', 'test-key')
    with pytest.raises(ValueError, match='plain http'):
        OpenAICompatibleModel('m', base_url='http://example.com/v1')
    sent = []

    def opened(request, timeout):
        sent.append(request)
        return io.BytesIO(json.dumps({'choices': [{'message': {'content': '{"ok": 1}'}}]}).encode())

    monkeypatch.setattr(urllib.request, 'urlopen', opened)
    assert scriptkit.load_model('gemini:x', base_url='https://host/v1') ({'system': 's', 'user': 'u'}) == '{"ok": 1}'
    assert sent[0].full_url == 'https://host/v1/chat/completions'


def test_a_directed_script_still_verifies_against_its_brief():
    brief = 'Mira opens the door. The house was Tom\'s.'
    ids = [a['id'] for a in sw.extract_anchors(brief)]
    direction = {'characters': ['mira'], 'sentences': {ids[1]: {'time': 'past', 'view': 'mira'}}}
    anchors = sw.extract_anchors(brief)
    sw.apply_direction(anchors, direction)
    saved = {'brief': brief, 'medium': 'manga', 'structure': 'auto', 'anchors': anchors, 'characters': ['mira'], 'pages': [], 'direction': direction}
    assert 'the anchors do not match the brief' not in scriptkit.verify(saved)
