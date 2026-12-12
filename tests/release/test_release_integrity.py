"""Release-level consistency: versions, manifest paths, licence declarations, legacy artefacts untouched."""

from __future__ import annotations

import hashlib
import json
import re
import tomllib_shim  # noqa: F401  (see conftest: provides tomllib on Python 3.10)
from pathlib import Path

import pytest
import yaml

from aipe_magnetics_design import __version__

ROOT = Path(__file__).resolve().parents[2]


def _toml(path: Path) -> dict:
    import tomllib_shim as shim
    return shim.loads(path.read_text(encoding="utf-8"))


def test_versions_agree_everywhere():
    assert _toml(ROOT / "pyproject.toml")["project"]["version"] == __version__
    for manifest in (ROOT / "plugins/claude/aipe-magnetics-design/.claude-plugin/plugin.json",
                     ROOT / "plugins/codex/aipe-magnetics-design/.codex-plugin/plugin.json"):
        assert json.loads(manifest.read_text(encoding="utf-8"))["version"] == __version__
    for marketplace in (ROOT / ".claude-plugin/marketplace.json", ROOT / ".agents/plugins/marketplace.json"):
        data = json.loads(marketplace.read_text(encoding="utf-8"))
        assert data["plugins"][0]["version"] == __version__
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"## {__version__}" in changelog
    manifest = yaml.safe_load((ROOT / "aipe.yaml").read_text(encoding="utf-8"))
    assert manifest["extensions"]["aipe.magnetics"]["package"] == f"aipe-magnetics-design {__version__}"


def test_manifest_documentation_and_evidence_paths_exist():
    manifest = yaml.safe_load((ROOT / "aipe.yaml").read_text(encoding="utf-8"))
    for ref in manifest["documentation"] + manifest["validation"]["evidence"]:
        if ref.startswith("https://"):
            continue
        assert (ROOT / ref).exists(), f"aipe.yaml references missing path {ref}"
    assert manifest["license"] == "MIT"
    assert manifest["compatibility"]["integration"] == "native"
    standalone = manifest["extensions"]["aipe.magnetics"]["standalone_operation"]
    assert not any(standalone.values()), "standalone operation must not require orchestrator, registry, experts, commercial software or LLM keys"


def test_no_api_keys_or_cloud_endpoints_in_package():
    pattern = re.compile(r"(sk-[A-Za-z0-9]{16,}|api[_-]?key\s*=\s*['\"][A-Za-z0-9]{8,}|https://api\.(openai|anthropic)\.com)")
    for path in (ROOT / "src").rglob("*.py"):
        assert not pattern.search(path.read_text(encoding="utf-8")), path


def test_manifest_claims_no_verification_level_beyond_the_bundled_evidence():
    """Every level claimed in ``extensions.aipe.magnetics.model_maturity`` must be backed by passing bundled evidence."""
    from aipe_magnetics_design.verification.suite import load_bundled_registry

    order = {"L0": 0, "L1": 1, "L2": 2, "L3": 3}
    registry = load_bundled_registry()
    extension = yaml.safe_load((ROOT / "aipe.yaml").read_text(encoding="utf-8"))["extensions"]["aipe.magnetics"]
    claims = {key: value["verification"] for key, value in extension["model_maturity"].items()
              if isinstance(value, dict) and value.get("verification")}
    assert claims, "the manifest is expected to state verification levels"
    for capability, claimed in claims.items():
        supported = registry.highest_level(capability)
        assert order[claimed] <= order[supported], f"{capability} claims {claimed} but the bundled evidence supports {supported}"
    for reference in extension["verification_evidence"]:
        assert (ROOT / reference).is_file(), reference


@pytest.mark.external
def test_registry_reference_validator_accepts_repository_manifest():
    """AIPE-Registry's own validator on this ``aipe.yaml`` (the Registry is not installable, so CI checks it out)."""
    import os
    import subprocess
    import sys

    value = os.environ.get("AIPE_ECOSYSTEM_CHECKOUTS")
    if not value:
        pytest.skip("AIPE_ECOSYSTEM_CHECKOUTS not set (directory holding AIPE-Registry, AIPE-Core and AIPE-Magnetics-Database checkouts)")
    checkouts = Path(value)
    script = checkouts / "AIPE-Registry" / "scripts" / "validate.py"
    others = [checkouts / "AIPE-Core" / "aipe.yaml", checkouts / "AIPE-Magnetics-Database" / "aipe.yaml"]
    for path in (script, *others):
        if not path.is_file():
            pytest.fail(f"ecosystem checkout incomplete: {path} not found")
    # the manifest set must include both declared dependencies (aipe.core, aipe.magnetics-database); the Registry ids that
    # tasks name as next steps are checked by the validator against the pinned Registry's own index (v0.3.1 and later)
    result = subprocess.run([sys.executable, str(script), *map(str, others), str(ROOT / "aipe.yaml")], capture_output=True, text=True)
    assert result.stdout.strip(), result.stderr
    payload = json.loads(result.stdout)
    assert payload["manifest_count"] == 3
    errors = [item for item in payload["diagnostics"] if item["severity"] == "error"]
    assert errors == [] and result.returncode == 0, payload["diagnostics"]


def test_macos_runs_in_its_own_workflow_with_the_same_steps_and_only_ci_triggers_the_release():
    """Arrangement approved by the owner: ci.yml (Linux, Windows) gates and releases; ci-macos.yml runs the same test steps."""
    import yaml

    root = Path(__file__).resolve().parents[2] / ".github" / "workflows"
    ci = yaml.safe_load((root / "ci.yml").read_text(encoding="utf-8"))
    mac = yaml.safe_load((root / "ci-macos.yml").read_text(encoding="utf-8"))
    release = yaml.safe_load((root / "release.yml").read_text(encoding="utf-8"))
    test = ci["jobs"]["test"]
    assert test["strategy"]["matrix"]["os"] == ["ubuntu-latest", "windows-latest"] and "include" not in test["strategy"]["matrix"]
    assert "continue-on-error" not in test and "macos" not in (root / "ci.yml").read_text(encoding="utf-8").split("jobs:")[1].split("steps:")[0].replace("ci-macos.yml", "")
    mac_test = mac["jobs"]["test"]
    assert mac_test["runs-on"] == "macos-latest" and "continue-on-error" not in mac_test
    # the same commands, in the same order, with the same dependency pins
    commands = lambda job: [step["run"] for step in job["steps"] if "run" in step]  # noqa: E731
    assert commands(mac_test) == commands(test)
    assert mac["env"] == ci["env"]
    on = lambda workflow: workflow.get("on", workflow.get(True))  # noqa: E731 - YAML reads the key `on` as True
    assert on(mac) == on(ci)
    # only the Linux / Windows workflow starts the release
    assert on(release)["workflow_run"]["workflows"] == [ci["name"]] and mac["name"] != ci["name"]


def test_quickstart_names_git_and_points_at_files_of_this_release():
    """The install line installs from a git tag, and a documentation link must show the released text, not a later one."""
    import yaml

    from aipe_magnetics_design import __version__

    quickstart = yaml.safe_load((ROOT / "aipe.yaml").read_text(encoding="utf-8"))["quickstart"]
    assert f"@v{__version__}" in quickstart["install"] and "git+https://" in quickstart["install"]
    assert "git" in quickstart["requires"]
    prefix = f"https://github.com/AIPE-Labs/AIPE-Magnetics-Design/blob/v{__version__}/"
    for entry in quickstart["entry_points"]:
        assert entry["url"].startswith(prefix), entry
        assert (ROOT / entry["url"][len(prefix):]).is_file(), entry


def test_ci_checks_the_lower_end_of_the_supported_dependency_ranges():
    """The ranges in pyproject.toml are a promise; the job test-lowest runs the suite at their lower bounds."""
    import re

    import yaml

    ci = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    database = re.search(r'"aipe-magnetics-database>=([0-9.]+),<([0-9.]+)"', project)
    core = re.search(r'"aipe-core\[validation\]>=([0-9.]+),<([0-9.]+)"', project)
    assert ci["env"]["DATABASE_LOWEST"] == f"aipe-magnetics-database=={database.group(1)}"
    assert ci["env"]["CORE_LOWEST"] == f"aipe-core[validation]=={core.group(1)}"
    # the main pins lie inside the ranges
    version = lambda text: tuple(int(part) for part in text.split("==")[1].split("."))  # noqa: E731
    bound = lambda text: tuple(int(part) for part in text.split("."))  # noqa: E731
    assert bound(database.group(1)) <= version(ci["env"]["DATABASE_REQUIREMENT"]) < bound(database.group(2))
    assert bound(core.group(1)) <= version(ci["env"]["CORE_REQUIREMENT"]) < bound(core.group(2))
    job = ci["jobs"]["test-lowest"]
    runs = [step["run"] for step in job["steps"] if "run" in step]
    assert any("env.DATABASE_LOWEST" in run and "env.CORE_LOWEST" in run for run in runs)
    assert "python -m pytest -q" in runs and any("verify --check-bundled --require-all" in run for run in runs)
    assert "continue-on-error" not in job


def _pipes_without_pipefail(run: str, shell: str | None) -> list[str]:
    """Lines of a workflow step that pipe a command while the step would ignore the failure of that command.

    GitHub runs a step without ``shell:`` as ``bash -e``, without pipefail: a pipeline then has the exit status of its
    last command, so ``pytest ... | tee log`` cannot fail on a test failure. ``shell: bash`` adds pipefail.
    """
    import re

    if shell == "bash":
        return []
    found, protected = [], False
    for line in run.splitlines():
        code = line.split(" #", 1)[0].strip()
        if re.fullmatch(r"set -[a-z]*o pipefail|set -o pipefail", code) or "set -euo pipefail" in code or "set -eo pipefail" in code:
            protected = True
        elif re.search(r"(?<!\|)\|(?!\|)", code) and not protected:
            found.append(code)
        if re.search(r"\|\|\s*true\b", code):
            found.append(code)                       # a masked failure is never acceptable in a gating step
    return found


def test_no_workflow_step_can_hide_a_failure_behind_a_pipe():
    """From 0.3.0 to 0.8.0 the Registry-validator step piped pytest into tee without pipefail and could not fail on a test failure."""
    import yaml

    for name in ("ci.yml", "ci-macos.yml", "release.yml"):
        workflow = yaml.safe_load((ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8"))
        default_shell = ((workflow.get("defaults") or {}).get("run") or {}).get("shell")
        for job_name, job in workflow["jobs"].items():
            for step in job["steps"]:
                if "run" in step:
                    bad = _pipes_without_pipefail(step["run"], step.get("shell", default_shell))
                    assert bad == [], f"{name}, job {job_name}, step {step.get('name', step['run'][:40])!r}: {bad}"
    # the check itself: what it must catch and what it must let through
    assert _pipes_without_pipefail("python -m pytest -q | tee log\n! grep -q SKIPPED log", None) == ["python -m pytest -q | tee log"]
    assert _pipes_without_pipefail("set -o pipefail\npython -m pytest -q | tee log", None) == []
    assert _pipes_without_pipefail("python -m pytest -q | tee log", "bash") == []
    assert _pipes_without_pipefail("python check.py || true", None) == ["python check.py || true"]
    assert _pipes_without_pipefail("if a || b; then echo x; fi\necho ok", None) == []
