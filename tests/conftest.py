import pytest

from tracescript import scriptwriter


@pytest.fixture(autouse=True)
def words_first(request, monkeypatch):
    """The scripted models in these tests answer the words-first prompts. test_pages.py covers the default flow."""
    if request.module.__name__.rsplit('.')[-1] != 'test_pages':
        monkeypatch.setattr(scriptwriter, 'FLOW', 'words_first')
