# pins-toolkit

Source for **Pin Generator for Pinterest**, the InsightPins plugin for Claude, also packaged for
OpenAI Codex and ChatGPT: turn
any blog post, product page or recipe into a finished Pinterest pin in one message, with the
[InsightPins](https://insightpins.com) pin generator and built-in pin design and copywriting best
practices. It also reviews and improves pins you
already have, and builds or checks Pinterest bulk upload CSV files.

![Four pins made with the InsightPins plugin](plugins/insightpins/assets/example-pins.jpg)

- **Create** a pin from a link, or several variations to test, with ready-to-paste title,
  description, alt text and board
- **Review** an uploaded pin: a score on 8 criteria and the fixes that matter most
- **Optimize** a pin into improved versions, or **remake** one you like in your own style
- **Check and build** Pinterest bulk upload CSV files before Pinterest rejects them

7 skills, 2 commands and the InsightPins connector (9 tools). Full list, examples and data handling
in the [plugin README](plugins/insightpins/README.md).

| Path | What it is |
| - | - |
| [`plugins/insightpins/`](plugins/insightpins/) | The plugin itself (manifest, MCP connector, skills, commands). This is the folder submitted to the Claude directory. See its [README](plugins/insightpins/README.md). |
| [`evals/`](evals/) | `claude plugin eval` suite with mocked InsightPins tools (no real renders) |
| [`tests/`](tests/) | Unit tests: directory requirements, contrast table, CSV scripts, eval graders |
| [`docs/PLAN.md`](docs/PLAN.md) | Roadmap and design decisions |
| [`docs/SUBMISSION.md`](docs/SUBMISSION.md) | Directory submission checklist and portal answers |
| [`docs/TEST-REPORT.md`](docs/TEST-REPORT.md), [`docs/MCP-IMPROVEMENTS.md`](docs/MCP-IMPROVEMENTS.md) | Test results and ranked server improvement ideas |
| `.claude-plugin/marketplace.json` | Lets you install the plugin straight from this repo |
| `.agents/plugins/marketplace.json`, `plugins/insightpins/.codex-plugin/` | The same plugin for OpenAI Codex and ChatGPT. See [`docs/OPENAI.md`](docs/OPENAI.md). |
| [`scripts/bulk-csv/`](scripts/bulk-csv/) | `check_csv.py` and `build_csv.py`, the bulk CSV checker and builder. Not shipped in the plugin: `checks.md` in the skill is their rules in words |
| [`scripts/check-bulk-csv-sync.py`](scripts/check-bulk-csv-sync.py) | Checks `scripts/bulk-csv/check_csv.py` against the insightpins.com fixtures |
| [`scripts/build-openai-zip.py`](scripts/build-openai-zip.py) | Builds the ZIP for OpenAI's plugin submission portal (no Claude manifest inside) |
| [`scripts/build-template-colors.py`](scripts/build-template-colors.py) | Builds the per-template palette guide from the pin generator's `docs/TEMPLATE_COLOR_ROLES.md` |
| [`scripts/refresh-eval-dates.py`](scripts/refresh-eval-dates.py) | Moves the reset and expiry times in the eval mocks forward from now; run it before the eval suite |
| [`docs/superpowers/`](docs/superpowers/) | Design specs and plans for larger changes, with the sample images made while testing |
| [`.claude/skills/`](.claude/skills/) | A skill for Claude Code sessions in this repo: the text rules plugin files must pass |

## Try it

Claude Code:

```bash
claude --plugin-dir ./plugins/insightpins
```

Or add this repo as a marketplace (`/plugin marketplace add shapito27/pins-toolkit`) and install
`insightpins` from it. On claude.ai, add the repo under **Customize > Plugins > Add > Add marketplace**.

Codex CLI:

```bash
codex plugin marketplace add shapito27/pins-toolkit
codex plugin add insightpins@insightpins
codex mcp login insightpins
```

## For maintainers

### Validate and test

```bash
claude plugin validate ./plugins/insightpins
claude plugin validate .
python3 -m unittest discover -s tests          # directory checks, file types, contrast table, CSV rules, graders
claude plugin eval . --no-publish --scaffold --allow-tools Bash Write
```

`tests/test_plugin.py` checks what the directory's validator checks (manifest, icon, privacy URL,
file sizes, README images), that the contrast table in `style-selection.md` matches the palette
colors, that the plugin holds only file types the directory accepts, that the CSV scripts work and
that the skill's `checks.md` lists exactly their checks, and that the eval graders match what they
should.

`--scaffold` lets two cases copy their fixture into the run's workspace; `--allow-tools Bash` lets the
bulk CSV case check the file with code.

### The bulk CSV skill has a source of truth elsewhere

`plugins/insightpins/skills/pinterest-bulk-csv/` started as a copy of `downloads-src/pinterest-bulk-csv/`
in the `insightpins.com` repo, whose `check_csv.py` also defines the rules of the
[web CSV checker](https://insightpins.com/tools/pinterest-csv-checker.html).

**The plugin ships no scripts** (since 1.0.12). The Claude directory refused 1.0.10 because the skill
held `check_csv.py` and `build_csv.py`: it accepts scripts and programs only from Verified
organizations (`LOCAL_CODE_FILE_TYPE`), and `tests/test_plugin.py` now fails for any file type outside
its list. So the skill differs from the upstream one:

- `checks.md` lists every check of `check_csv.py` in words, with its code; Claude applies them with a
  short program it writes for the file, or by hand, and sends the user to the web checker;
- `SKILL.md` describes the build rules of `build_csv.py` (even spread, same-link days, UTC per date,
  one link per file, 200 per file) instead of calling it, and adds a "just checking a file?" path and
  notes for pins made with InsightPins;
- `reference.md` says "this skill" and "the checks" where upstream names the scripts.

The scripts live in [`scripts/bulk-csv/`](scripts/bulk-csv/), out of the plugin, so the tests still run
them and check `checks.md` against `check_csv.py` (codes, limits, share hosts, extensions). They
differ from upstream in two places, from an earlier scan that read the word `env` as "reads the
environment": no `#!/usr/bin/env python3` first line, and the semicolon message says "a regional
Excel format" instead of "export".

When the rules change upstream, copy the scripts again, re-apply those two changes if they aren't
upstream yet, carry any rule change into `checks.md` (and `SKILL.md` for the build rules) by hand, and
run the fixtures and the plugin tests (all 41 fixtures matched on 2026-10-04):

```bash
cp ../insightpins.com/downloads-src/pinterest-bulk-csv/scripts/*.py scripts/bulk-csv/
sed -i '1{/^#!/d}' scripts/bulk-csv/*.py
sed -i 's/"export); Pinterest expects commas/"format); Pinterest expects commas/' scripts/bulk-csv/check_csv.py
diff ../insightpins.com/downloads-src/pinterest-bulk-csv/reference.md plugins/insightpins/skills/pinterest-bulk-csv/reference.md
python3 scripts/check-bulk-csv-sync.py ../insightpins.com   # must print "0 mismatches"
python3 -m unittest discover -s tests                     # must pass
```

### The palette guide comes from the pin generator

`plugins/insightpins/skills/create-pin/references/template-colors.md` is generated from
`docs/TEMPLATE_COLOR_ROLES.md` in the `pin-generator-tool` repo, which is itself generated from the
templates' colour map. When templates or palettes change there, regenerate it and run the tests
(they check it against that doc when the repo is checked out next to this one):

```bash
python3 scripts/build-template-colors.py ../pin-generator-tool
python3 -m unittest discover -s tests
```

## License

MIT
