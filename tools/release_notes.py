"""Version and release notes for the release workflow.

    python tools/release_notes.py            # print the version in pyproject.toml
    python tools/release_notes.py NOTES.md   # also write that version's changelog section

Exits with status 1 when CHANGELOG.md has no section for the version.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def project_version(pyproject: str) -> str:
    project = pyproject.split("[project]", 1)[1].split("\n[", 1)[0]
    return re.search(r'^version\s*=\s*"([^"]+)"', project, re.MULTILINE).group(1)


def changelog_section(changelog: str, version: str) -> str | None:
    """Body of the ``## <version>`` section, without its heading; None when absent or empty."""
    match = re.search(rf"^## {re.escape(version)}(?:[ \t][^\n]*)?\n(.*?)(?=^## |\Z)", changelog,
                      re.MULTILINE | re.DOTALL)
    body = match.group(1).strip() if match else ""
    return body + "\n" if body else None


def main() -> int:
    version = project_version((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    print(version)
    if len(sys.argv) > 1:
        notes = changelog_section((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), version)
        if notes is None:
            print(f"CHANGELOG.md has no section for {version}", file=sys.stderr)
            return 1
        Path(sys.argv[1]).write_text(notes, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
