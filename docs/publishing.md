# Publishing to PyPI
Uses PyPI Trusted Publishing, so no token is stored anywhere. Publishing is permanent: a version number cannot be reused.

One time, by the owner:
1. Make the GitHub repository public when you are ready.
2. Sign in at https://pypi.org, open **Publishing** (https://pypi.org/manage/account/publishing/) and add a pending publisher: project `tracescript`, your GitHub user, repository `tracescript`, workflow `publish.yml`, environment `pypi`.
3. In the repository settings create an environment named `pypi`.

Each release:
1. Set the version in `pyproject.toml` and `src/tracescript/__init__.py`, update `CHANGELOG.md`.
2. On GitHub create a release with tag `v0.1.0`. The workflow tests, builds and uploads.
