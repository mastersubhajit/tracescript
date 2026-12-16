# Publishing to PyPI

Uses PyPI Trusted Publishing, so no token is stored anywhere. Publishing is permanent: a version number cannot be reused, even after a release is deleted.

## One time, by the owner

1. Make the GitHub repository public. PyPI shows the README, and its images and links point at this repository, so they only work once it is public. Make the Hugging Face Space public too, or the demo link 404s for others.
2. Sign in at https://pypi.org, open **Publishing** (https://pypi.org/manage/account/publishing/) and add a pending publisher: project `tracescript`, owner `mastersubhajit`, repository `tracescript`, workflow `publish.yml`, environment `pypi`.
3. For the dry run, do the same at https://test.pypi.org/manage/account/publishing/ (a separate account) with environment `testpypi`.
4. In the repository settings, under **Environments**, create `pypi` and `testpypi`. Adding yourself as a required reviewer on `pypi` makes every upload wait for your click.

## Dry run on TestPyPI

Actions → **publish** → **Run workflow**. It tests, builds, runs `twine check --strict` and uploads to TestPyPI. Then, in a fresh environment:

```bash
pip install -i https://test.pypi.org/simple/ tracescript
tracescript --help
```

## Each release

1. Set `__version__` in `src/tracescript/__init__.py` (the package reads its version from there) and `version` in `CITATION.cff`, and move the changelog's entries under the new version with today's date.
2. On GitHub, create a release with tag `v` plus that version, for example `v0.1.0`. The workflow checks that the tag matches, tests, builds and uploads to PyPI.

## Checking a build locally

```bash
pip install -e ".[test,release]"
python -m build
twine check --strict dist/*
```
