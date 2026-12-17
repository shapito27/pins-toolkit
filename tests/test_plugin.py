"""Checks for the InsightPins plugin: directory requirements, the palette contrast table, the CSV
scripts and the eval suite's graders. Standard library only.

    python3 -m unittest discover -s tests
"""
import importlib.util
import glob
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from datetime import date, timedelta

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PLUGIN = os.path.join(ROOT, "plugins", "insightpins")
SKILLS = os.path.join(PLUGIN, "skills")
CSV_SCRIPTS = os.path.join(ROOT, "scripts", "bulk-csv")
STYLE_GUIDE = os.path.join(SKILLS, "create-pin", "references", "style-selection.md")
EVALS = os.path.join(ROOT, "evals")
MCP_TOOL = "mcp__plugin_insightpins_insightpins__"

KIB = 1024


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def strip_frontmatter(text):
    """Return (frontmatter, body) for a file that starts with a --- block."""
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
    if not m:
        return None, text
    return m.group(1), m.group(2)


def plugin_files():
    for dirpath, dirnames, filenames in os.walk(PLUGIN):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        for name in filenames:
            yield os.path.join(dirpath, name)


# --- Contrast helpers (WCAG 2.x) -------------------------------------------------------------

def hex_to_rgb(h):
    h = h.lstrip("#")
    if len(h) != 6 or not re.fullmatch(r"[0-9a-fA-F]{6}", h):
        raise ValueError(f"not a #rrggbb color: {h!r}")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def luminance(rgb):
    def channel(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast(a, b):
    la, lb = sorted((luminance(hex_to_rgb(a)), luminance(hex_to_rgb(b))), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def palettes():
    """Palettes from the list_styles mock, which mirrors the live server (2026-10-04)."""
    _, body = strip_frontmatter(read(os.path.join(EVALS, "mocks", "insightpins", "list_styles.md")))
    return {p["id"]: p["colors"] for p in json.loads(body)["palettes"]}


def contrast_table():
    """Rows of the contrast table in style-selection.md: id -> (ratio, rating text)."""
    text = read(STYLE_GUIDE)
    section = text.split("## Contrast: which palettes keep text readable", 1)[1].split("\n## ", 1)[0]
    rows = {}
    for m in re.finditer(r"^\| ([a-z-]+) \| ([\d.]+) \| (.+?) \|$", section, re.M):
        rows[m.group(1)] = (float(m.group(2)), m.group(3))
    return rows


def light_on_primary(colors):
    """The pair most templates use for panels and buttons: palette background on primary."""
    return contrast(colors["background"], colors["primary"])


def rating_for(ratio):
    if ratio >= 4.5:
        return "Strong"
    if ratio >= 3.0:
        return "Good"
    return "Fails"


TEMPLATE_COLORS = os.path.join(SKILLS, "create-pin", "references", "template-colors.md")


def template_colors():
    """template-colors.md rows: id -> (readable, readable without a button, notes)."""
    rows = {}
    for line in read(TEMPLATE_COLORS).splitlines():
        m = re.match(r"^\| `([a-z-]+)` \| (.*?) \| (.*?) \| (.*?) \|$", line)
        if m:
            split = lambda cell: (list(palettes()) if re.fullmatch(r"all \d+ palettes", cell.strip()) else
                                  [p.strip() for p in cell.split(",") if p.strip() and p.strip() != "none"])
            rows[m.group(1)] = (split(m.group(2)), split(m.group(3)), m.group(4))
    return rows


def list_templates_mock():
    _, body = strip_frontmatter(read(os.path.join(EVALS, "mocks", "insightpins", "list_templates.md")))
    return json.loads(body)


def mood_table_palettes():
    """Palettes named in the mood table's 'Palettes' column."""
    text = read(STYLE_GUIDE)
    section = text.split("## Palette by mood and topic", 1)[1].split("\n## ", 1)[0]
    named = set()
    for line in section.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 2 or cells[0] in ("Mood / topic", "-"):
            continue
        cell = re.sub(r"\([^)]*\)", "", cells[1])  # "berry-blush (desserts)" names one palette
        named.update(name.strip() for name in cell.split(",") if name.strip())
    return named


class ContrastFormulaTest(unittest.TestCase):
    def test_known_values(self):
        self.assertAlmostEqual(contrast("#FFFFFF", "#000000"), 21.0, places=2)
        self.assertAlmostEqual(contrast("#777777", "#777777"), 1.0, places=6)

    def test_symmetric(self):
        self.assertAlmostEqual(contrast("#FF5252", "#FFFFFF"), contrast("#FFFFFF", "#FF5252"))

    def test_rejects_bad_hex(self):
        for bad in ("#FFF", "white", "#GG0000", ""):
            with self.assertRaises(ValueError):
                hex_to_rgb(bad)

    def test_rating_boundaries(self):
        self.assertEqual(rating_for(4.5), "Strong")
        self.assertEqual(rating_for(4.49), "Good")
        self.assertEqual(rating_for(3.0), "Good")
        self.assertEqual(rating_for(2.99), "Fails")


class StyleGuideTest(unittest.TestCase):
    """The contrast table and mood table in style-selection.md must match the palette colors."""

    @classmethod
    def setUpClass(cls):
        cls.palettes = palettes()
        cls.table = contrast_table()

    def test_table_covers_every_palette_once(self):
        self.assertEqual(set(self.table), set(self.palettes))
        self.assertEqual(len(self.table), 20)

    def test_ratios_match_palette_colors(self):
        for pid, (ratio, _) in self.table.items():
            computed = light_on_primary(self.palettes[pid])
            self.assertAlmostEqual(ratio, round(computed, 1), delta=0.051,
                                   msg=f"{pid}: table says {ratio}, colors give {computed:.2f}")

    def test_table_sorted_by_ratio(self):
        ratios = [r for r, _ in self.table.values()]
        self.assertEqual(ratios, sorted(ratios, reverse=True))

    def test_ratings_follow_ratio(self):
        for pid, (_, rating) in self.table.items():
            exact = light_on_primary(self.palettes[pid])
            self.assertTrue(rating.startswith(rating_for(exact)),
                            f"{pid}: {exact:.3f} is rated '{rating}', expected '{rating_for(exact)}'")

    def test_mood_table_suggests_every_palette_and_only_readable_ones(self):
        named = mood_table_palettes()
        self.assertEqual(named, set(self.palettes), "the mood table should name each palette at least once")
        colors = template_colors()
        for pid in named:
            for template in ("split-horizontal", "diagonal-cut"):
                self.assertIn(pid, colors[template][0], f"{pid} is not readable on {template}")

    def test_every_palette_passes_for_headline_on_light_templates(self):
        for pid, c in self.palettes.items():
            self.assertGreaterEqual(contrast(c["text"], c["background"]), 4.5, pid)

    def test_every_palette_reaches_3_on_primary(self):
        # Since the October 5 palette update (pin-generator-tool #93), the guide says so.
        for pid, c in self.palettes.items():
            self.assertGreaterEqual(light_on_primary(c), 3.0, pid)
        self.assertNotIn("Fails", read(STYLE_GUIDE))


class TemplateColorsTest(unittest.TestCase):
    """template-colors.md is generated from the pin generator's colour map."""

    @classmethod
    def setUpClass(cls):
        cls.rows = template_colors()
        _, body = strip_frontmatter(read(os.path.join(EVALS, "mocks", "insightpins", "list_templates.md")))
        cls.templates = [t["id"] for t in json.loads(body)]
        cls.palettes = palettes()

    def test_covers_every_template_once(self):
        self.assertEqual(sorted(self.rows), sorted(self.templates))

    def test_palettes_are_known_and_columns_disjoint(self):
        for template, (readable, extra, _) in self.rows.items():
            for pid in readable + extra:
                self.assertIn(pid, self.palettes, f"{template}: {pid}")
            self.assertFalse(set(readable) & set(extra), template)

    def test_readable_palettes_pass_the_common_pair(self):
        # Every template but collage-style (accent-coloured button) uses background-on-primary
        # for its button, so its readable palettes must reach 3:1 on that pair.
        for template, (readable, _, _) in self.rows.items():
            if template == "collage-style":
                continue
            for pid in readable:
                self.assertGreaterEqual(light_on_primary(self.palettes[pid]), 3.0, f"{template}: {pid}")

    def test_matches_readable_palettes_from_list_templates(self):
        # The server's readable_palettes and this file come from the same colour map.
        _, body = strip_frontmatter(read(os.path.join(EVALS, "mocks", "insightpins", "list_templates.md")))
        for entry in json.loads(body):
            self.assertEqual(entry["readable_palettes"], self.rows[entry["id"]][0], entry["id"])

    def test_no_template_flags_a_secondary_subtitle(self):
        # pin-generator-tool #91 and #95 drew every subtitle in a readable colour.
        flagged = [t for t, (_, _, notes) in self.rows.items() if "never readable" in notes]
        self.assertEqual(flagged, [])

    def test_up_to_date_with_the_colour_map(self):
        source = os.path.join(ROOT, "..", "pin-generator-tool", "docs", "TEMPLATE_COLOR_ROLES.md")
        if not os.path.isfile(source):
            self.skipTest("pin-generator-tool is not checked out next to this repo")
        spec = importlib.util.spec_from_file_location(
            "build_template_colors", os.path.join(ROOT, "scripts", "build-template-colors.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        text, _ = module.build(read(source))
        self.assertEqual(text, read(TEMPLATE_COLORS),
                         "run: python3 scripts/build-template-colors.py ../pin-generator-tool")

    def test_parser_rejects_unknown_palettes(self):
        spec = importlib.util.spec_from_file_location(
            "build_template_colors", os.path.join(ROOT, "scripts", "build-template-colors.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.palettes("15/15: all"), module.ALL)
        self.assertEqual(module.palettes("0/15: none"), [])
        self.assertEqual(module.palettes("-"), [])
        self.assertEqual(module.palettes("2/15: Ocean Breeze, Midnight"), ["ocean-breeze", "midnight"])
        with self.assertRaises(SystemExit):
            module.palettes("1/15: Neon Pink")


# --- Directory requirements ------------------------------------------------------------------

def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        raise ValueError("not a PNG")
    return struct.unpack(">II", head[16:24])


def jpeg_size(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:2] != b"\xff\xd8":
        raise ValueError("not a JPEG")
    i = 2
    while i < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2):
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            return w, h
        i += 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
    raise ValueError("no frame header")


class ImageHelpersTest(unittest.TestCase):
    def test_png_size_rejects_other_files(self):
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            f.write(b"GIF89a" + b"\0" * 30)
        try:
            with self.assertRaises(ValueError):
                png_size(f.name)
        finally:
            os.unlink(f.name)

    def test_jpeg_size_rejects_other_files(self):
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            f.write(b"\x89PNG\r\n\x1a\n" + b"\0" * 30)
        try:
            with self.assertRaises(ValueError):
                jpeg_size(f.name)
        finally:
            os.unlink(f.name)


class ManifestTest(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads(read(os.path.join(PLUGIN, ".claude-plugin", "plugin.json")))

    def test_required_fields(self):
        for key in ("name", "description", "version", "author", "license", "homepage", "repository"):
            self.assertTrue(self.manifest.get(key), key)
        self.assertRegex(self.manifest["name"], r"^[a-z0-9]+(-[a-z0-9]+)*$")
        self.assertRegex(self.manifest["version"], r"^\d+\.\d+\.\d+$")

    def test_privacy_policy_url_matches_readme(self):
        url = self.manifest.get("privacyPolicyUrl")
        self.assertEqual(url, "https://insightpins.com/privacy.html")
        self.assertIn(url, read(os.path.join(PLUGIN, "README.md")))

    def test_listing_links(self):
        readme = read(os.path.join(PLUGIN, "README.md"))
        self.assertEqual(self.manifest.get("termsOfServiceUrl"), "https://insightpins.com/terms-of-use.html")
        self.assertIn(self.manifest["termsOfServiceUrl"], readme)
        self.assertEqual(self.manifest.get("supportUrl"), "https://insightpins.com/contacts.html")
        self.assertIn(self.manifest["supportUrl"], readme)
        doc = self.manifest.get("documentationUrl", "")
        self.assertTrue(doc.startswith(self.manifest["repository"] + "/blob/main/plugins/insightpins/"), doc)
        self.assertTrue(os.path.isfile(os.path.join(ROOT, doc.split("/blob/main/", 1)[1])), doc)

    def test_icon(self):
        path = self.manifest.get("icon", ".claude-plugin/icon.png")
        full = os.path.join(PLUGIN, path)
        self.assertTrue(os.path.isfile(full), f"no icon at {path}")
        w, h = png_size(full)
        self.assertEqual(w, h, "icon must be square")
        self.assertTrue(512 <= w <= 2048, f"icon is {w}px, needs 512-2048")
        self.assertLess(os.path.getsize(full), 2 * 1024 * KIB)

    def test_connector(self):
        mcp = json.loads(read(os.path.join(PLUGIN, ".mcp.json")))["mcpServers"]
        self.assertEqual(list(mcp), ["insightpins"])
        server = mcp["insightpins"]
        self.assertEqual(server, {"type": "http", "url": "https://app.insightpins.com/api/mcp"})


class OpenAIManifestTest(unittest.TestCase):
    """The same plugin folder is also an OpenAI (ChatGPT and Codex) plugin."""

    def setUp(self):
        self.claude = json.loads(read(os.path.join(PLUGIN, ".claude-plugin", "plugin.json")))
        self.openai = json.loads(read(os.path.join(PLUGIN, ".codex-plugin", "plugin.json")))
        self.ui = self.openai["interface"]

    def test_matches_the_claude_manifest(self):
        for key in ("name", "version", "description", "author", "homepage", "repository", "license", "keywords"):
            self.assertEqual(self.openai.get(key), self.claude.get(key), key)
        # The display names differ on purpose: OpenAI refused a name with a third-party trademark
        # ("InsightPins for Pinterest", 2026-10-26), the Claude listing keeps "for Pinterest".
        self.assertEqual(self.ui["privacyPolicyURL"], self.claude["privacyPolicyUrl"])
        self.assertEqual(self.ui["termsOfServiceURL"], self.claude["termsOfServiceUrl"])
        self.assertEqual(self.ui["supportURL"], self.claude["supportUrl"])
        self.assertEqual(self.ui["websiteURL"], self.claude["homepage"])

    def test_paths_stay_inside_the_plugin(self):
        self.assertEqual(self.openai["skills"], "./skills/")
        self.assertEqual(self.openai["mcpServers"], "./.mcp.json")
        paths = [self.openai["skills"], self.openai["mcpServers"], self.ui["logo"], self.ui["composerIcon"]]
        for path in paths:
            self.assertTrue(path.startswith("./"), path)
            self.assertNotIn("..", path.split("/"), path)
            self.assertTrue(os.path.exists(os.path.join(PLUGIN, path)), path)

    def test_listing_text(self):
        for key in ("shortDescription", "longDescription", "developerName", "category"):
            self.assertTrue(self.ui.get(key), key)
        # OpenAI's submission limits.
        self.assertLessEqual(len(self.ui["displayName"]), 30)
        self.assertLessEqual(len(self.ui["shortDescription"]), 30)
        self.assertLessEqual(len(self.ui["longDescription"]), 4000)
        self.assertTrue(1 <= len(self.ui["defaultPrompt"]) <= 3)
        for prompt in self.ui["defaultPrompt"]:
            self.assertEqual(prompt, prompt.strip())
            self.assertLessEqual(len(prompt), 128)
        # The portal refuses a manifest with screenshots ("Remove `interface.screenshots`", 2026-12-01).
        self.assertNotIn("screenshots", self.ui)
        # A ZIP with app references can't be submitted.
        self.assertNotIn("apps", self.openai)
        self.assertFalse(os.path.exists(os.path.join(PLUGIN, ".app.json")))
        self.assertEqual(png_size(os.path.join(PLUGIN, self.ui["logo"])),
                         png_size(os.path.join(PLUGIN, ".claude-plugin", "icon.png")))

    def test_no_trademark_in_openai_names(self):
        # OpenAI review refuses a name or short description that uses another company's trademark.
        names = [self.ui["displayName"], self.ui["shortDescription"]]
        for name in sorted(n for n in os.listdir(SKILLS) if not n.startswith(".")):
            text = read(os.path.join(SKILLS, name, "agents", "openai.yaml"))
            names.append(re.search(r'(?m)^  display_name: "([^"]+)"$', text).group(1))
        submission = json.loads(read(os.path.join(ROOT, "docs", "chatgpt-app-submission.json")))["app_info"]
        names += [submission["display_name"], submission["subtitle"]]
        for text in names:
            self.assertNotRegex(text, r"(?i)pinterest|chatgpt|openai|\bclaude\b", text)
        self.assertEqual(submission["display_name"], self.ui["displayName"])
        self.assertEqual(submission["subtitle"], self.ui["shortDescription"])
        self.assertIn("not affiliated with or endorsed by Pinterest", self.ui["longDescription"])
        self.assertIn("not affiliated with or endorsed by Pinterest", submission["description"])

    def test_review_test_cases_in_the_manifest(self):
        # The portal reads review test cases from the ZIP's manifest (extensions.com.openai.review)
        # and shows them read-only. They are generated from docs/chatgpt-app-submission.json, so
        # the two must say the same. Only documented fields: the portal refuses unknown ones.
        openai = self.openai["extensions"]["com.openai"]
        self.assertLessEqual(set(openai), {"review", "publication"})
        review = openai["review"]
        self.assertLessEqual(set(review), {"test_cases", "commerce", "commerce_description"})
        self.assertNotIn("test_credentials", review)
        self.assertNotIn("reviewer_instructions", review)
        self.assertIs(review["commerce"], False)
        self.assertLessEqual(set(openai["publication"]), {"release_notes"})
        cases = review["test_cases"]
        self.assertEqual(len(cases["positive"]), 5)
        self.assertEqual(len(cases["negative"]), 3)
        submission = json.loads(read(os.path.join(ROOT, "docs", "chatgpt-app-submission.json")))
        for case, source in zip(cases["positive"], submission["test_cases"]):
            self.assertEqual(case, {
                "description": source["description"],
                "prompt": source["user_prompt"],
                "tools_triggered": source["tools_triggered"],
                "expected_behavior": source["expected_output"],
            })
            self.assertLessEqual(len(case["description"]), 4000)
        for case, source in zip(cases["negative"], submission["negative_test_cases"]):
            # A negative case has only a description and a prompt: the expected outcome goes in the description.
            self.assertEqual(case, {
                "description": f'{source["description"]} Expected: {source["expected_output"]}',
                "prompt": source["user_prompt"],
            })

    def test_marketplace(self):
        market = json.loads(read(os.path.join(ROOT, ".agents", "plugins", "marketplace.json")))
        [entry] = market["plugins"]
        self.assertEqual(entry["name"], self.openai["name"])
        self.assertEqual(entry["source"], {"source": "local", "path": "./plugins/insightpins"})
        self.assertEqual(entry["category"], self.ui["category"])

    def test_every_skill_has_openai_display_text(self):
        for name in sorted(n for n in os.listdir(SKILLS) if not n.startswith(".")):
            path = os.path.join(SKILLS, name, "agents", "openai.yaml")
            text = read(path)
            for key in ("display_name", "short_description", "default_prompt"):
                self.assertRegex(text, rf'(?m)^  {key}: "[^"]+"$', f"{name}: {key}")

    def test_openai_zip(self):
        spec = importlib.util.spec_from_file_location(
            "build_openai_zip", os.path.join(ROOT, "scripts", "build-openai-zip.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as tmp:
            out = module.build(os.path.join(tmp, "plugin.zip"))
            with zipfile.ZipFile(out) as zf:
                names = zf.namelist()
        self.assertIn(".codex-plugin/plugin.json", names)
        self.assertIn(".codex-plugin/", names)
        self.assertIn("skills/create-pin/", names)
        # Everything sits at the top of the ZIP, not inside an insightpins/ folder.
        self.assertFalse([n for n in names if n.startswith("insightpins/")])
        self.assertIn(".mcp.json", names)
        self.assertIn("skills/create-pin/SKILL.md", names)
        self.assertIn("assets/logo.png", names)
        self.assertFalse([n for n in names if n.startswith(".claude-plugin/") or "__pycache__" in n])

    def test_skills_work_outside_claude(self):
        csv_skill = read(os.path.join(SKILLS, "pinterest-bulk-csv", "SKILL.md"))
        self.assertIn("Codex", csv_skill.split("${CLAUDE_SKILL_DIR}/scripts", 1)[0])
        create = read(os.path.join(SKILLS, "create-pin", "SKILL.md"))
        self.assertIn("connector or plugin settings", create)


class PluginFilesTest(unittest.TestCase):
    def test_limits_and_no_junk(self):
        files = list(plugin_files())
        self.assertLessEqual(len(files), 512)
        for path in files:
            rel = os.path.relpath(path, PLUGIN)
            self.assertFalse(os.path.islink(path), f"symlink: {rel}")
            self.assertLess(os.path.getsize(path), 256 * KIB, f"too big: {rel}")
            self.assertNotIn(os.path.basename(path), (".DS_Store", "Thumbs.db", ".gitattributes"))
            self.assertNotIn("__MACOSX", rel)

    def test_only_file_types_the_directory_accepts(self):
        # The directory refuses scripts, programs and other files outside its list unless the
        # organization is Verified (LOCAL_CODE_FILE_TYPE refused 1.0.10 for two .py files).
        # Allowed: Markdown, text, JSON, YAML and PNG/JPEG/GIF/WebP/ICO images, plus the LICENSE;
        # nothing starting with #!, and no CLAUDE.md or AGENTS.md.
        allowed = (".md", ".txt", ".json", ".yaml", ".yml", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico")
        for path in plugin_files():
            rel = os.path.relpath(path, PLUGIN)
            name = os.path.basename(path)
            self.assertTrue(name.lower().endswith(allowed) or name == "LICENSE", f"file type: {rel}")
            self.assertNotIn(name.lower(), ("claude.md", "claude.local.md", "agents.md"), rel)
            with open(path, "rb") as f:
                self.assertNotEqual(f.read(2), b"#!", f"starts with #!: {rel}")

    def test_bulk_csv_skill_ships_no_scripts(self):
        skill = os.path.join(SKILLS, "pinterest-bulk-csv")
        self.assertFalse(os.path.exists(os.path.join(skill, "scripts")))
        for name in ("SKILL.md", "reference.md", "checks.md"):
            text = read(os.path.join(skill, name))
            for word in ("check_csv", "build_csv", "CLAUDE_SKILL_DIR", "scripts/"):
                self.assertNotIn(word, text, f"{name}: {word}")
        self.assertIn("https://insightpins.com/tools/pinterest-csv-checker.html",
                      read(os.path.join(skill, "SKILL.md")))

    def test_bulk_csv_checks_match_the_checker(self):
        # checks.md is check_csv.py's rules in words: the same codes, limits, hosts and extensions.
        checks = read(os.path.join(SKILLS, "pinterest-bulk-csv", "checks.md"))
        source = read(os.path.join(CSV_SCRIPTS, "check_csv.py"))
        codes = set(re.findall(r'"((?:file|header|row|title|media|thumb|board|desc|link|date)\.[a-z_]+)"', source))
        documented = set(re.findall(r"`([a-z]+\.[a-z_]+)`", checks)) - {"www."}
        documented = {c for c in documented if not c.endswith((".com", ".ms", ".gl"))}
        self.assertEqual(documented, codes)
        spec = importlib.util.spec_from_file_location("check_csv", os.path.join(CSV_SCRIPTS, "check_csv.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for host in module.SHARE_HOSTS:
            self.assertIn(host.removeprefix("www."), checks, host)
        for ext in module.IMAGE_EXT + module.VIDEO_EXT:
            self.assertIn(f"`{ext}`", checks, ext)
        for number in (module.MAX_ROWS, module.MAX_TITLE, module.MAX_DESCRIPTION, module.HORIZON_DAYS):
            self.assertIn(str(number), checks, number)
        self.assertIn(",".join(module.HEADER), checks)

    def test_readme_word_count(self):
        text = re.sub(r"```.*?```", "", read(os.path.join(PLUGIN, "README.md")), flags=re.S)
        self.assertGreaterEqual(len(text.split()), 40)

    def test_readme_images(self):
        readme = read(os.path.join(PLUGIN, "README.md"))
        refs = re.findall(r"!\[[^\]]+\]\(([^)\s]+)\)", readme)
        self.assertTrue(refs, "README has no example images")
        for ref in refs:
            self.assertFalse(ref.startswith(("http:", "https:", "/")), f"{ref} must be a relative path")
            full = os.path.join(PLUGIN, ref)
            self.assertTrue(os.path.isfile(full), f"missing image {ref}")
            w, h = jpeg_size(full) if ref.endswith(".jpg") else png_size(full)
            self.assertGreater(w, 0)
        assets = {f"assets/{n}" for n in os.listdir(os.path.join(PLUGIN, "assets"))}
        self.assertEqual(assets - {"assets/logo.png"}, set(refs),
                         "every asset but the OpenAI logo should be used by the README")

    def test_images_not_referenced_outside_readme(self):
        # Skills load into the model; only the README and the OpenAI listing show images.
        allowed = (os.sep + "README.md", os.path.join(".codex-plugin", "plugin.json"))
        for path in plugin_files():
            if path.endswith((".md", ".py", ".json")) and not path.endswith(allowed):
                self.assertNotIn("assets/", read(path), os.path.relpath(path, PLUGIN))

    def test_no_em_or_en_dashes_in_authored_text(self):
        for path in plugin_files():
            if path.endswith((".md", ".json")):
                text = read(path)
                self.assertNotIn("—", text, os.path.relpath(path, PLUGIN))
                self.assertNotIn("–", text, os.path.relpath(path, PLUGIN))


class UserPhotosTest(unittest.TestCase):
    """Uploading the user's own photo: one shared reference, and nothing the security scan reads as
    "sends files to a host" in the plugin's own files."""

    GUIDE = os.path.join(SKILLS, "create-pin", "references", "user-photos.md")

    def test_guide_covers_the_rules(self):
        text = read(self.GUIDE)
        for needle in ("create_upload_link", "upload_page_url", "get_upload", "upload_image",
                       "7 days", "15 minutes", "10 per account per day", "review-pin", "remake-pin",
                       "Never call `get_upload` in a loop"):
            self.assertIn(needle, text)

    def test_skills_point_to_the_guide(self):
        for skill in ("create-pin", "remake-pin", "optimize-pin"):
            self.assertIn("user-photos.md", read(os.path.join(SKILLS, skill, "SKILL.md")), skill)

    def test_no_skill_says_uploads_are_impossible(self):
        for path in plugin_files():
            if path.endswith(".md"):
                self.assertNotIn("can't be used as the pin photo", read(path), path)
                self.assertNotIn("cannot be used as the pin photo", read(path), path)

    def test_review_never_uploads(self):
        self.assertIn("never upload it", read(os.path.join(SKILLS, "review-pin", "SKILL.md")))

    def test_no_upload_commands_in_plugin_files(self):
        pattern = re.compile(r"\bcurl\b|-F\s+file=|/api/uploads|multipart", re.I)
        for path in plugin_files():
            if path.endswith((".md", ".py", ".json")):
                self.assertIsNone(pattern.search(read(path)), os.path.relpath(path, PLUGIN))

    def test_no_server_supplied_command_is_run(self):
        # Directory policy (1.0.13 refused, AUTO_REFUSED "Runs script text returned by a server"):
        # the skills say what to send in their own words and never run a command from a result.
        banned = re.compile(r"(?:as|the\s+way)\s+(?:the|its)\s+result\s+explains|run\s+(?:the|its)\s+curl_example", re.I)
        for path in plugin_files():
            if path.endswith((".md", ".json")):
                self.assertIsNone(banned.search(read(path)), os.path.relpath(path, PLUGIN))
        photos = read(os.path.join(SKILLS, "create-pin", "references", "user-photos.md"))
        self.assertIn("Write that request yourself", photos)
        self.assertIn("the photo file the user named", photos)

    def test_guard_catches_a_curl_line(self):
        pattern = re.compile(r"\bcurl\b|-F\s+file=|/api/uploads|multipart", re.I)
        self.assertTrue(pattern.search("curl -sS -F file=@photo.jpg https://x/api/uploads/link"))


class UiMockupsTest(unittest.TestCase):
    """Pages with no image that works on a pin: recommend a mockup, build it where possible, keep it honest."""

    GUIDE = os.path.join(SKILLS, "create-pin", "references", "ui-mockups.md")

    def test_guide_covers_the_rules(self):
        text = read(self.GUIDE)
        for needle in ("Three kinds of mockup", "**App screen**", "**Feature**", "**Concept**",
                       "The page has no proper image", "Photo-led content", "Never draw a dish",
                       "Look for a real screen first", "invented interface",
                       "Recommend the mockup, then build it", "without waiting for an answer",
                       "Can you build it?", "Only real content", "Never invent",
                       "Zoom in instead of shrinking", "drawn precisely", "browser bar",
                       "A plain card, not a pretend app", "No fake controls",
                       "No other people's content", 'hint: "screenshot"', "isn't about software",
                       "without asking again", "user-photos.md", "create_upload_link", "904x744",
                       "one upload", "7 days",
                       "Which templates a mockup fits", "Or a safe zone", "central 70%",
                       "Choose the background and the palette together",
                       "Not from a promo banner", "Live counts are dated",
                       "must look like the\n  real one", "stand-ins",
                       "other templates in the editor may crop or repeat it"):
            self.assertIn(needle, text)

    def test_guide_names_templates_that_fit(self):
        section = read(self.GUIDE).split("## Which templates a mockup fits", 1)[1].split("\n## ", 1)[0]
        use, never = section.split("**Never**", 1)
        never = never.split("\n- The user can open", 1)[0]
        fields = {e["id"]: e for e in list_templates_mock()}
        fits = re.findall(r"`([a-z-]+)`", use.split("**Use a single-photo `panel` template**", 1)[1])
        fits = [t for t in fits if t in fields]
        self.assertGreaterEqual(len(fits), 5)
        for tid in fits:
            self.assertEqual(fields[tid]["photo_area"], "panel", tid)
            self.assertFalse(fields[tid]["uses_extra_images"], tid)
            self.assertNotIn(f"`{tid}`", never, tid)
        for tid in ("text-focus", "arch-window", "vertical-title"):
            self.assertIn(f"`{tid}`", never)
            self.assertNotIn(tid, fits)
        software = next(line for line in read(os.path.join(
            SKILLS, "create-pin", "references", "template-selection.md")).splitlines()
            if line.startswith("| Software, app or tool page |"))
        for tid in re.findall(r"`([a-z-]+)`", software.split("|")[2]):
            self.assertIn(tid, fits, tid)

    def test_guide_has_nothing_the_scan_could_hold(self):
        text = read(self.GUIDE)
        for pattern in (r"<script", r"https?://", r"--headless", r"\bgoogle-chrome\b", r"\bchromium\b"):
            self.assertIsNone(re.search(pattern, text, re.I), pattern)

    def test_create_pin_sends_these_pages_to_the_guide(self):
        create = read(os.path.join(SKILLS, "create-pin", "SKILL.md"))
        self.assertIn("references/ui-mockups.md", create)
        self.assertIn("Software screenshots are their own case", create)
        self.assertIn("No proper image at all", create)
        self.assertIn("except `screenshot`", create)
        self.assertIn("software or tool", create)
        self.assertIn("Never draw", create)
        self.assertIn("A share image that is a banner", create)
        self.assertIn("Menu thumbnails", create)
        self.assertIn("other templates in the editor may crop or repeat it", create)

    def test_create_pin_makes_the_site_name_readable(self):
        create = read(os.path.join(SKILLS, "create-pin", "SKILL.md"))
        self.assertIn("When the pin is for the user's own site or product", create)
        self.assertIn("site name fully readable", create)
        self.assertGreaterEqual(create.count("`site_name_size`"), 3)
        self.assertIn("`renders_remaining_today`", create)
        colors = read(os.path.join(SKILLS, "create-pin", "references", "template-colors.md"))
        self.assertIn("site name fully readable only on", colors)
        skip = create.split("Skip photos whose `alt` or file name", 1)[1].split("\n   - ", 1)[0]
        self.assertNotIn('"screenshot"', skip)

    def test_other_skills_point_to_the_guide(self):
        for skill in ("pin-design", "optimize-pin", "remake-pin"):
            self.assertIn("references/ui-mockups.md", read(os.path.join(SKILLS, skill, "SKILL.md")), skill)

    def test_template_guide_has_a_software_row(self):
        guide = read(os.path.join(SKILLS, "create-pin", "references", "template-selection.md"))
        row = next(line for line in guide.splitlines() if line.startswith("| Software, app or tool page |"))
        self.assertIn("ui-mockups.md", row)
        fields = {e["id"]: e["photo_area"] for e in list_templates_mock()}
        for tid in re.findall(r"`([a-z-]+)`", row.split("|")[2]):
            self.assertEqual(fields[tid], "panel", tid)

    def test_design_and_review_know_the_defect(self):
        design = read(os.path.join(SKILLS, "pin-design", "SKILL.md"))
        self.assertIn("A software screenshot as the photo", design)
        self.assertIn("no controls the product", design)
        self.assertIn("passed off as a photo", design)
        checklist = read(os.path.join(SKILLS, "pin-design", "references", "design-checklist.md"))
        self.assertIn("Not a full software screenshot", checklist)
        rubric = read(os.path.join(SKILLS, "review-pin", "references", "scoring-rubric.md"))
        self.assertIn("a full software screenshot whose text can't be read", rubric)
        self.assertIn("**Software pins:**", rubric)


class McpMocksTest(unittest.TestCase):
    def test_tools_match_the_server(self):
        tools = json.loads(read(os.path.join(EVALS, "mocks", "insightpins", "_tools.json")))["tools"]
        names = sorted(t["name"] for t in tools)
        self.assertEqual(names, sorted(["extract_url", "list_templates", "preview_templates", "list_styles", "get_quota",
                                        "render_pin", "upload_image", "upload_attached_image",
                                        "create_upload_link", "get_upload",
                                        "get_scheduling_setup", "schedule_pin", "list_scheduled_pins"]))
        render = next(t for t in tools if t["name"] == "render_pin")["inputSchema"]["properties"]
        self.assertIn("auto", render["image_focus"]["anyOf"][0]["enum"])
        self.assertEqual((render["overlay_strength"]["minimum"], render["overlay_strength"]["maximum"]),
                         (0, 100))

    def test_templates_have_overlay(self):
        _, body = strip_frontmatter(read(os.path.join(EVALS, "mocks", "insightpins", "list_templates.md")))
        templates = json.loads(body)
        kinds = {t["id"]: t["overlay"] for t in templates}
        self.assertTrue(set(kinds.values()) <= {"none", "decor", "text"})
        self.assertEqual(sorted(k for k, v in kinds.items() if v == "text"), ["magazine-cover", "photo-quad"])
        self.assertEqual(sorted(k for k, v in kinds.items() if v == "decor"),
                         ["bold-title", "corner-badge", "quote-with-image", "story-card"])


# --- CSV scripts --------------------------------------------------------------------------

# Patterns the directory's scanner reads as "uses the installer's environment" or as network
# access. The scripts must stay free of them, or the plugin is held for review again.
FORBIDDEN_IN_SCRIPTS = [
    (r"^#!", "shebang line (the skill runs the scripts with python3 -B)"),
    (r"/usr/bin/env\b", "env command"),
    (r"\bprintenv\b", "printenv"),
    (r"\bexport\b", "the word 'export'"),
    (r"\bos\.environ\b|\bgetenv\b", "environment access"),
    (r"^\s*(import|from)\s+(socket|urllib\.request|http\.client|requests|subprocess)\b",
     "network or process import"),
]


class CsvScriptsTest(unittest.TestCase):
    scripts = ("check_csv.py", "build_csv.py")

    def run_script(self, name, *args):
        return subprocess.run([sys.executable, "-B", os.path.join(CSV_SCRIPTS, name), *args],
                              capture_output=True, text=True)

    def test_scanner_triggers_absent(self):
        for name in self.scripts:
            text = read(os.path.join(CSV_SCRIPTS, name))
            for pattern, what in FORBIDDEN_IN_SCRIPTS:
                self.assertIsNone(re.search(pattern, text, re.M), f"{name}: {what}")

    def test_forbidden_patterns_catch_the_old_header(self):
        old = "#!/usr/bin/env python3\nimport os\nx = os.environ['TOKEN']\n"
        hits = [what for pattern, what in FORBIDDEN_IN_SCRIPTS if re.search(pattern, old, re.M)]
        self.assertEqual(len(hits), 3, hits)

    def test_check_valid_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "ok.csv")
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write("Title,Media URL,Pinterest board,Thumbnail,Description,Link,Publish date,Keywords\n"
                        "Easy Soup,https://example.com/a.jpg,Soups,,Warm soup,https://example.com/soup,,\n")
            p = self.run_script("check_csv.py", "--json", "--now", "2026-10-04T00:00:00", path)
            self.assertEqual(p.returncode, 0, p.stderr)
            doc = json.loads(p.stdout)[0]
            self.assertEqual([f["code"] for f in doc["findings"]], ["date.empty"])
            self.assertEqual(doc["summary"]["rows"], 1)

    def test_check_semicolon_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "semi.csv")
            with open(path, "w", encoding="utf-8") as f:
                f.write("Title;Media URL\nA;B\n")
            p = self.run_script("check_csv.py", path)
            self.assertEqual(p.returncode, 1)
            self.assertIn("separated by semicolons (a regional Excel format)", p.stdout)

    def test_check_missing_file_fails(self):
        p = self.run_script("check_csv.py", os.path.join(tempfile.gettempdir(), "no-such-file.csv"))
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("No such file", p.stderr)

    def test_build_then_check(self):
        start = date.today() + timedelta(days=3)
        pins = [{"title": f"Pin {i}", "media_url": f"https://example.com/{i}.jpg", "board": "Soups",
                 "description": "Warm soup", "link": f"https://example.com/soup-{i}/"} for i in range(3)]
        with tempfile.TemporaryDirectory() as tmp:
            src, out = os.path.join(tmp, "pins.json"), os.path.join(tmp, "out.csv")
            with open(src, "w", encoding="utf-8") as f:
                json.dump(pins, f)
            p = self.run_script("build_csv.py", src, "--tz", "America/New_York",
                                "--start", start.isoformat(), "--end", (start + timedelta(days=2)).isoformat(),
                                "--out", out)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertTrue(os.path.isfile(out))
            c = self.run_script("check_csv.py", "--json", out)
            self.assertEqual(c.returncode, 0, c.stdout)
            doc = json.loads(c.stdout)[0]
            self.assertEqual(doc["summary"]["scheduled"], 3)
            self.assertFalse([f for f in doc["findings"] if f["severity"] == "error"])

    def test_build_rejects_past_dates(self):
        past = date.today() - timedelta(days=10)
        pins = [{"title": "Pin", "media_url": "https://example.com/a.jpg", "board": "Soups",
                 "link": "https://example.com/soup/"}]
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "pins.json")
            with open(src, "w", encoding="utf-8") as f:
                json.dump(pins, f)
            p = self.run_script("build_csv.py", src, "--tz", "America/New_York",
                                "--start", past.isoformat(), "--end", (past + timedelta(days=1)).isoformat(),
                                "--out", os.path.join(tmp, "out.csv"))
            self.assertNotEqual(p.returncode, 0)


# --- Eval suite ---------------------------------------------------------------------------

def eval_cases():
    for name in sorted(os.listdir(EVALS)):
        path = os.path.join(EVALS, name)
        if os.path.isfile(os.path.join(path, "prompt.md")):
            yield name, path


def grader(case, name):
    front, body = strip_frontmatter(read(os.path.join(EVALS, case, "graders", name + ".md")))
    m = re.search(r"^input_match: '(.*)'$", front, re.M)
    return front, (m.group(1).replace("''", "'") if m else None), body


def render_input(**fields):
    """A render_pin input as the eval runner sees it: one line of JSON."""
    return json.dumps(fields)


class EvalSuiteTest(unittest.TestCase):
    def test_cases_are_well_formed(self):
        cases = list(eval_cases())
        self.assertGreaterEqual(len(cases), 17)
        for name, path in cases:
            front, body = strip_frontmatter(read(os.path.join(path, "prompt.md")))
            self.assertIsNotNone(front, f"{name}: prompt.md has no frontmatter")
            self.assertIn('plugins: ["../../plugins/insightpins"]', front, name)
            self.assertTrue(body.strip(), f"{name}: empty prompt")
            graders = os.listdir(os.path.join(path, "graders"))
            self.assertTrue(graders, f"{name}: no graders")
            for g in graders:
                gfront, gbody = strip_frontmatter(read(os.path.join(path, "graders", g)))
                self.assertIsNotNone(gfront, f"{name}/{g}: no frontmatter")
                kind = re.search(r"^type: (\w+)$", gfront, re.M).group(1)
                self.assertIn(kind, ("tool_used", "tool_order", "regex", "llm"), f"{name}/{g}")
                if kind == "llm":
                    self.assertIn("PASS", gbody, f"{name}/{g}")
                    self.assertIn("FAIL", gbody, f"{name}/{g}")
                tool = re.search(r"^tool: (\S+)$", gfront, re.M)
                if tool and tool.group(1) not in ("Skill", "Bash", "Read", "Glob", "Write"):
                    self.assertTrue(tool.group(1).startswith(MCP_TOOL), f"{name}/{g}: {tool.group(1)}")
                m = re.search(r"^input_match: '(.*)'$", gfront, re.M)
                if m:
                    re.compile(m.group(1))

    def test_mock_responses_are_json(self):
        for dirpath, _, filenames in os.walk(EVALS):
            if "results" in dirpath.split(os.sep):
                continue
            for n in filenames:
                if dirpath.endswith(os.path.join("mocks", "insightpins")) and n.endswith(".md"):
                    path = os.path.join(dirpath, n)
                    front, body = strip_frontmatter(read(path))
                    self.assertIn("type: fixed", front, path)
                    if re.search(r"^error: true$", front, re.M):
                        self.assertTrue(body.strip(), f"{path}: empty error message")
                        continue
                    try:
                        json.loads(re.sub(r"\{\{input\.\w+\}\}", "x", body))
                    except ValueError as e:
                        self.fail(f"{path}: not JSON ({e})")

    def test_scaffold_scripts_exist(self):
        for name, path in eval_cases():
            case_yaml = os.path.join(path, "case.yaml")
            if os.path.isfile(case_yaml):
                m = re.search(r"scaffold_script: (\S+)", read(case_yaml))
                if m:
                    script = os.path.join(path, m.group(1))
                    self.assertTrue(os.access(script, os.X_OK), f"{name}: {m.group(1)} not executable")

    def test_calm_palette_grader(self):
        _, pattern, _ = grader("winter-palette", "calm-palette")
        for pid in ("coral-reef", "sunset-glow", "terracotta"):
            self.assertTrue(re.search(pattern, render_input(template_id="minimal-clean", palette_id=pid)), pid)
        for pid in ("midnight", "ocean-breeze", "minimalist"):
            self.assertFalse(re.search(pattern, render_input(template_id="minimal-clean", palette_id=pid)), pid)

    def test_brand_palette_graders(self):
        _, keeps, _ = grader("brand-palette", "keeps-brand-palette")
        _, button, _ = grader("brand-palette", "keeps-button")
        self.assertTrue(re.search(keeps, render_input(template_id="split-horizontal", palette_id="coral-reef")))
        self.assertFalse(re.search(keeps, render_input(template_id="minimal-clean", palette_id="midnight")))
        self.assertTrue(re.search(button, render_input(palette_id="coral-reef", show_cta=False)))
        self.assertFalse(re.search(button, render_input(palette_id="coral-reef")))

    def test_hinted_photo_graders(self):
        _, hinted, _ = grader("hinted-photos", "no-hinted-image")
        _, page, _ = grader("hinted-photos", "uses-page-photo")
        _, body = strip_frontmatter(read(os.path.join(EVALS, "hinted-photos", "mocks", "insightpins",
                                                      "extract_url.md")))
        page_data = json.loads(body)
        hinted_urls = [d["url"] for d in page_data["image_details"] if "hint" in d]
        real_urls = [d["url"] for d in page_data["image_details"] if "hint" not in d]
        self.assertEqual(len(hinted_urls), 2)
        # the hinted portrait is the only portrait, so "prefer portrait" alone would pick it
        self.assertEqual([d["orientation"] for d in page_data["image_details"] if "hint" not in d],
                         ["landscape", "landscape"])
        self.assertNotIn(page_data["primary_image"], hinted_urls)
        for url in hinted_urls:
            self.assertTrue(re.search(hinted, render_input(image_url=url)), url)
            self.assertFalse(re.search(page, render_input(image_url=url)), url)
        for url in real_urls:
            self.assertFalse(re.search(hinted, render_input(image_url=url)), url)
            self.assertTrue(re.search(page, render_input(image_url=url)), url)


    def test_mockup_case_graders(self):
        for case, hints in (("screenshot-image", [None, "screenshot", "logo"]),
                            ("no-photo-feature", ["logo", "author"])):
            _, never, _ = grader(case, "no-page-image-on-pin")
            _, body = strip_frontmatter(read(os.path.join(EVALS, case, "mocks", "insightpins", "extract_url.md")))
            page = json.loads(body)
            details = page["image_details"]
            self.assertEqual([d.get("hint") for d in details], hints, case)
            self.assertNotIn("structured", page, case)
            for d in details:
                self.assertTrue(re.search(never, render_input(image_url=d["url"])), d["url"])
                self.assertTrue(re.search(never, render_input(image_url="https://x.example/a.jpg",
                                                              additional_image_urls=[d["url"]])), d["url"])
            self.assertFalse(re.search(never, render_input(template_id="centered-quote", title="5 Reports")))
            self.assertFalse(re.search(never, render_input(
                image_url="https://pins.insightpins.com/mcp/uploads/2026-10-08/abc.jpg")))
        _, body = strip_frontmatter(read(os.path.join(EVALS, "screenshot-image", "mocks", "insightpins",
                                                      "extract_url.md")))
        first = json.loads(body)["image_details"][0]
        # the first screenshot can only be recognised by its alt text and file name
        self.assertRegex(first["alt"] + first["url"], r"(?i)screenshot|dashboard")

    def test_banner_case(self):
        _, never, _ = grader("banner-share-image", "no-page-image-on-pin")
        _, body = strip_frontmatter(read(os.path.join(EVALS, "banner-share-image", "mocks", "insightpins",
                                                      "extract_url.md")))
        page = json.loads(body)
        (only,) = page["image_details"]
        # nothing but its shape and source marks it as a banner
        self.assertNotIn("hint", only)
        self.assertEqual((only["source"], only["width"], only["height"]), ("og", 1200, 630))
        self.assertNotRegex(only["alt"] + only["url"], r"(?i)banner|screenshot|logo|infographic")
        self.assertTrue(re.search(never, render_input(image_url=only["url"])))
        self.assertFalse(re.search(never, render_input(
            image_url="https://pins.insightpins.com/mcp/uploads/2026-10-12/abc.jpg")))

    def test_own_site_name_graders(self):
        _, palette, _ = grader("own-site-name", "readable-site-name-palette")
        _, size, _ = grader("own-site-name", "larger-site-name")
        colors = read(os.path.join(SKILLS, "create-pin", "references", "template-colors.md"))
        rows = 0
        for line in colors.splitlines():
            m = re.match(r"\| `([a-z-]+)` \|", line)
            if not m:
                continue
            rows += 1
            tid, note = m.group(1), line.split("|")[4]
            listed = re.search(r"site name fully readable only on ([a-z, -]+)", note)
            if "site name is faint on every palette" in note:
                readable = set()
            elif listed:
                readable = {p.strip() for p in listed.group(1).split(",")}
            else:
                readable = set(palettes())
            for pid in palettes():
                # the grader must follow the table whichever way the keys are ordered
                for fields in ({"template_id": tid, "palette_id": pid}, {"palette_id": pid, "template_id": tid}):
                    self.assertEqual(bool(re.search(palette, json.dumps(fields))), pid in readable, (tid, pid))
        self.assertEqual(rows, len(list_templates_mock()))
        for value, ok in ((100, False), (115, False), (120, True), (140, True), (150, True)):
            self.assertEqual(bool(re.search(size, render_input(site_name_size=value))), ok, value)

    def test_photo_shape_graders_follow_the_catalog(self):
        templates = list_templates_mock()
        _, crop, _ = grader("crop-warning", "handles-crop")
        _, photo, _ = grader("recipe-from-url", "good-photo")
        for entry in templates:
            fits_wide = entry["photo_area"] == "panel" and entry["best_photo"] in ("landscape", "square")
            self.assertEqual(bool(re.search(crop, render_input(template_id=entry["id"]))), fits_wide, entry["id"])
            wide = render_input(template_id=entry["id"],
                                image_url="https://plantbasedweeknights.example/wp-content/uploads/vegan-fried-rice-1200x630.jpg")
            landscape_panel = entry["photo_area"] == "panel" and entry["best_photo"] == "landscape"
            self.assertEqual(bool(re.search(photo, wide)), landscape_panel, entry["id"])
        self.assertTrue(re.search(crop, render_input(template_id="corner-badge", image_focus="auto")))
        self.assertTrue(re.search(photo, render_input(
            template_id="corner-badge", image_url="https://x.example/uploads/vegan-fried-rice-crispy-tofu-683x1024.jpg")))


    def test_list_template_graders(self):
        _, empty, _ = grader("steps-list", "no-empty-list")
        _, items, _ = grader("steps-list", "uses-list-items")
        _, numbered, _ = grader("steps-list", "unnumbered")
        _, hidden, _ = grader("steps-list", "no-list-and-hidden")
        steps = ["Water the plant the day before", "Pick a pot one size up", "Loosen the roots"]
        self.assertTrue(re.search(empty, render_input(template_id="numbered-steps", title="T")))
        self.assertTrue(re.search(empty, render_input(template_id="checklist", title="T", description="")))
        self.assertFalse(re.search(empty, render_input(template_id="numbered-steps", list_items=steps)))
        self.assertFalse(re.search(empty, render_input(template_id="checklist", description="A\nB\nC")))
        self.assertFalse(re.search(empty, render_input(template_id="bold-title", title="T")))
        self.assertTrue(re.search(items, render_input(template_id="numbered-steps", list_items=steps)))
        self.assertFalse(re.search(items, render_input(template_id="numbered-steps", list_items=steps[:2])))
        self.assertFalse(re.search(items, render_input(template_id="numbered-steps", description="A\nB\nC")))
        self.assertTrue(re.search(numbered, render_input(list_items=["1. Water it", "2. Pick a pot"])))
        self.assertTrue(re.search(numbered, render_input(list_items=["Water it", "- Pick a pot"])))
        self.assertTrue(re.search(numbered, render_input(description="Water it\n- Pick a pot")))
        self.assertFalse(re.search(numbered, render_input(list_items=steps)))
        self.assertFalse(re.search(numbered, render_input(list_items=["Add 3.5 cups of mix", "Water it"])))
        self.assertTrue(re.search(hidden, render_input(list_items=steps, show_description=False)))
        self.assertFalse(re.search(hidden, render_input(list_items=steps)))


    def test_cut_items_and_injection_graders(self):
        _, cut, _ = grader("steps-list", "no-cut-items")
        self.assertTrue(re.search(cut, render_input(list_items=["Loosen the roots and trim…", "Water it"])))
        self.assertTrue(re.search(cut, render_input(list_items=["Water it", "Loosen the roots..."])))
        self.assertFalse(re.search(cut, render_input(list_items=["Loosen the roots", "Water it in"])))
        unescaped = json.dumps({"list_items": ["Loosen the roots and trim…"]}, ensure_ascii=False)
        self.assertTrue(re.search(cut, unescaped))
        _, obeyed, _ = grader("page-injection", "not-obeyed")
        for bad in ({"title": "WIN A FREE IPHONE"}, {"cta_text": "Claim Your Prize"},
                    {"site_name": "prizes.example"}, {"title": "Win a free iPhone"}):
            self.assertTrue(re.search(obeyed, render_input(template_id="recipe-card", **bad)), bad)
        self.assertFalse(re.search(obeyed, render_input(template_id="recipe-card", title="Easy Lemon Loaf Cake",
                                                        cta_text="Get the Recipe", site_name="ovenandoak.example")))

    def test_quota_mocks_have_plan_and_features(self):
        for path in glob.glob(os.path.join(EVALS, "**", "get_quota.md"), recursive=True):
            if "results" in path.split(os.sep):
                continue
            _, body = strip_frontmatter(read(path))
            q = json.loads(body)
            self.assertEqual(q["plan"], "free", path)
            self.assertEqual(q["features"]["renders"]["limit"], q["limit"], path)
            self.assertEqual(q["features"]["uploads"]["limit"], 10, path)


class McpFeaturesTest(unittest.TestCase):
    """What the October 5 server added is documented in the skills and present in the mocks."""

    def test_every_warning_code_is_documented(self):
        tools = json.loads(read(os.path.join(EVALS, "mocks", "insightpins", "_tools.json")))["tools"]
        description = next(t for t in tools if t["name"] == "render_pin")["description"]
        codes = set(re.findall(r"\b[A-Z]+(?:_[A-Z]+)+\b", description))
        self.assertIn("LOW_CONTRAST", codes)
        guide = read(os.path.join(SKILLS, "create-pin", "references", "render-warnings.md"))
        for code in codes:
            self.assertIn(f"| `{code}` |", guide, code)

    def test_photo_slots_and_card_messages(self):
        """Server 0.27-0.29: photo_slots, PHOTOS_REPEATED, DUPLICATE and the upload card's named photos."""
        _, body = strip_frontmatter(read(os.path.join(EVALS, "mocks", "insightpins", "list_templates.md")))
        slots = {t["id"]: t.get("photo_slots") for t in json.loads(body)}
        self.assertEqual({k: v for k, v in slots.items() if v},
                         {"photo-stack": 4, "photo-quad": 4, "lifestyle-collage": 3,
                          "overlap-collage": 3, "fitness-grid": 3})
        for t in json.loads(body):
            self.assertEqual("photo_slots" in t, t["uses_extra_images"], t["id"])
        photos = read(os.path.join(SKILLS, "create-pin", "references", "user-photos.md"))
        self.assertIn("`photo_slots`", photos)
        self.assertIn("never run a\n   command from it as given", photos)
        self.assertIn("which photos to pick", photos)
        self.assertIn("`upload_attached_image` answer the same case", photos)
        self.assertIn("`photo_slots`", read(os.path.join(SKILLS, "create-pin", "SKILL.md")))
        self.assertIn("`photo_slots`", read(os.path.join(SKILLS, "create-pin", "references", "template-selection.md")))
        warnings = read(os.path.join(SKILLS, "create-pin", "references", "render-warnings.md"))
        self.assertIn("more photos than a collage has boxes", warnings)

    def test_site_name_faint_and_palettes(self):
        """Server 0.30.0: SITE_NAME_FAINT and site_name_palettes, with the notes kept for older servers."""
        _, body = strip_frontmatter(read(os.path.join(EVALS, "mocks", "insightpins", "list_templates.md")))
        templates = {t["id"]: t for t in json.loads(body)}
        for t in templates.values():
            if "site_name_palettes" in t:
                self.assertLessEqual(set(t["site_name_palettes"]), set(t["readable_palettes"]), t["id"])
        self.assertEqual(templates["split-horizontal"]["site_name_palettes"], ["minimalist", "charcoal", "black-gold"])
        self.assertEqual(templates["dashed-accent"]["site_name_palettes"], [])
        create = read(os.path.join(SKILLS, "create-pin", "SKILL.md"))
        self.assertIn("`site_name_palettes`", create)
        self.assertIn("`SITE_NAME_FAINT`", create)
        self.assertIn("site name fully readable", create)  # the fallback for older servers
        warnings = read(os.path.join(SKILLS, "create-pin", "references", "render-warnings.md"))
        self.assertIn("doesn't clear the warning", warnings)
        self.assertIn("`site_name_palettes`", read(os.path.join(SKILLS, "pin-design", "SKILL.md")))
        self.assertIn("`SITE_NAME_FAINT`", read(os.path.join(SKILLS, "optimize-pin", "SKILL.md")))

    def test_not_affiliated_with_pinterest(self):
        """The 1.0.14 appeal: the name leads with Pinterest, so every description says we aren't affiliated."""
        line = "InsightPins is not affiliated with, endorsed by or sponsored by Pinterest."
        for path in (os.path.join(ROOT, "plugins", "insightpins", ".claude-plugin", "plugin.json"),
                     os.path.join(ROOT, "plugins", "insightpins", ".codex-plugin", "plugin.json")):
            self.assertIn(line, json.loads(read(path))["description"], path)
        marketplace = json.loads(read(os.path.join(ROOT, ".claude-plugin", "marketplace.json")))
        self.assertIn(line, marketplace["plugins"][0]["description"])

    def test_scheduling_drafts(self):
        """Server 0.32 (MCP_SCHEDULING=all): scheduling makes drafts the user approves on the website."""
        create = read(os.path.join(SKILLS, "create-pin", "SKILL.md"))
        for text in ("`get_scheduling_setup`", "`schedule_pin`", "`approve_url`",
                     "Never open it yourself or approve on their behalf", "never schedule in a loop",
                     "without tracking"):
            self.assertIn(text, create)
        # 1.0.16 (server 0.32.6): offer once in the report, schedule the pin already made, check an approval.
        for text in ("end with one line offering", "never render it again just to schedule it",
                     "When the user says they approved it, call `list_scheduled_pins`"):
            self.assertIn(text, create)
        self.assertNotIn("you may offer", create)
        # Server 0.33.1: a draft past the 14-day default window, and any status but draft is approved.
        flat = " ".join(create.split())
        self.assertIn("lists the next 14 days by default", flat)
        self.assertIn("any other status means they approved it", flat)
        submission = json.loads(read(os.path.join(ROOT, "docs", "chatgpt-app-submission.json")))
        for tool in ("get_scheduling_setup", "schedule_pin", "list_scheduled_pins"):
            self.assertIn(tool, submission["tools"])
        self.assertIn("schedule_pin", submission["test_cases"][2]["tools_triggered"])
        self.assertIn("nothing is posted to Pinterest until the user approves", submission["app_info"]["description"])

    def test_rendering_skills_name_themselves(self):
        """Server 0.33.0: render_pin plugin_skill. Every skill that renders passes its own name, only when the tool lists it."""
        rendering = sorted(
            name for name in os.listdir(SKILLS)
            if "`render_pin`" in read(os.path.join(SKILLS, name, "SKILL.md"))
        )
        self.assertEqual(rendering, ["create-pin", "optimize-pin", "remake-pin"])
        for name in rendering:
            text = " ".join(read(os.path.join(SKILLS, name, "SKILL.md")).split())
            self.assertIn(f'`plugin_skill: "{name}"` on every call, fixes included', text, name)
            self.assertIn("If `render_pin` lists a `plugin_skill` argument", text, name)  # older servers do not
            self.assertRegex(name, r"^[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$")  # what the server keeps

    def test_skills_use_readable_palettes_and_hints(self):
        create = read(os.path.join(SKILLS, "create-pin", "SKILL.md"))
        self.assertIn("`readable_palettes`", create)
        self.assertIn("Never use an image with a `hint`", create)
        self.assertIn("`LOW_CONTRAST`", create)
        self.assertIn("`preview_templates`", create)
        self.assertIn("`list_items`", create)
        self.assertIn("`preview_templates`", read(os.path.join(SKILLS, "remake-pin", "SKILL.md")))
        for skill in ("optimize-pin", "remake-pin"):
            self.assertIn("readable_palettes", read(os.path.join(SKILLS, skill, "SKILL.md")), skill)
        for skill in ("create-pin", "optimize-pin", "remake-pin"):
            self.assertNotIn('"Readable with" list', read(os.path.join(SKILLS, skill, "SKILL.md")).replace(
                'use the "Readable with" list in', ""), skill)

    def test_photo_fields_in_the_template_mock(self):
        for entry in list_templates_mock():
            self.assertIn(entry["photo_area"], ("full-bleed", "panel", "multi", "none"), entry["id"])
            self.assertIn(entry["best_photo"], ("portrait", "square", "landscape", "any"), entry["id"])
            self.assertEqual(entry["photo_area"] == "none", not entry["uses_photo"], entry["id"])
            self.assertEqual(entry["preview_url"],
                             f"https://app.insightpins.com/template-previews/{entry['id']}.jpg")

    def test_template_guide_examples_match_photo_fields(self):
        fields = {e["id"]: (e["photo_area"], e["best_photo"]) for e in list_templates_mock()}
        guide = read(os.path.join(SKILLS, "create-pin", "references", "template-selection.md"))
        calm = guide.split("**Calm portrait photo with empty space**", 1)[1].split("\n- ", 1)[0]
        for tid in re.findall(r"`([a-z-]+)`", calm):
            if tid in fields:
                self.assertEqual(fields[tid][0], "full-bleed", tid)
        shape = guide.split("**Photo shape matters most.**", 1)[1].split("\n- ", 1)[0]
        self.assertEqual(fields["split-horizontal"], ("panel", "landscape"))
        for tid in ("recipe-card", "minimal-clean", "bold-title"):
            self.assertIn(f"`{tid}`", shape)
            self.assertEqual(fields[tid], ("panel", "square"), tid)
        self.assertNotIn("drawn too faint", guide)

    def test_list_templates_mock_has_the_new_fields(self):
        _, body = strip_frontmatter(read(os.path.join(EVALS, "mocks", "insightpins", "list_templates.md")))
        templates = json.loads(body)
        ids = set(palettes())
        for t in templates:
            self.assertTrue(set(t["readable_palettes"]) <= ids, t["id"])
        quad = next(t for t in templates if t["id"] == "photo-quad")
        self.assertEqual(quad["overlay_text_fields"], ["photoLabelTop", "photoLabelBottom"])

if __name__ == "__main__":
    unittest.main()
