# The plugin on OpenAI (Codex and ChatGPT)

The folder `plugins/insightpins/` is one plugin for both Claude and OpenAI. The skills, commands,
`.mcp.json` and README are shared; each side has its own manifest:

| File | Read by |
| - | - |
| `.claude-plugin/plugin.json` (plugin) and `.claude-plugin/marketplace.json` (repo root) | Claude |
| `.codex-plugin/plugin.json` (plugin) and `.agents/plugins/marketplace.json` (repo root) | Codex and ChatGPT |
| `skills/*/agents/openai.yaml` | Codex and ChatGPT: each skill's display name and starter prompt |
| `assets/logo.png` | The OpenAI listing's logo (a copy of `.claude-plugin/icon.png`) |

Claude doesn't read the OpenAI files. This uses OpenAI's Codex layout (`.codex-plugin/plugin.json`
plus `.mcp.json`), which their docs list as supported and which the examples in
[openai/plugins](https://github.com/openai/plugins) use. Their newer "portable" layout (a root
`plugin.json` with an `extensions.com.openai` block and a root `mcp.json` with
`"type": "streamable-http"`) is recommended for new packages but not required; move to it only if
the submission portal asks.

## Keeping the two in step

- Bump `version` in **both** manifests. `tests/test_plugin.py` (`OpenAIManifestTest`) fails when
  the name, version, description, author, links or keywords differ.
- Write skills for any agent. Where a skill needs something only one app has, name both:
  `create-pin` tells the user where to connect the server in either app. (`pinterest-bulk-csv` used
  to say what to use when `${CLAUDE_SKILL_DIR}` is empty; since 1.0.12 it runs no shipped scripts.)
- A merge to `main` still goes to Claude directory review through the webhook, even when only the
  OpenAI files changed.

## Checked on 2026-10-08 with Codex CLI 0.161.0 (1.0.7, and 1.0.8 installed again)

```bash
codex plugin marketplace add /path/to/pins-toolkit
codex plugin add insightpins@insightpins      # installed, enabled, version 1.0.7
codex mcp list                                 # insightpins, https://app.insightpins.com/api/mcp
codex mcp login insightpins                    # opens the InsightPins Google sign-in
codex debug prompt-input "hi"                  # lists all 7 skills as insightpins:<skill>
```

Not checked yet: a full pin run in Codex. It needs a Codex login and the InsightPins sign-in in a
browser. The evals (`claude plugin eval`) only run in Claude.

## Submitting to OpenAI

From OpenAI's [submission guide](https://developers.openai.com/plugins/deploy/submission), read on
2026-10-08. One ZIP holds the skills and the MCP server, and review covers both. Don't submit a
skills-only version first: OpenAI can't add an MCP server to a plugin submitted without one.

### Before you open the portal

1. **Server** (pin-generator-tool):
   - Every tool sets `readOnlyHint`, `destructiveHint` and `openWorldHint` (done: pin-generator-tool
     #127).
   - Domain check: the portal shows a token. Serve it exactly, as plain text (not JSON), at
     `https://app.insightpins.com/.well-known/openai-apps-challenge` (the MCP host, or a parent
     domain OpenAI accepts).
   - Optional: no tool declares an `outputSchema`. OpenAI warns about it but doesn't block.
2. **Account**: the organization owner, or a member with Apps Management write access, and a
   completed individual or business verification. The developer name must match it.
3. **Reviewer sign-in**: a dedicated test account with some sample data (a few pins made). It must
   work **without MFA, email or SMS codes, or magic links**. The server signs in only with Google,
   and Google often asks a new account for a phone or email code on a new device: sign in to the
   test account from several browsers first, turn off 2-Step Verification, and check it still signs
   in without a code. If it can't, reviewers can't get in, which is the most common rejection.
4. **Review material**: a video walkthrough URL reviewers can open (a pin made from a link, from
   the user's own photo, and the daily limit), and release notes.
5. **The ZIP**: `python3 scripts/build-openai-zip.py` writes `insightpins-openai-<version>.zip`
   with `.codex-plugin/plugin.json` at the top and without the Claude manifest. It must not contain
   `.app.json`, an `apps` entry or hooks: OpenAI can't take those yet (the tests check).

### In the portal

1. **Plugins > Upload new or existing plugin**, choose your verified developer identity, upload
   the ZIP. Fix any metadata or skill-scan findings and upload again (bump the version for each
   ZIP).
2. **MCP**: connect the server from the ZIP's `.mcp.json`, pass the domain check, wait for the tool
   scan and fix its findings (Rescan after a deploy). One MCP server per plugin; changing its URL
   later needs OpenAI support.
3. **Review details**: the five test cases and three negative ones, the reviewer account, the
   video URL and the release notes. The portal reads the test cases from the ZIP (2026-12-01:
   "Review test cases are managed by your plugin ZIP"): they live in `.codex-plugin/plugin.json` under
   `extensions.com.openai.review.test_cases` (`positive`: `description`, `prompt`,
   `tools_triggered`, `expected_behavior`; `negative`: `description` and `prompt` only, so the
   expected outcome is written into the description), with `commerce: false` and
   `publication.release_notes`. They are generated from
   [`chatgpt-app-submission.json`](chatgpt-app-submission.json) and `test_review_test_cases_in_the_manifest`
   keeps the two equal; change both. `demo_recording_url` and `countries` are left out on purpose: an
   omitted field keeps the value saved in the portal. Reviewer credentials are never in the ZIP (the
   portal refuses `test_credentials`); they go in the Review information form. The submission file
   (`chatgpt-app-submission.json`)
   has the test cases, app info and a one-sentence reason for each tool's hints. Import it if the
   form offers it, or copy from it. Run every test prompt in ChatGPT yourself first.
4. **Submit for review**, complete the attestations. Feedback comes by email; after approval,
   select **Publish plugin**.

The portal refuses a manifest with `interface.screenshots` ("Invalid plugin package ... Remove
`interface.screenshots` from the plugin manifest", 2026-12-01, the first 1.0.13 ZIP), so there is
none; the README keeps its images. Listing limits (tested in `OpenAIManifestTest`): display name and short description 30 characters
each, long description 4000, up to 3 starter prompts of 128 characters. The website, support,
privacy and terms URLs must be HTTPS.

### After it's live

- A change to skills, metadata or images needs a new ZIP and a new review. Merging to main here
  also sends the Claude version to review, so bump both manifests.
- Server changes are scanned daily (or Rescan). Changed tools that pass go live on their own; a
  flagged tool keeps its last approved definition until it's approved.

### Rejected on 2026-10-26, and what changed (1.0.13)

The review email gave two reasons:

1. **"Your plugin name and/or description implies affiliation with ... another third party, or uses
   potentially trademarked terms."** The listing was `InsightPins for Pinterest`, subtitle
   `Pinterest pins from any link`. Now: name `Pin Maker by InsightPins` and subtitle
   `Pin images from any link` (OpenAI listing only; the Claude listing keeps its name), the
   `pinterest-bulk-csv` skill shows as `Bulk Upload CSV`, and both descriptions end with "not
   affiliated with or endorsed by Pinterest". Pinterest stays in the descriptions only as
   descriptive use. `test_no_trademark_in_openai_names` keeps it out of the names.
2. **"One or more of your test cases did not produce correct results ... on both ChatGPT web and
   mobile."** The expected outputs had fallen behind the server: since server 0.15-0.22 ChatGPT
   shows a pin card, an upload card and a template card, and the server tells the model not to
   repeat what a card shows, while the expected outputs asked for the links and names in the reply
   and, for the photo case, a request to report the upload (the card now posts it). The
   `create-pin` report step also listed the links unconditionally, against the server's card
   rule, so a run could go either way. Now the expected outputs describe the cards (with the
   text-only fallback), and `create-pin` says not to repeat what a card shows.

Before resubmitting: run all five test prompts and the three negative ones in ChatGPT **web and
mobile** with the reviewer account (since 1.0.15 it needs a website with posting times and a
connected Pinterest account for the scheduling case; without them the expected answer is the
setup links), and check each against `chatgpt-app-submission.json`. Rescan
the MCP server in the portal first (it showed "MCP status is unavailable").

### Hint choices to be ready to defend

OpenAI reads `openWorldHint` as "changes something public or outside the app". Five tools set it
to `true`, which matches the MCP meaning the Claude directory uses:

- `extract_url` reads a public web page. It's read-only, so the hint doesn't add a confirmation.
- `render_pin` hosts the pin at an unlisted link anyone with the link can open for 7 days. It
  never posts to Pinterest. ChatGPT may ask the user to confirm each render because of it. If
  reviewers ask for `false`, change it on the server; the Claude listing doesn't depend on it.
- `upload_attached_image` downloads the attachment from the file link ChatGPT passes; the photo
  stays on InsightPins at an unlisted link.
- `get_scheduling_setup` reads the board names and username live from the user's own Pinterest
  account (read-only). `schedule_pin` only makes or updates a draft in the user's InsightPins
  schedule; the draft reaches Pinterest after the user approves it on the website, which is why it
  is open-world. It is also destructive (server 0.32.4): a repeat call replaces the draft, and
  OpenAI's tool scan held it as `destructiveHint: false` on 2026-12-15 ("material loss or a
  hard-to-reverse change"). Both are listed only where the server's `MCP_SCHEDULING` is
  `all` (or `admins` for admin accounts): with `off` the scheduling test case can't pass, so check
  it before submitting.

Until it's approved, anyone can install the plugin in Codex from this repo with the commands in
the [README](../README.md#try-it).
