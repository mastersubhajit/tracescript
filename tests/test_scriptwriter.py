import dataclasses
import itertools
import json

import pytest

from tracescript import scriptwriter as sw

# For rules that are about lines, not page layout: the same media with one-panel pages allowed.
ONE = {name: dataclasses.replace(medium, min_panels=1) for name, medium in sw.MEDIA.items()}
BRIEF = 'Lily finds the old letter. She says "You knew. All along." Charlie walks away in the rain.'


def line(text, source='invented', anchor=None, speaker='lily', kind='speech'):
    return {'speaker': speaker, 'text': text, 'kind': kind, 'source': source, 'anchor': anchor}


_PICTURES = itertools.count(1)


def panel(sources=(), *lines, when='now', size='medium', picture=None):
    return {'when': when, 'shot': 'close', 'size': size, 'description': picture or f'picture {next(_PICTURES)}', 'characters': [{'id': 'lily', 'emotion': 'tense'}],
            'sources': list(sources), 'dialogue': list(lines)}


def test_anchors_are_exact_spans_and_punctuation_inside_a_quote_does_not_split():
    anchors = sw.extract_anchors(BRIEF)
    assert all(BRIEF[a['start']:a['end']] == a['text'] for a in anchors)
    assert [a['kind'] for a in anchors] == ['requirement', 'requirement', 'quote', 'requirement']
    assert [a['text'] for a in anchors if a['kind'] == 'quote'] == ['You knew. All along.']


def test_the_checker_rejects_false_provenance_and_changed_user_words():
    anchors = sw.extract_anchors(BRIEF)
    quote = next(a for a in anchors if a['kind'] == 'quote')['id']
    check = lambda *p, wanted=(quote,): sw.check_page({'panels': list(p)}, list(wanted), anchors, ONE['manga'], ['lily'])
    assert check(panel((), line('You knew. All along.', 'verbatim', quote))) == []
    assert any('not the exact text' in e for e in check(panel((), line('You knew all along.', 'verbatim', quote))))
    assert any('cannot cite' in e for e in check(panel((), line('Hm.', 'invented', quote))))
    assert any('known anchor' in e for e in check(panel((), line('Hm.', 'adapted', 'a99'))))
    assert any('not 0' in e for e in check(panel([quote])))                      # claiming a quote is not lettering it
    assert any('registered character' in e for e in check(panel((), line('Hi', speaker='bob')), wanted=()))


def test_an_exact_quote_is_labelled_by_code_even_inside_quotation_marks():
    anchors = sw.extract_anchors(BRIEF)
    quote = next(a for a in anchors if a['kind'] == 'quote')['id']
    for written in ('You knew. All along.', '"You knew. All along."', '“You knew. All along.”'):
        page = {'panels': [panel((), line(written))]}
        assert sw.check_page(page, [quote], anchors, ONE['manga'], ['lily']) == []
        got = page['panels'][0]['dialogue'][0]
        assert (got['text'], got['source'], got['anchor'], got['relabelled']) == ('You knew. All along.', 'verbatim', quote, True)


def test_a_quote_cannot_be_lettered_twice_however_it_is_dressed():
    anchors = sw.extract_anchors(BRIEF)
    quote = next(a for a in anchors if a['kind'] == 'quote')['id']
    check = lambda *lines: sw.check_page({'panels': [panel((), x) for x in lines]}, [quote], anchors, ONE['manga'], ['lily'])
    # What a real model did: the quote once, then twice more with quotation marks around it, both called "adapted".
    page = {'panels': [panel((), line(x, 'adapted', quote)) for x in ('You knew. All along.', '"You knew. All along."', '"You knew. All along."')]}
    assert sw.check_page(page, [quote], anchors, ONE['manga'], ['lily']) == []                  # code drops the extra copies
    assert [len(x['dialogue']) for x in page['panels']] == [1, 0, 0] and len(page['removed']) == 2
    for copy in ('You knew all along.', '…you knew, all along!', 'Listen. You knew. All along. Admit it.'):
        assert any('repeats the user quote' in e for e in check(line('You knew. All along.'), line(copy, 'adapted', quote))), copy
    assert check(line('You knew. All along.'), line('All along, I thought you knew.', 'adapted', quote)) == []
    assert not sw._copies('There is no way.', 'No.')        # a very short quote inside a longer line is ordinary phrasing


def test_a_grounding_claim_that_cites_nothing_becomes_invented():
    page = {'panels': [panel((), line('Hm.', 'adapted'), line('Well.', 'verbatim'))]}
    assert sw.check_page(page, [], [], ONE['manga'], ['lily']) == []
    assert [(x['source'], x['relabelled']) for x in page['panels'][0]['dialogue']] == [('invented', True)] * 2


def test_the_two_media_have_different_balloon_budgets():
    long = panel((), line('word ' * 25))
    assert any('words' in e for e in sw.check_page({'panels': [long]}, [], [], ONE['manga'], ['lily']))
    assert sw.check_page({'panels': [long]}, [], [], ONE['comic'], ['lily']) == []


def beat(n):
    return panel(picture=f'quiet beat {n}')


def fake_model(anchors, fail_second_page=False, beats=('the letter', 'the rain')):
    """Plays the model: an outline, then each page. Records the prompts it was given."""
    ids = [a['id'] for a in anchors]
    seen = []
    pages = [[panel(ids[:2], line('You knew. All along.', 'verbatim', ids[2]), picture='the letter'), beat(1), beat(2)],
             [panel([ids[3]], picture='the rain'), beat(3), beat(4)]]

    def generate(prompt):
        seen.append(prompt['user'])
        if 'Plan exactly' in prompt['user']:
            return json.dumps({'pages': [{'beat': beat} for beat in beats]})
        n = 0 if 'Write page 1' in prompt['user'] else 1
        if fail_second_page and n == 1 and 'without these problems' not in prompt['user']:
            return json.dumps({'panels': [panel()]})
        return '```json\n' + json.dumps({'panels': pages[n]}) + '\n```'
    return generate, seen


def test_only_the_failing_page_is_rewritten_and_the_result_feeds_the_renderer():
    model, seen = fake_model(sw.extract_anchors(BRIEF), fail_second_page=True)
    script = sw.write_script(BRIEF, model, medium='manga', pages=2, characters=['lily'], polish=0, dialogue_first=False)
    assert len(seen) == 4 and sum('Write page 1' in s for s in seen) == 1
    report = sw.report(script)
    assert (report['verbatim'], report['invented']) == (1, 0)
    start, end = report['trace'][0]['span']
    assert BRIEF[start:end] == 'You knew. All along.'


def test_a_model_that_never_complies_fails_closed():
    with pytest.raises(ValueError, match='failed validation'):
        sw.write_script(BRIEF, lambda prompt: '[]', medium='comic', pages=1, characters=['lily'], attempts=2)


def test_the_runner_keeps_the_transcript_and_resumes(tmp_path):
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location('write_script', Path(__file__).resolve().parents[1] / 'scripts' / 'write_script.py')
    runner = importlib.util.module_from_spec(spec); spec.loader.exec_module(runner)
    briefs = tmp_path / 'b.jsonl'
    briefs.write_text(json.dumps({'id': 'one', 'brief': BRIEF, 'medium': 'manga', 'pages': 2, 'characters': ['lily']}) + '\n')
    model, _ = fake_model(sw.extract_anchors(BRIEF))
    args = ['--model', str(tmp_path / 'm'), '--briefs', str(briefs), '--out', str(tmp_path / 'out')]
    assert runner.main(args, load=lambda path, **kw: model) == 0
    assert len((tmp_path / 'out' / 'one' / 'transcript.jsonl').read_text().splitlines()) == 7      # thin pages get two more tries
    assert json.loads((tmp_path / 'out' / 'one' / 'script.json').read_text())['settings']['seed'] == 0
    assert '_(your words)_' in (tmp_path / 'out' / 'one' / 'script.md').read_text()
    assert runner.main(args, load=lambda path, **kw: lambda prompt: 1 / 0) == 0      # finished briefs are not generated again


def test_code_gives_every_anchor_one_page_and_keeps_a_quote_with_its_sentence():
    anchors = sw.extract_anchors(BRIEF)
    assert sw.assign_anchors(anchors, 2) == [['a1', 'a2', 'a3'], ['a4']]
    for pages in (1, 2, 3, 5):
        plan = sw.assign_anchors(anchors, pages)
        assert len(plan) == pages and sorted(sum(plan, [])) == ['a1', 'a2', 'a3', 'a4']
        assert any({'a2', 'a3'} <= set(ids) for ids in plan)
    assert all(sw.assign_anchors(anchors, 3))               # no empty page when there is enough to go round


def test_a_page_is_not_told_to_write_a_quote_that_belongs_to_another():
    beats = ('Lily reads. Lily: "You knew. All along."', 'She remembers: You knew. All along. Charlie leaves.')
    model, seen = fake_model(sw.extract_anchors(BRIEF), beats=beats)
    sw.write_script(BRIEF, model, medium='manga', pages=2, characters=['lily'])
    second = next(s for s in seen if 'Write page 2' in s)
    assert 'You knew' not in second.split('NEARBY BEATS:')[1].split('LINES SO FAR')[0]
    assert 'You knew' not in second.split('Write page 2:')[1].split('\n')[0]


def test_retries_are_numbered_and_stop_showing_the_rejected_answer():
    prompts = []
    with pytest.raises(ValueError):
        sw.write_script(BRIEF, lambda p: prompts.append(p) or '{"pages": "REJECTED"}', medium='manga', pages=2,
                        characters=['lily'], attempts=3)
    assert [p['attempt'] for p in prompts] == [0, 1, 2]
    assert 'REJECTED' in prompts[1]['user'] and 'REJECTED' not in prompts[2]['user']
    assert 'outline must have exactly 2 pages' in prompts[2]['user']


def test_ollama_gets_a_new_seed_for_each_retry(monkeypatch):
    import io
    import urllib.request
    from tracescript.local_model import OllamaModel
    sent = []

    class Opener:
        def open(self, request, timeout):
            sent.append(json.loads(request.data))
            return io.BytesIO(json.dumps({'message': {'content': '{}'}}).encode())

    monkeypatch.setattr(urllib.request, 'build_opener', lambda *handlers: Opener())
    model = OllamaModel('gemma3', seed=3)
    for attempt in (0, 2):
        model({'system': 's', 'user': 'u', 'attempt': attempt})
    assert [body['options']['seed'] for body in sent] == [3, 5]


# ---- story time and page craft ----------------------------------------------------------------------------------------
TIMED = ('Lily opens a letter. Ten years earlier, Charlie hid it. Lily says "I remember nothing." '
         'Meanwhile, Charlie waits in the rain.')


def test_the_briefs_own_wording_sets_story_times_and_quoted_words_do_not():
    anchors = sw.extract_anchors(TIMED)
    assert [a['time'] for a in anchors if a['kind'] == 'requirement'] == ['now', 'past', 'now', 'meanwhile']
    assert [a['time'] for a in anchors if a['kind'] == 'quote'] == ['now']          # "I remember nothing" is speech, not a jump
    assert sw.plan_times(anchors, sw.assign_anchors(anchors, 2)) == [['now', 'past'], ['now', 'meanwhile']]


def test_a_requested_structure_adds_the_jump_the_brief_does_not_have():
    anchors = sw.extract_anchors(BRIEF)
    two, one = sw.assign_anchors(anchors, 2), sw.assign_anchors(anchors, 1)
    assert sw.plan_times(anchors, two, 'flashback') == [['now'], ['past', 'now']]
    assert sw.plan_times(anchors, one, 'flashback') == [['now', 'past', 'now']]
    assert sw.plan_times(anchors, two, 'cold_open') == [['future', 'now'], ['now']]
    assert sw.plan_times(anchors, two, 'crosscut') == [['now'], ['now', 'meanwhile', 'now']]
    with pytest.raises(ValueError, match='forbids'):
        sw.plan_times(sw.extract_anchors(TIMED), [['a1', 'a2']], 'linear')


def test_relations_follow_from_story_times():
    whens = ['now', 'now', 'past', 'past', 'now', 'future', 'now', 'meanwhile', 'meanwhile', 'now', 'same_moment']
    assert sw.link_times(whens) == [(None, None), ('NEXT', 0), ('FLASHBACK', 1), ('NEXT', 2), ('NEXT', 1), ('FLASHFORWARD', 4),
                                    ('NEXT', 4), ('CONCURRENT', 6), ('NEXT', 7), ('NEXT', 6), ('PERSPECTIVE', 9)]
    assert sw.link_times(['future', 'now']) == [(None, None), ('FLASHBACK', 0)]        # a cold open jumps back to the story


def test_page_rules_cover_time_order_time_captions_and_sound_effects():
    check = lambda medium, panels, times: sw.check_page({'panels': panels}, [], [], ONE[medium], ['lily'], times)
    jump = [panel(), panel(when='past')]
    assert check('manga', jump, ['now', 'past']) == []                                 # manga: the dotted border carries it
    unmarked = [panel(), panel(when='past')]
    assert check('comic', unmarked, ['now', 'past']) == []                              # code supplies the time caption
    assert unmarked[1]['dialogue'][0] | {} == {'speaker': 'narrator', 'text': 'EARLIER.', 'kind': 'caption', 'source': 'invented', 'anchor': None, 'added': True}
    captioned = [panel(), panel((), line('TEN YEARS EARLIER', kind='caption', speaker='narrator'), when='past')]
    assert check('comic', captioned, ['now', 'past']) == []
    assert any('in this order' in e for e in check('manga', jump, ['past', 'now']))
    page = [panel((), line('Sfx: The paper is old and brittle.', kind='sfx'))]
    assert check('manga', page, ['now']) == [] and page[0]['dialogue'][0]['kind'] == 'caption' and page[0]['dialogue'][0]['rekinded']
    assert check('manga', [panel(), panel(when='past'), panel()], ['now', 'past']) == []         # coming back to the present is fine
    assert check('manga', [panel((), line('RUSTLE', kind='sfx'))], ['now']) == []


def test_a_speaker_is_drawn_in_the_panel_so_the_renderer_accepts_the_line():
    page = {'panels': [dict(panel((), line('Wait.', speaker='charlie')), characters=[])]}
    assert sw.check_page(page, [], [], ONE['manga'], ['lily', 'charlie']) == []
    assert page['panels'][0]['characters'] == [{'id': 'charlie'}]
    caption = {'text': 'NIGHT.', 'kind': 'caption', 'source': 'invented', 'anchor': None}   # no speaker key
    page = {'panels': [panel((), caption)]}
    assert sw.check_page(page, [], [], ONE['comic'], ['lily']) == [] and page['panels'][0]['dialogue'][0]['speaker'] == 'narrator'


def test_tiers_follow_panel_sizes():
    assert sw.tiers(['large', 'small', 'small', 'small', 'medium', 'medium']) == ([1, 3, 2], [2.0, 1.0, 1.3])
    assert sw.tiers(['medium', 'small', 'large']) == ([2, 1], [1.3, 2.0])



def test_a_page_is_several_new_pictures_and_no_line_is_written_twice():
    check = lambda panels, earlier=(): sw.check_page({'panels': panels}, [], [], sw.MEDIA['manga'], ['lily'], earlier=earlier)
    assert any('this page takes 3' in e for e in check([beat(1)]))
    first = [panel((), line('The rain blurred her memory.'), picture='Panel 1: the window'), beat(1), beat(2)]
    assert check(first) == [] and first[0]['description'] == 'the window'          # the "Panel 1:" label is dropped
    again = [panel((), line('The rain blurred her memory.'), picture='the window'), beat(3), beat(4)]
    errors = check(again, earlier=first)
    assert any('same picture' in e for e in errors) and any('already written' in e for e in errors)
    assert check([panel((), line('Lily!'), picture='x'), panel((), line('Lily!'), picture='y'), beat(5)]) == []    # a short cry may recur


# ---- more kinds of story time, splash pages, languages ----------------------------------------------------------------
def times_of(brief):
    return [a['time'] for a in sw.extract_anchors(brief) if a['kind'] == 'requirement']


def test_separate_flashbacks_dreams_and_loops_get_their_own_times():
    brief = ('Mio waits. Ten years ago she met Ren. He ran. Two days ago she lost the key. She dreams of the sea. '
             'Then the same morning repeats. Mio stands up.')
    assert times_of(brief) == ['now', 'past', 'now', 'past_2', 'dream', 'now', 'loop_2'] or times_of(brief)[-2:] == ['loop_2', 'loop_2']


@pytest.mark.parametrize('brief,expected', [
    ('ミオは手紙を読む。十年前、レンはそれを隠した。一方、レンは駅で待つ。', ['now', 'past', 'meanwhile']),
    ('Mio lee la carta. Hace diez años Ren la escondió. Mientras tanto, Ren espera.', ['now', 'past', 'meanwhile']),
    ('Mio lit la lettre. Il y a dix ans, Ren l’a cachée.', ['now', 'past']),
    ('미오는 편지를 읽는다. 예전에 렌이 숨겼다.', ['now', 'past']),
])
def test_time_words_in_other_languages(brief, expected):
    assert times_of(brief) == expected


def test_users_can_add_time_words_and_quotes_in_other_marks_are_found():
    assert [a['time'] for a in sw.extract_anchors('Rewind: she hid it.', {'past': [r'^rewind']}) if a['kind'] == 'requirement'] == ['past']
    for brief in ('Ren says «Run now» to Mio.', 'レンは「逃げて」と言う。', 'Ren sagt „Lauf weg“ laut.'):
        assert [a['kind'] for a in sw.extract_anchors(brief)].count('quote') == 1


def test_two_pasts_are_not_ordered_against_each_other_and_a_dream_is_outside_time():
    links = sw.link_times(['now', 'past', 'past_2', 'now', 'past', 'dream', 'now', 'loop_2'])
    assert links == [(None, None), ('FLASHBACK', 0), ('FLASHBACK', 0), ('NEXT', 0), ('NEXT', 1), (None, None), ('NEXT', 3), ('NEXT', 6)]
    assert sw.link_times(['past', 'past_2']) == [(None, None), (None, None)]


def test_requested_dreams_and_loops_and_splash_pages():
    anchors = sw.extract_anchors(BRIEF)
    plan = sw.assign_anchors(anchors, 2)
    assert sw.plan_times(anchors, plan, 'dream') == [['now'], ['dream', 'now']]
    assert sw.plan_times(anchors, plan, 'time_loop') == [['now'], ['loop_2']]
    assert sw.check_page({'panels': [panel()]}, [], [], sw.MEDIA['manga'], ['lily'], splash=True) == []
    assert any('splash' in e for e in sw.check_page({'panels': [beat(1), beat(2)]}, [], [], sw.MEDIA['manga'], ['lily'], splash=True))
    assert sw.page_schema(sw.MEDIA['manga'], [], ['lily'], ['now'], True)['properties']['panels']['maxItems'] == 1


def test_a_constrained_reply_cannot_get_the_time_order_wrong():
    schema = sw.page_schema(sw.MEDIA['manga'], ['a1'], ['lily'], ['future', 'now'])
    assert list(schema['properties']) == ['part1_future', 'part2_now']
    assert 'when' not in schema['properties']['part1_future']['items']['properties']
    bare = lambda n: {k: v for k, v in beat(n).items() if k != 'when'}
    page = {'part2_now': [bare(1), bare(2)], 'part1_future': [bare(3)]}
    assert sw.check_page(page, [], [], sw.MEDIA['manga'], ['lily'], ['future', 'now']) == []
    assert [p['when'] for p in page['panels']] == ['future', 'now', 'now']


def test_speech_by_the_narrator_is_a_caption():
    page = {'panels': [panel((), line('The rain fell all night.', speaker='narrator'))]}
    assert sw.check_page(page, [], [], ONE['comic'], ['lily']) == [] and page['panels'][0]['dialogue'][0]['kind'] == 'caption'


# ---- the library face -------------------------------------------------------------------------------------------------
def test_a_saved_script_verifies_and_an_edited_one_does_not(tmp_path):
    from tracescript import scriptkit
    model, _ = fake_model(sw.extract_anchors(BRIEF))
    script = scriptkit.write(BRIEF, model, medium='manga', pages=2, characters=['lily'], drafts=2)
    assert script['drafts'] == {'asked': 2, 'passed': 2}
    scriptkit.save_scripts([script], tmp_path / 's.jsonl')
    loaded = scriptkit.load_scripts(tmp_path / 's.jsonl')[0]
    assert scriptkit.verify(loaded) == []
    spoken = next(x for p in loaded['pages'] for panel in p['panels'] for x in panel['dialogue'])
    spoken['text'] = 'You knew all along.'                                   # someone edits the user's line by hand
    assert any('not the exact text' in p or 'repeats' in p for p in scriptkit.verify(loaded))


def test_the_html_view_marks_the_brief_and_links_lines_to_it():
    from tracescript import scriptkit
    model, _ = fake_model(sw.extract_anchors(BRIEF))
    page = scriptkit.visualize([scriptkit.write(BRIEF, model, medium='manga', pages=2, characters=['lily'])])
    assert 'data-a="a3"' in page and '<mark class="a2 a3">You knew. All along.</mark>' in page and '<script>' in page
    nasty = {'brief': '<img src=x onerror=alert(1)> waits.', 'anchors': sw.extract_anchors('<img src=x onerror=alert(1)> waits.')}
    assert '<img' not in scriptkit._marked_brief(nasty)


def test_models_are_named_by_provider_and_new_ones_can_be_registered():
    from tracescript import scriptkit
    scriptkit.register('fake')(lambda name, **options: lambda prompt: name)
    assert scriptkit.load_model('fake:hello')({}) == 'hello'
    with pytest.raises(ValueError, match='prefix'):
        scriptkit.load_model('gemma3')
    results = scriptkit.write_many([{'id': 'x', 'brief': BRIEF, 'medium': 'manga', 'pages': 1, 'characters': ['lily'], 'attempts': 1}],
                                   'fake:[]', max_workers=2)
    assert results[0]['id'] == 'x' and 'failed validation' in results[0]['error']


def test_the_transformers_backend_generates_from_a_tiny_checkpoint_on_disk(tmp_path):
    torch = pytest.importorskip('torch')
    transformers = pytest.importorskip('transformers')
    tokenizers = pytest.importorskip('tokenizers')
    from tracescript.local_model import LocalChatModel
    vocabulary = {w: i for i, w in enumerate(['<unk>', '<eos>', 'system', 'user', 'write', 'a', 'page'])}
    core = tokenizers.Tokenizer(tokenizers.models.WordLevel(vocabulary, unk_token='<unk>'))
    core.pre_tokenizer = tokenizers.pre_tokenizers.Whitespace()
    tokenizer = transformers.PreTrainedTokenizerFast(tokenizer_object=core, unk_token='<unk>', eos_token='<eos>')
    tokenizer.chat_template = "{% for m in messages %}{{ m['role'] }} {{ m['content'] }} {% endfor %}"
    tokenizer.save_pretrained(tmp_path)
    config = transformers.GPT2Config(vocab_size=len(vocabulary), n_positions=64, n_embd=8, n_layer=1, n_head=2,
                                     eos_token_id=1, bos_token_id=1)
    torch.manual_seed(0)
    transformers.GPT2LMHeadModel(config).save_pretrained(tmp_path)
    model = LocalChatModel(tmp_path, max_new_tokens=8, seed=1)
    prompt = {'system': 'write', 'user': 'a page', 'attempt': 0}
    assert model(prompt) == model(prompt)                                    # same seed, same reply
    with pytest.raises(ValueError, match='does not fit'):
        model({'system': 'write', 'user': 'page ' * 80})


def test_on_a_page_with_one_story_time_an_unusable_when_means_that_time():
    page = {'panels': [panel(when='morning')]}
    assert sw.check_page(page, [], [], ONE['manga'], ['lily'], ['past']) == [] and page['panels'][0]['when'] == 'past'


# ---- pacing, polyptychs and long books --------------------------------------------------------------------------------
def test_panel_count_follows_the_pacing_of_the_page():
    check = lambda count, pace: sw.check_page({'panels': [beat(i) for i in range(count)]}, [], [], sw.MEDIA['manga'], ['lily'], pace=pace)
    for pace, fine, wrong in (('splash', 1, 2), ('calm', 2, 4), ('steady', 4, 2), ('rush', 7, 4)):
        assert check(fine, pace) == [] and check(wrong, pace), pace
    items = sw.page_schema(sw.MEDIA['comic'], [], ['lily'], ['now'], pace='rush')['properties']['panels']
    assert (items['minItems'], items['maxItems']) == (5, 6)


def polyptych(*speakers, silent=()):
    panels = []
    for i, speaker in enumerate(speakers):
        p = panel((), *([] if i in silent else [line(f'I am the number {i} of us.', speaker=speaker)]), picture=f'sub {speaker} {i}')
        p['characters'], p['polyptych'] = [{'id': speaker}], True
        panels.append(p)
    return panels



def book_model():
    """A stand-in that plans whatever pages it is asked for and writes three new panels per page."""
    seen, count = [], itertools.count()

    def generate(prompt):
        seen.append(prompt['user'])
        if 'Plan exactly' in prompt['user']:
            wanted = prompt['schema']['properties']['pages']['maxItems']
            return json.dumps({'pages': [{'beat': f'event {next(count)}', 'pace': 'steady'} for _ in range(wanted)]})
        own = [a for a in ('a1', 'a2', 'a3', 'a4') if f'"id": "{a}"' in prompt['user'].split('ANCHORS FOR THIS PAGE')[1].split('\n')[0]]
        first = panel(own, *([line('You knew. All along.', 'verbatim', 'a3')] if 'a3' in own else []))
        return json.dumps({'panels': [first, panel(), panel()]})
    return generate, seen


def test_a_long_book_is_outlined_in_chunks_with_bounded_prompts_and_can_resume():
    model, seen = book_model()
    states = []
    script = sw.write_script(BRIEF, model, medium='manga', pages=40, characters=['lily'], polish=0, dialogue_first=False,
                             on_page=lambda state: states.append(json.loads(json.dumps(state))))
    outlines = [s for s in seen if 'Plan exactly' in s]
    pages = [s for s in seen if 'ANCHORS FOR THIS PAGE' in s]
    assert len(outlines) == 5 and len(pages) == 40 and len(script['pages']) == 40
    assert max(map(len, pages)) < 1.5 * len(pages[5]) and max(map(len, outlines)) < 2 * len(outlines[1])
    model, again = book_model()
    resumed = sw.write_script(BRIEF, model, medium='manga', pages=40, characters=['lily'], resume=states[29], polish=0, dialogue_first=False)
    assert len(again) == 10 and len(resumed['pages']) == 40          # no outline again, only the ten missing pages


# ---- art direction, balloons, screenplays -----------------------------------------------------------------------------
SCREENPLAY = """INT. ATTIC - NIGHT
Mei opens the trunk.
MEI (whisper): You knew. All along.
REN (off): I had to.
SFX: CREAK
CAPTION: Three days passed."""


def test_a_screenplay_keeps_each_line_its_speaker_and_how_it_is_said():
    anchors = sw.extract_anchors(SCREENPLAY)
    quotes = [(a['text'], a['speaker'], a.get('kind_hint')) for a in anchors if a['kind'] == 'quote']
    assert quotes == [('You knew. All along.', 'mei', 'whisper'), ('I had to.', 'ren', 'offpanel'), ('CREAK', 'sfx', 'sfx'),
                      ('Three days passed.', 'narrator', 'caption')]
    assert all(SCREENPLAY[a['start']:a['end']] == a['text'] for a in anchors)
    page = {'panels': [panel((), line(t, speaker='ren')) for t, _, _ in quotes]}
    sw.settle(page, anchors, [a['id'] for a in anchors], ['mei', 'ren'])
    got = [(x['speaker'], x['kind']) for p in page['panels'] for x in p['dialogue']]
    assert got == [('mei', 'whisper'), ('ren', 'offpanel'), ('narrator', 'sfx'), ('narrator', 'caption')]
    assert [a['kind'] for a in sw.extract_anchors('Note: bring the key.')] == ['requirement']


def test_art_direction_is_defaulted_described_and_drawn_into_the_prompt():
    p = panel((), line('CREAK', kind='sfx'))
    p.update(camera='sideways', location='attic', time_of_day='night', effects=['rain', 'rain', 'nonsense'], mood='tense')
    page = {'panels': [p]}
    assert sw.check_page(page, [], [], ONE['manga'], ['lily']) == []
    got = page['panels'][0]
    assert (got['camera'], got['effects'], got['transition']) == ('eye_level', ['rain'], 'action')
    assert got['dialogue'][0]['style'] == 'soft' and 'attic. night' in sw.art_prompt(got) and 'CREAK' not in sw.art_prompt(got)
    keys = sw.page_schema(sw.MEDIA['manga'], [], ['lily'])['properties']['panels']['items']['properties']
    assert {'camera', 'transition', 'location', 'time_of_day', 'lighting', 'mood', 'effects'} <= set(keys)
    for kind in ('weak', 'electronic', 'offpanel'):
        assert sw.LETTERING[kind][1] in {'auto', 'oval', 'rounded', 'rectangle', 'cloud', 'burst', 'whisper'}


def test_the_page_count_can_follow_the_story():
    assert sw.suggest_pages(sw.extract_anchors(BRIEF)) == 1
    assert sw.suggest_pages(sw.extract_anchors(' '.join(f'Thing {i} happens.' for i in range(14)))) == 5


# ---- thin pages are retried, never failed -----------------------------------------------------------------------------
def test_a_thin_page_is_tried_again_and_the_best_valid_one_is_kept():
    tries = []

    def model(prompt):
        if 'Plan exactly' in prompt['user']:
            return json.dumps({'pages': [{'beat': 'b', 'talk': ['she asks why', 'he answers'], 'pace': 'steady'}]})
        tries.append(prompt['user'])
        return json.dumps({'panels': [panel(['a1', 'a2', 'a4'], line('You knew. All along.', 'verbatim', 'a3')), panel(), panel()]})
    script = sw.write_script(BRIEF, model, medium='manga', pages=1, characters=['lily'], dialogue_first=False)
    assert len(tries) == 3 and 'CONVERSATION on this page' in tries[0] and 'she asks why' in tries[0]
    assert 'only 1 pieces of lettering' in tries[1]
    report = sw.report(script)
    assert report['style_shortfalls'] == 2 and report['craft']['silent_panel_share'] == 0.67


def test_a_full_conversation_has_no_gaps_and_narration_that_copies_the_brief_is_one():
    anchors = sw.extract_anchors(BRIEF)
    talk = [panel((), line('Why did you come here?'), line('...')), panel((), line('To find you.', speaker='charlie'), line('TAP', kind='sfx')),
            panel((), line('Liar.'), line('Maybe.', speaker='charlie'))]
    assert sw.craft_gaps({'panels': talk}, anchors, sw.MEDIA['manga'], 'steady') == []
    copied = [panel((), line('Charlie walks away in the rain.', kind='caption', speaker='narrator'))]
    assert any('repeats the brief' in g for g in sw.craft_gaps({'panels': copied}, anchors, sw.MEDIA['manga'], 'splash'))
    assert sw.LETTERING['screen'] == ('unboxed', 'rectangle')


# ---- the conversation first, then the panels --------------------------------------------------------------------------
def test_dialogue_is_written_first_and_staging_cannot_lose_or_reorder_it():
    said = ['Where am I?', 'You knew. All along.', 'Knew what?', 'Do not pretend.', '...', 'I had to.']
    seen = []

    def model(prompt):
        seen.append(prompt['user'])
        if 'Plan exactly' in prompt['user']:
            return json.dumps({'pages': [{'beat': 'b', 'talk': ['she asks', 'he answers', 'she doubts'], 'pace': 'calm'}]})
        if 'Write only the conversation' in prompt['user']:
            return json.dumps({'lines': [line(t) for t in said]})
        boom = line('TAP', kind='sfx', speaker='narrator')
        return json.dumps({'panels': [dict(panel(['a1', 'a2', 'a4']), lines=[3, 0]), dict(panel((), boom), lines=[1]), panel()]})
    script = sw.write_script(BRIEF, model, medium='manga', pages=1, characters=['lily'], polish=0)
    page = script['pages'][0]
    assert page['pace'] == 'steady'                                     # three talking points will not fit a calm page
    spoken = [x['text'] for p in page['panels'] for x in p['dialogue'] if x['kind'] != 'sfx']
    assert spoken == said and any(x['text'] == 'TAP' for p in page['panels'] for x in p['dialogue'])
    assert sw.report(script)['verbatim'] == 1 and len(seen) == 3 and 'THE DIALOGUE IS ALREADY WRITTEN' in seen[2]


def test_a_conversation_cannot_tell_what_a_later_page_shows():
    anchors = [dict(id='a1', kind='requirement', text='Yuina wakes in a white hall.'),
               dict(id='a2', kind='requirement', text='Her family can be summoned by friendly gods.')]
    ahead = sw.later_words(anchors, ['a2'], ['yuina'])
    early = {'lines': [line('Where am I?'), line('Can gods bring my family?')]}
    ok = {'lines': [line('Where am I?'), line('Is this a hall?')]}
    assert any('later page' in e for e in sw.check_talk(early, anchors, ['a1'], sw.MEDIA['manga'], 2, ['lily'], ahead))
    mixed = {'lines': [line('Where am I?'), line('Can gods bring my family?'), line('I was asleep. ' * 8)]}
    assert sw.check_talk(mixed, anchors, ['a1'], sw.MEDIA['manga'], 3, ['lily'], ahead) == []
    assert mixed['dropped'] == ['Can gods bring my family?'] and len(mixed['lines']) == 3
    assert all(len(x['text'].split()) <= 18 for x in mixed['lines'])
    assert sw.check_talk(ok, anchors, ['a1'], sw.MEDIA['manga'], 2, ['lily'], ahead) == []


def test_a_line_wrongly_called_the_users_words_is_relabelled_but_a_changed_quote_is_not():
    anchors = [dict(id='a1', kind='requirement', text='Yuina wakes.'), dict(id='a2', kind='quote', text='You knew.')]
    page = {'panels': [{'dialogue': [line('Where am I?', 'verbatim', 'a1'), line('You know.', 'verbatim', 'a2')]}]}
    sw.settle(page, anchors, ['a1', 'a2'], ['lily'])
    first, second = page['panels'][0]['dialogue']
    assert first['source'] == 'adapted' and first['relabelled'] and second['source'] == 'verbatim'


# ---- the director -----------------------------------------------------------------------------------------------------
def test_the_director_finds_the_cast_and_time_and_the_users_words_win():
    brief = 'Mira opens the door. Tom was a child in that house. Ten years ago the roof burned. Outside, Lena waits.'
    ids = [a['id'] for a in sw.extract_anchors(brief)]

    def model(prompt):
        rows = [{'id': ids[0], 'time': 'now', 'viewpoint': 'Mira'}, {'id': ids[1], 'time': 'past', 'viewpoint': 'Tom'},
                {'id': ids[2], 'time': 'dream', 'viewpoint': 'none'}, {'id': ids[3], 'time': 'meanwhile', 'viewpoint': 'Lena'}]
        return json.dumps({'characters': [{'name': n, 'look': 'tall'} for n in ('Mira', 'Tom', 'Lena', 'narrator', 'mira')], 'sentences': rows})
    found = sw.direct(brief, model)
    assert found['characters'] == ['mira', 'tom', 'lena'] and found['sentences'][ids[0]]['view'] == 'mira'
    anchors = sw.extract_anchors(brief)
    sw.apply_direction(anchors, found)
    assert [a['time'] for a in anchors] == ['now', 'past', 'past', 'meanwhile']        # "ten years ago" stays a flashback
    linear = sw.extract_anchors(brief)
    sw.apply_direction(linear, found, 'linear')
    assert [a['time'] for a in linear] == ['now', 'now', 'past', 'now']


def test_a_story_needs_no_cast_and_no_page_count_and_neither_is_capped():
    cast = [f'person{n}' for n in range(30)]
    brief = ' '.join(f'Person{n} arrives at the hall.' for n in range(30))
    seen = []

    def model(prompt):
        seen.append(prompt['user'])
        if 'as its director' in prompt['user']:
            part = json.loads(prompt['user'].split('SENTENCES: ')[1].split('\n')[0])
            first = int(part[0]['id'][1:]) - 1
            return json.dumps({'characters': [{'name': c, 'look': ''} for c in cast[first:first + len(part)]],
                               'sentences': [{'id': a['id'], 'time': 'now', 'viewpoint': 'none'} for a in part]})
        raise RuntimeError('stop after the director')
    with pytest.raises(RuntimeError):
        sw.write_script(brief, model, medium='manga', structure='linear')
    assert sum('as its director' in x for x in seen) == 2 and '10 pages' in seen[-1] and 'person29' in seen[-1]


def test_a_conversation_that_cannot_be_staged_is_given_up_and_repeats_are_dropped_early():
    def model(prompt):
        user = prompt['user']
        if 'Plan exactly' in user:
            return json.dumps({'pages': [{'beat': 'b', 'talk': ['she asks', 'he answers'], 'pace': 'steady'}]})
        if 'Write only the conversation' in user:
            return json.dumps({'lines': [line(f'Where is number {n}?') for n in range(8)]})
        if 'THE DIALOGUE IS ALREADY WRITTEN' in user:
            return json.dumps({'panels': []})
        return json.dumps({'panels': [panel(['a1', 'a2', 'a4'], line('You knew. All along.', 'verbatim', 'a3')), panel(), panel()]})
    script = sw.write_script(BRIEF, model, medium='manga', pages=1, characters=['lily'], polish=0, attempts=2)
    assert len(script['pages'][0]['panels']) == 3
    reply = {'lines': [line('We said this already.'), line('Something new here.'), line('And one more.')]}
    before = [panel((), line('We said this already.'))]
    assert sw.check_talk(reply, [], [], sw.MEDIA['manga'], 3, ['lily'], before=before) == []
    assert [x['text'] for x in reply['lines']] == ['Something new here.', 'And one more.']


def test_a_line_repeated_on_every_try_is_removed_instead_of_failing_the_book():
    def model(prompt):
        user = prompt['user']
        if 'Plan exactly' in user:
            return json.dumps({'pages': [{'beat': f'b{n}', 'pace': 'steady'} for n in range(2)]})
        own = [a for a in ('a1', 'a2', 'a3', 'a4') if f'"id": "{a}"' in user.split('ANCHORS FOR THIS PAGE')[1].split('\n')[0]]
        said = [line('You knew. All along.', 'verbatim', 'a3')] if 'a3' in own else []
        first = 'PAGE 1 OF' in user
        return json.dumps({'panels': [dict(panel(own, *said), description=f'{first} one'),
                                      dict(panel((), line('Come and see the world.')), description=f'{first} two'),
                                      dict(panel(), description=f'{first} three')]})
    script = sw.write_script(BRIEF, model, medium='manga', pages=2, characters=['lily'], polish=0, dialogue_first=False, attempts=2)
    assert script['pages'][1]['removed'] == ['Come and see the world.'] and len(script['pages']) == 2
