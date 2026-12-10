#!/usr/bin/env python3
"""Generate docs/PHASE0_CEO_CHECKLIST.md from steps.json, so the two can never drift.

Usage: python3 tools/generate_checklist.py          (writes the file)
       python3 tools/generate_checklist.py --check  (exits 1 if the file is out of date)
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "wizard"))
from core import MAINTAINER_STEPS_PATH, load_steps, numbering  # noqa: E402  (the same steps and numbers the wizard shows)

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STEPS = os.path.join(REPO, "steps.json")
OUT = os.path.join(REPO, "docs", "PHASE0_CEO_CHECKLIST.md")

HEADER = """# Setup steps (reference)

> **Do not fill this in by hand, and do not edit it.** The setup wizard walks you through every step below: double-click `bootstrapper/Initialize.command`. This file is **generated from `steps.json`** by `tools/generate_checklist.py`, so it always matches the wizard. To change a step, change `steps.json` and run the generator.

Numbers are stable: **3.2** always means the same step, and **3.2.1** an instruction or question inside it. A step hidden for some setups (for example in local-only mode) leaves a gap rather than renumbering the rest. Names in angle brackets, such as `<agent-username>`, are values you choose in the wizard. Every question has a default, and defaults are suggestions, never requirements.

Sections numbered **M1, M2, …** are for the **maintainer** only: the owner of the brand, building the whole enterprise from scratch (domain, email, npm scope, hosting). They come from `steps.maintainer.json` and appear only when the wizard is started with `Initialize.command --maintainer`. Everyone else never sees them."""


def angle(text):
    """{agent_username} -> <agent-username>"""
    return re.sub(r"\{([a-z_]+)\}", lambda m: "<%s>" % m.group(1).replace("_", "-"), text)


MODE_NAMES = {"agent": "separate agent account", "own": "your own account", "local": "local only"}


def when_text(when):
    bits = []
    for k, v in when.items():
        vals = v if isinstance(v, list) else [v]
        if k == "github_mode":
            bits.append("GitHub mode is " + " or ".join(MODE_NAMES.get(x, x) for x in vals))
        else:
            bits.append("%s is %s" % (k.replace("_", " "), " or ".join("`%s`" % x for x in vals)))
    return " and ".join(bits)


def render_blocks(blocks, item_nums):
    out = []
    for bi, b in enumerate(blocks):
        t = b["type"]
        if b.get("when"):
            out.append("*Only when %s:*" % when_text(b["when"]))
        if t == "p":
            out.append(angle(b["text"]))
        elif t == "note":
            out.append("> " + angle(b["text"]))
        elif t == "list":
            out.append("\n".join("- **%s** %s" % (item_nums[bi][k], angle(i)) for k, i in enumerate(b["items"])))
        elif t == "links":
            out.append("\n".join("- [%s](%s)" % (l["label"], l["url"]) for l in b["items"]))
        elif t == "copy":
            out.append("%s: `%s`" % (b["label"], angle(b["value"])))
        elif t == "reminder":
            out.append("Calendar reminder %d days from today: %s. The wizard offers buttons for Apple Calendar and Google Calendar." % (b["daysFromNow"], b["title"]))
        elif t == "data":
            out.append("%s: shown by the wizard (a public key, safe to copy)" % b["label"])
    return out


def render_fields(fields, nums):
    rows = ["| # | Question | Default | Notes |", "| :--- | :--- | :--- | :--- |"]
    for fi, f in enumerate(fields):
        default = f.get("default", "")
        if isinstance(default, list):
            default = ", ".join(default)
        if f["type"] == "select" and default:
            default = {o["value"]: o["label"] for o in f["options"]}.get(default, default)
        default = angle(str(default)) if default else ("none (required)" if f.get("required") else "none")
        if f["type"] == "select":
            opts = ", ".join(o["label"] for o in f["options"])
            note = "One of: %s." % opts
        elif f["type"] == "multiselect":
            note = "Any of: %s." % ", ".join(o["label"] for o in f["options"])
        else:
            note = ""
        if f.get("help"):
            note = (note + " " + f["help"]).strip()
        if f.get("private"):
            note = (note + " **Private:** saved to your secrets file only, never shown again.").strip()
        rows.append("| %s | %s | %s | %s |" % (nums[fi], f["label"], default.replace("|", "\\|") or "none", note.replace("|", "\\|")))
    return "\n".join(rows)


def render():
    spec = load_steps(STEPS, MAINTAINER_STEPS_PATH)
    maint = {s["id"] for s in spec["sections"] if s.get("maintainer")}
    sections = {s["id"]: s["title"] for s in spec["sections"]}
    nums, sec_nums = numbering(spec)
    parts = [HEADER]
    seen = None
    for st in spec["steps"]:
        if st["section"] != seen:
            seen = st["section"]
            parts.append("---\n\n## %s. %s" % (sec_nums[seen], sections[seen]))
            if seen in maint:
                parts.append("*Maintainer only: shown with `Initialize.command --maintainer`.*")
        n = nums[st["id"]]
        parts.append("### %s %s" % (n["num"], st["title"]))
        meta = []
        when = st.get("when")
        if when:
            meta.append("*Only when %s.*" % when_text(when))
        if st.get("skippable"):
            meta.append("*Can be skipped for now.*")
        if st.get("summary"):
            parts.append(angle(st["summary"]))
        if meta:
            parts.append(" ".join(meta))
        if st.get("why"):
            parts.append("**Why this is needed.** " + st["why"])
        parts.extend(render_blocks(st.get("blocks", []), n["items"]))
        if st.get("fields"):
            parts.append(render_fields(st["fields"], n["fields"]))
        kind = st["type"]
        if kind == "action":
            parts.append("**The wizard does this for you** (button: \"%s\")." % st.get("button", "Run"))
        elif kind == "manual":
            if st.get("check"):
                parts.append("The wizard can check part of this for you.")
            parts.append("**You confirm:** %s." % st["confirm"])
        elif kind == "form" and any(f.get("private") for f in st["fields"]):
            parts.append("The wizard writes private values straight to your secrets file.")
    return "\n\n".join(parts).rstrip() + "\n"


def main(argv):
    text = render()
    if "--check" in argv:
        current = open(OUT, encoding="utf-8").read() if os.path.isfile(OUT) else ""
        if current != text:
            print("docs/PHASE0_CEO_CHECKLIST.md is out of date. Run: python3 tools/generate_checklist.py")
            return 1
        print("checklist is up to date")
        return 0
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(text)
    print("wrote %s" % os.path.relpath(OUT, REPO))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
