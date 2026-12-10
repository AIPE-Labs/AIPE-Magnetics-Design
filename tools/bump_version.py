#!/usr/bin/env python3
"""Set the package version everywhere it is written (maintainers, before a release).

    python tools/bump_version.py 0.4.1

Changes pyproject.toml, the package ``__version__``, both plugin manifests and marketplaces, ``aipe.yaml``, the install
commands and the version line of the README and docs, and renames the bundled evidence file and its two documents to the
new version. It does not write the changelog section and it does not regenerate the evidence: afterwards run

    python -m aipe_magnetics_design.cli.main verify --output reports/verification --update-bundled
    cp reports/verification/verification-report.md docs/verification-report-v<version>.md

and rewrite docs/release-verification-v<version>.md from what was executed.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def current_version() -> str:
    project = (ROOT / "pyproject.toml").read_text(encoding="utf-8").split("[project]", 1)[1]
    return re.search(r'^version\s*=\s*"([^"]+)"', project, re.MULTILINE).group(1)


def replace(path: str, old: str, new: str, *, required: bool = True) -> None:
    file = ROOT / path
    text = file.read_text(encoding="utf-8")
    if old not in text:
        if required:
            raise SystemExit(f"{path}: expected text not found: {old!r}")
        return
    file.write_text(text.replace(old, new), encoding="utf-8")


def main() -> int:
    if len(sys.argv) != 2 or not re.fullmatch(r"\d+\.\d+\.\d+", sys.argv[1]):
        print(__doc__)
        return 2
    old, new = current_version(), sys.argv[1]
    if old == new:
        print(f"version is already {new}")
        return 0
    replace("pyproject.toml", f'version = "{old}"', f'version = "{new}"')
    replace("src/aipe_magnetics_design/__init__.py", f'__version__ = "{old}"', f'__version__ = "{new}"')
    for manifest in (".agents/plugins/marketplace.json", ".claude-plugin/marketplace.json",
                     "plugins/claude/aipe-magnetics-design/.claude-plugin/plugin.json",
                     "plugins/codex/aipe-magnetics-design/.codex-plugin/plugin.json"):
        replace(manifest, f'"version": "{old}"', f'"version": "{new}"')
    replace("aipe.yaml", f"package: aipe-magnetics-design {old}", f"package: aipe-magnetics-design {new}")
    # quickstart: the install line and the documentation entry points name the release tag
    replace("aipe.yaml", f"AIPE-Magnetics-Design@v{old}", f"AIPE-Magnetics-Design@v{new}")
    replace("aipe.yaml", f"AIPE-Magnetics-Design/blob/v{old}/", f"AIPE-Magnetics-Design/blob/v{new}/")
    for name in ("aipe.yaml", "docs/demo-dab-10kw.md", "docs/verification.md"):
        for stem in ("evidence/v{}.json", "verification-report-v{}.md", "release-verification-v{}.md"):
            replace(name, stem.format(old), stem.format(new), required=False)
    for name in ("README.md", "docs/plugins.md", "docs/migration-v0.3.md"):
        replace(name, f"AIPE-Magnetics-Design.git@v{old}", f"AIPE-Magnetics-Design.git@v{new}")
    replace("README.md", f"- Version {old} (", f"- Version {new} (")
    replace("docs/verification.md", f"The bundled file for {old} is committed", f"The bundled file for {new} is committed", required=False)
    for source, target in ((f"src/aipe_magnetics_design/verification/evidence/v{old}.json", f"src/aipe_magnetics_design/verification/evidence/v{new}.json"),
                           (f"docs/verification-report-v{old}.md", f"docs/verification-report-v{new}.md"),
                           (f"docs/release-verification-v{old}.md", f"docs/release-verification-v{new}.md")):
        subprocess.run(["git", "mv", source, target], cwd=ROOT, check=True)
    print(f"{old} -> {new}. Next: add the CHANGELOG section, regenerate the evidence, rewrite docs/release-verification-v{new}.md.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
