"""Build tracescript-<version>.mcpb, a one-click Claude Desktop extension (MCP Bundle, uv runtime).

    python scripts/build_mcpb.py [OUTPUT_DIR]

The bundle is written to OUTPUT_DIR (default ``dist``). The publish workflow passes ``build`` so the bundle stays out of
``dist`` and is never sent to PyPI. The bundle holds the package source and pyproject.toml; Claude Desktop installs the
dependencies with uv. The manifest's version is set from tracescript.__version__.
"""
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / 'integrations' / 'claude-desktop'
FILES = ['pyproject.toml', 'README.md', 'LICENSE']


def main() -> int:
    version = re.search(r"__version__ = '([^']+)'", (ROOT / 'src/tracescript/__init__.py').read_text()).group(1)
    manifest = json.loads((HERE / 'manifest.json').read_text())
    manifest['version'] = version
    out = ROOT / (sys.argv[1] if len(sys.argv) > 1 else 'dist') / f'tracescript-{version}.mcpb'
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr('manifest.json', json.dumps(manifest, indent=2) + '\n')
        bundle.write(HERE / 'icon.png', 'icon.png')
        for name in FILES:
            bundle.write(ROOT / name, name)
        for path in sorted((ROOT / 'src' / 'tracescript').rglob('*')):
            if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc':
                bundle.write(path, path.relative_to(ROOT).as_posix())
    print(out)
    return 0


if __name__ == '__main__':
    sys.exit(main())
