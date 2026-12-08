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
    # the manifest set must include both declared dependencies (aipe.core, aipe.magnetics-database) and every Registry id a
    # task names as its next step; for those the Registry's own snapshots are used (there is no checkout of them here)
    import yaml
    manifest = yaml.safe_load((ROOT / "aipe.yaml").read_text(encoding="utf-8"))
    next_ids = sorted({step for task in manifest.get("tasks", []) for step in task.get("next", [])})
    snapshots = [checkouts / "AIPE-Registry" / "sources" / "snapshots" / f"{step}.yaml" for step in next_ids]
    for path in snapshots:
        if not path.is_file():
            pytest.fail(f"a task names the next step {path.stem}, which the Registry checkout does not list: {path}")
    result = subprocess.run([sys.executable, str(script), *map(str, others), *map(str, snapshots), str(ROOT / "aipe.yaml")],
                            capture_output=True, text=True)
    assert result.stdout.strip(), result.stderr
    payload = json.loads(result.stdout)
    assert payload["manifest_count"] == 3 + len(snapshots)
    checked = {"aipe.magnetics-design", "aipe.core", "aipe.magnetics-database"}
    errors = [item for item in payload["diagnostics"] if item["severity"] == "error" and item["id"] in checked]
    assert errors == [], errors
    # a snapshot has no checkout beside it, so the validator cannot find its documentation files; nothing else may be wrong with it
    foreign = [item for item in payload["diagnostics"] if item["severity"] == "error" and item["id"] not in checked
               and item["code"] != "documentation_drift"]
    assert foreign == [], foreign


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
