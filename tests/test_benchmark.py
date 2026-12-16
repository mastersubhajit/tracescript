import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location('bench', Path(__file__).resolve().parents[1] / 'scripts' / 'benchmark_scripts.py')
bench = importlib.util.module_from_spec(spec); spec.loader.exec_module(bench)

BRIEF = {'id': 'b', 'medium': 'manga', 'pages': 1, 'characters': ['mei'], 'brief': 'Haru checks the board. Mei says "Look again."'}


def panel(*lines):
    return {'description': 'Haru at the board', 'dialogue': [{'text': t} for t in lines]}


def test_scores_come_from_the_text_and_a_changed_or_doubled_quote_fails():
    assert bench.score([[panel('Look again.')]], BRIEF)['quote_exactly_once'] == 1
    for lines in (('Look again!',), ('Look again.', 'Look again.'), ()):
        assert bench.score([[panel(*lines)]], BRIEF)['quote_exactly_once'] == 0
    s = bench.score([[panel('I am not on it.', 'I am not on it.')]], BRIEF)
    assert s['repeated_lines'] == 0.5 and s['pages_with_3_panels'] == 0 and 0 < s['brief_words_kept'] < 1


def test_a_method_that_fails_is_counted_not_hidden(tmp_path):
    result = bench.run_one('direct', BRIEF, lambda prompt: 'not json')
    assert result['produced'] == 0 and result['error'] and result['scores'] is None
    good = bench.run_one('direct', BRIEF, lambda prompt: json.dumps({'pages': [{'panels': [panel('Look again.')]}]}))
    table = bench.table([result, good])
    assert '| direct | 2 | 1 |' in table
