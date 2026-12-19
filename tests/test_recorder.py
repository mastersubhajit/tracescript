import json

import pytest

from tracescript import recorder
from tracescript import scriptwriter as sw
from test_scriptwriter import BRIEF, fake_model


def test_records_carry_the_task_and_the_checkers_verdict(tmp_path):
    model, _ = fake_model(sw.extract_anchors(BRIEF), fail_second_page=True)
    path = tmp_path / 'calls.jsonl'
    with recorder.Recorder(model, path, source='Qwen/Qwen3.5-27B') as wrapped:
        sw.write_script(BRIEF, wrapped, medium='manga', pages=2, characters=['lily'], polish=0, dialogue_first=False)
    records = recorder.load(path)
    assert [r['task'] for r in records] == ['outline', 'page', 'page', 'page']
    assert [r['accepted'] for r in records] == [True, True, False, True]
    assert records[2]['problems'] and records[3]['attempt'] == 1
    rows = recorder.training_rows(path)
    assert len(rows) == 3 and [m['role'] for m in rows[0]['messages']] == ['system', 'user', 'assistant']
    assert len(recorder.training_rows(path, first_try_only=True)) == 2
    assert len(recorder.training_rows(path, tasks=('page',))) == 2


def test_keep_accepted_writes_only_answers_that_passed(tmp_path):
    model, _ = fake_model(sw.extract_anchors(BRIEF), fail_second_page=True)
    path = tmp_path / 'calls.jsonl'
    with recorder.Recorder(model, path, source='qwen3.5-9b', keep='accepted') as wrapped:
        sw.write_script(BRIEF, wrapped, medium='manga', pages=2, characters=['lily'], polish=0, dialogue_first=False)
    assert all(r['accepted'] for r in recorder.load(path)) and len(recorder.load(path)) == 3


@pytest.mark.parametrize('source', ['anthropic:claude-opus-5-5', 'claude-sonnet-5-5', 'openai:gpt-5', 'gemini-3-pro', 'GPT-4o'])
def test_services_that_forbid_training_never_become_training_rows(tmp_path, source):
    model, _ = fake_model(sw.extract_anchors(BRIEF))
    path = tmp_path / 'calls.jsonl'
    with recorder.Recorder(model, path, source=source) as wrapped:
        sw.write_script(BRIEF, wrapped, medium='manga', pages=2, characters=['lily'], polish=0, dialogue_first=False)
    assert recorder.load(path) and recorder.training_rows(path) == []


def test_a_source_must_be_named(tmp_path):
    with pytest.raises(ValueError):
        recorder.Recorder(lambda prompt: '{}', tmp_path / 'x.jsonl', source='')


def test_scriptkit_drafts_still_pass_the_verdict_through(tmp_path):
    from tracescript import scriptkit
    model, _ = fake_model(sw.extract_anchors(BRIEF))
    path = tmp_path / 'calls.jsonl'
    with recorder.Recorder(model, path, source='qwen') as wrapped:
        scriptkit.write(BRIEF, wrapped, medium='manga', pages=2, characters=['lily'], polish=0, dialogue_first=False, drafts=2)
    assert all(r['accepted'] is not None for r in recorder.load(path))


def test_the_command_line_records_with_the_model_name_as_source(tmp_path):
    from tracescript import cli, scriptkit
    model, _ = fake_model(sw.extract_anchors(BRIEF))
    scriptkit.register('fakerec')(lambda name, **options: model)
    brief = tmp_path / 'brief.txt'
    brief.write_text(BRIEF)
    path = tmp_path / 'calls.jsonl'
    code = cli.main(['write', str(brief), '--model', 'fakerec:Qwen/Qwen3.5-9B', '--pages', '2', '--characters', 'lily',
                     '--out', str(tmp_path / 'out'), '--record', str(path)])
    records = recorder.load(path)
    assert records and {r['source'] for r in records} == {'Qwen/Qwen3.5-9B'}
    assert code in (0, 1)


def test_threads_sharing_a_recorder_keep_their_own_verdicts(tmp_path):
    from tracescript import scriptkit
    model, _ = fake_model(sw.extract_anchors(BRIEF), fail_second_page=True)
    path = tmp_path / 'calls.jsonl'
    jobs = [{'id': str(i), 'brief': BRIEF, 'medium': 'manga', 'pages': 2, 'characters': ['lily'], 'polish': 0,
             'dialogue_first': False} for i in range(6)]
    with recorder.Recorder(model, path, source='qwen') as wrapped:
        results = scriptkit.write_many(jobs, wrapped, max_workers=3)
    assert all('script' in r for r in results)
    records = recorder.load(path)
    assert len(records) == 24 and sum(r['accepted'] is False for r in records) == 6
