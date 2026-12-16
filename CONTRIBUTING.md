# Contributing
```bash
git clone https://github.com/mastersubhajit/tracescript && cd tracescript
python -m venv .venv && . .venv/bin/activate
pip install -e ".[test]" && pytest
```
- Every behaviour needs a test that uses a stand-in model, so tests run without a GPU or a key.
- A rule the code enforces must not depend on the model's own claim about its output.
- Never log or store API keys.
