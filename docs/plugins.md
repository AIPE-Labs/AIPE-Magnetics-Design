# Codex and Claude Code plugins

> 0.3: the design plugin is `aipe-magnetics-design` (this repository). The data-only plugin `aipe-magnetics-database`
> lives in AIPE-Magnetics-Database; install both for data lookup plus design. No host run (`claude plugin validate`, Codex installation) has been
> recorded for 0.3.0 or 0.4.0; the structural checks in `tests/plugins` pass.

Both plugins are thin: they ship the same five skills and the same `.mcp.json` that starts the
local `aipe-magnetics-design` MCP server. **All engineering numbers come from the Python engine**; the
plugins contain no calculations. Standalone installation needs only Python 3.10+ and the
`aipe-magnetics-design` package - no AIPE Orchestrator, no Registry service, no other AIPE domain expert,
no commercial software and no LLM API credentials (the hosts bring their own model access).

| | Claude Code | OpenAI Codex |
| --- | --- | --- |
| plugin root | `plugins/claude/aipe-magnetics-design/` | `plugins/codex/aipe-magnetics-design/` |
| manifest | `.claude-plugin/plugin.json` | `.codex-plugin/plugin.json` |
| marketplace (repository root) | `.claude-plugin/marketplace.json` | `.agents/plugins/marketplace.json` |
| skills | `skills/<name>/SKILL.md` (×5) | `skills/<name>/SKILL.md` (×5, identical) |
| MCP server | `.mcp.json` → `python -m aipe_magnetics_design.mcp.server` | `.mcp.json` → same command |
| host validation | `claude plugin validate plugins/claude/aipe-magnetics-design` and `claude plugin validate .` (repository-root marketplace); run by the opt-in test `tests/plugins/test_packaging.py::test_claude_plugin_validate_with_the_host_cli` (marker `hosts`) whenever the `claude` CLI is installed, skipped with an explicit reason otherwise | executed manually for the release with codex-cli 0.163.0 (installed into a scratch directory, scratch `CODEX_HOME`): `codex plugin marketplace add <repo root>` → marketplace `aipe-magnetics-design` added; `codex plugin add aipe-magnetics@aipe-magnetics --json` → installed to `plugins/cache/aipe-magnetics/aipe-magnetics/0.2.0`; `codex mcp list` → `aipe-magnetics  python -m aipe_magnetics_design.mcp.server ... enabled`; all five skills copied. The Codex CLI is not part of the automated test environment, so this run is recorded in `docs/release-verification-v0.2.0.md` rather than in a test |

Skills: `magnetic-material-analysis`, `inductor-design`, `transformer-design`,
`magnetic-loss-modelling`, `magnetic-engineering-review`. The canonical sources live in `skills/`;
`python tools/sync_plugin_skills.py --check` guarantees both plugin copies are identical.

## 1. Install the engine (both hosts)

```sh
python -m pip install "aipe-magnetics-database @ git+https://github.com/AIPE-Labs/AIPE-Magnetics-Database.git@v0.4.0"
python -m pip install "aipe-core[validation] @ git+https://github.com/AIPE-Labs/AIPE-Core.git@v0.2.1"
python -m pip install "aipe-magnetics-design[mcp] @ git+https://github.com/AIPE-Labs/AIPE-Magnetics-Design.git@v0.5.1"
# or from a checkout:
python -m pip install -e ".[mcp]"
python -m aipe_magnetics_design.mcp.server --self-test   # prints the tool list and exits 0
```

`.mcp.json` launches `python -m aipe_magnetics_design.mcp.server`. The `python` on the host's PATH must
be the interpreter where the package is installed. If you use a virtual environment, either start
the host from the activated environment or edit the installed plugin's `.mcp.json` command to the
absolute interpreter path (e.g. `C:\\venvs\\aipe\\Scripts\\python.exe` or `/opt/aipe/bin/python`).

## 2. Claude Code

```text
/plugin marketplace add AIPE-Labs/AIPE-Magnetics-Design        # from GitHub
/plugin marketplace add /path/to/AIPE-Magnetics-Design         # or from a local checkout
/plugin install aipe-magnetics-design@aipe-magnetics-design                    # opens the details panel; choose a scope
```

Shell equivalents: `claude plugin marketplace add <source>`, `claude plugin install
aipe-magnetics-design@aipe-magnetics-design --scope user|project|local`. For a one-session test without a
marketplace: `claude --plugin-dir plugins/claude/aipe-magnetics-design`.

Use: `/aipe-magnetics-design:transformer-design`, `/aipe-magnetics-design:magnetic-material-analysis`, ... or just
ask ("compare N87 and 3C94 at 100 kHz, 150 mT, 90 degC"); Claude invokes the matching skill and the
MCP tools `list_materials`, `compare_materials`, `estimate_core_loss`, `design_transformer`, ...

Uninstall / disable:

```sh
claude plugin disable aipe-magnetics-design
claude plugin uninstall aipe-magnetics-design            # add --scope project|local if installed there
claude plugin marketplace remove aipe-magnetics-design
```

Cache locations: `~/.claude/plugins/cache/aipe-magnetics-design/aipe-magnetics-design/<version>/`
(`${CLAUDE_PLUGIN_ROOT}`), marketplaces under `~/.claude/plugins/marketplaces/`.

## 3. OpenAI Codex

Plugins are supported in Codex CLI (`/plugins` browser) and Codex in the ChatGPT desktop app; the
IDE extension does not load plugins but does load standalone skills (see below).

```sh
codex plugin marketplace add https://github.com/AIPE-Labs/AIPE-Magnetics-Design   # or a local path
codex plugin add aipe-magnetics-design@aipe-magnetics-design
codex mcp list                      # shows aipe-magnetics-design (launched from the plugin)
```

Start a new Codex session; invoke skills with `$transformer-design`, `$magnetic-loss-modelling`,
... or let Codex pick them from their descriptions. `config.toml` gains
`[marketplaces.aipe-magnetics-design]` and `[plugins."aipe-magnetics-design@aipe-magnetics-design"] enabled = true`; the
plugin is copied to `~/.codex/plugins/cache/aipe-magnetics-design/aipe-magnetics-design/<version>/`.

Uninstall / disable:

```sh
codex plugin remove aipe-magnetics-design@aipe-magnetics-design
codex plugin marketplace remove aipe-magnetics-design
# or keep it installed but disabled: [plugins."aipe-magnetics-design@aipe-magnetics-design"] enabled = false
```

Standalone skills (IDE extension, or without the plugin system): copy `skills/*` into
`~/.agents/skills/` (user) or `<repo>/.agents/skills/` (project) and register the MCP server
manually:

```sh
codex mcp add aipe-magnetics-design -- python -m aipe_magnetics_design.mcp.server
```

## 4. Troubleshooting

| Symptom | Check |
| --- | --- |
| MCP server does not start / tools missing | `python -m aipe_magnetics_design.mcp.server --self-test` in a terminal. `ModuleNotFoundError: mcp` → `pip install "aipe-magnetics-design[mcp]"`. Wrong interpreter → set the absolute path in `.mcp.json`. |
| Host says the plugin failed to load | `claude plugin validate plugins/claude/aipe-magnetics-design` (add `--strict` on Claude Code ≥ 2.1.233); `codex doctor`. The manifest must stay inside `.claude-plugin/` / `.codex-plugin/`; skills and `.mcp.json` at the plugin root. |
| Skill does not trigger | Invoke it explicitly (`/aipe-magnetics-design:<skill>` or `$<skill>`); start a new session after installing. |
| `out_of_range` or `rejected` results | Not a plugin problem: loss and hysteresis estimates refuse to extrapolate outside the material parameter-set ranges by default; design and validation results that had to extrapolate say so (`out_of_range`, `out_of_domain` warning). Read the `errors`/`limitations` fields. |
| Writing a report file is refused | By design: start the server with `AIPE_MAGNETICS_MCP_ALLOW_WRITE=1` (or `--allow-write --output-dir <dir>`) and pass an explicit `output_path` inside that directory. |
| Windows path issues | Use forward slashes or escaped backslashes in `.mcp.json`; the server itself uses `pathlib`. |

## 5. Security notes

The MCP server uses stdio only, never opens a network port, never executes repository content or
shell commands, and writes files only when explicitly authorised with an output directory. No API
keys are read or required.
