"""Wizard engine: step definitions, answers, progress, config, and the secrets file.

Python standard library only, and compatible with Python 3.9 (the version Apple's
Command Line Tools ship). Nothing here ever logs or returns a secret value.
"""
import datetime
import json
import os
import re
import subprocess
import tempfile
import threading
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
STEPS_PATH = os.path.join(REPO, "steps.json")
MAINTAINER_STEPS_PATH = os.path.join(REPO, "steps.maintainer.json")
TEMPLATE_SECRETS = os.path.join(REPO, "templates", "secrets.example.env")
UPSTREAM_PATH = os.path.join(REPO, "upstream.json")


def load_upstream(path=UPSTREAM_PATH):
    """Where to fetch the other repositories from. A fork edits upstream.json (Charter 2.13.13 g)."""
    try:
        with open(path, encoding="utf-8") as f:
            url = json.load(f)["organizationUrl"]
        if isinstance(url, str) and url.startswith("https://"):
            return url.rstrip("/")
    except (OSError, ValueError, KeyError):
        pass
    return "https://github.com/StarlightGrid"


UPSTREAM_ORG_URL = load_upstream()
OFFICIAL_ORG_URL = "https://github.com/StarlightGrid"   # used only to tell stock from fork


def git_out(path, *args):
    try:
        r = subprocess.run(["git", "-C", path] + list(args), capture_output=True, text=True, timeout=15)
        return r.returncode, r.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def repo_state(path):
    """clean, modified, or 'not a git clone'. (Diverged needs a fetch and belongs to the update tooling.)"""
    if not os.path.isdir(os.path.join(path, ".git")):
        return "not a git clone"
    code, out = git_out(path, "status", "--porcelain")
    if code != 0:
        return "unknown"
    return "modified" if out else "clean"


GITHUB_URL = re.compile(r"^(?:https://|ssh://git@|git@)github\.com[/:]([A-Za-z0-9-]+)(?:/.*)?$", re.I)


def github_org(url):
    """The owner in a GitHub URL, lowercased, however it was cloned (HTTPS or SSH); None if not GitHub."""
    m = GITHUB_URL.match((url or "").strip())
    return m.group(1).lower() if m else None


def edition_info(repo=REPO, upstream=None):
    """Stock: fetches from the official organization, is a clean clone of it, and has no local changes.
    Fork: anything else (Charter 2.13.13)."""
    upstream = (upstream or UPSTREAM_ORG_URL).rstrip("/")
    state = repo_state(repo)
    code, origin = git_out(repo, "remote", "get-url", "origin")
    origin = origin if code == 0 else ""
    official = lambda u: github_org(u) is not None and github_org(u) == github_org(OFFICIAL_ORG_URL)
    reasons = []
    if not official(upstream):
        reasons.append("it fetches from %s, not the official organization" % upstream)
    if origin and not official(origin):
        reasons.append("this copy was cloned from %s" % origin)
    if state == "modified":
        reasons.append("this copy has local changes")
    return {"edition": "fork" if reasons else "stock", "upstream": upstream, "origin": origin, "state": state, "reasons": reasons}

KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
SAFE_SECRET_VALUE = re.compile(r"^[A-Za-z0-9_.@+,:/=~-]*$")


def load_steps(path=STEPS_PATH, maintainer_path=None):
    """The step definitions. With maintainer_path, the maintainer-only sections (steps.maintainer.json) are
    merged in: each one goes right after the section it names in "after", and is marked "maintainer"."""
    with open(path, encoding="utf-8") as f:
        spec = json.load(f)
    if maintainer_path:
        with open(maintainer_path, encoding="utf-8") as f:
            extra = json.load(f)
        sections = list(spec["sections"])
        for sec in extra["sections"]:
            ids = [x["id"] for x in sections]
            if sec.get("after") not in ids:
                raise ValueError("maintainer section %s follows an unknown section %s" % (sec["id"], sec.get("after")))
            at = ids.index(sec["after"]) + 1
            while at < len(sections) and sections[at].get("maintainer"):
                at += 1                     # keep maintainer sections that follow the same one in file order
            sections.insert(at, dict({k: v for k, v in sec.items() if k != "after"}, maintainer=True))
        mine = {x["id"] for x in extra["sections"]}
        for st in extra["steps"]:
            if st["section"] not in mine:
                raise ValueError("maintainer step %s must be in a maintainer section" % st["id"])
        spec = dict(spec, sections=sections, steps=spec["steps"] + extra["steps"])
    ids = [s["id"] for s in spec["steps"]]
    if len(ids) != len(set(ids)):
        raise ValueError("the step files have duplicate step ids")
    order = [s["id"] for s in spec["sections"]]
    for s in spec["steps"]:
        if s["section"] not in order:
            raise ValueError("step %s has unknown section %s" % (s["id"], s["section"]))
    # steps run section by section, in file order within a section
    spec["steps"] = sorted(spec["steps"], key=lambda s: order.index(s["section"]))
    return spec


MODE_NAMES = {"agent": "separate agent account", "own": "your own account", "local": "local only"}


def when_parts(when):
    """Short human labels for a step's conditions, for example ['separate agent account', 'organization']."""
    parts = []
    for k, v in when.items():
        vals = v if isinstance(v, list) else [v]
        if k == "github_mode":
            parts.append(" or ".join(MODE_NAMES.get(x, x) for x in vals))
        elif k == "owner_type":
            parts.append(" or ".join({"organization": "organization owner", "personal": "personal owner"}.get(x, x) for x in vals))
        else:
            parts.append(" or ".join("%s %s" % (k.replace("_", " "), x) for x in vals))
    return parts


def inactive_reason(step):
    return "Only for: " + ", ".join(when_parts(step.get("when", {})))


def reminder_due(days):
    return datetime.date.today() + datetime.timedelta(days=int(days))


def reminder_view(b):
    """What the page needs for a calendar reminder: the date, and a Google Calendar link built from fixed text."""
    due = reminder_due(b.get("daysFromNow", 80))
    end = due + datetime.timedelta(days=1)
    q = urllib.parse.urlencode({"action": "TEMPLATE", "text": b.get("title", ""), "details": b.get("details", ""),
                                "dates": "%s/%s" % (due.strftime("%Y%m%d"), end.strftime("%Y%m%d"))}, quote_via=urllib.parse.quote)
    return {"date": due.isoformat(), "googleUrl": "https://calendar.google.com/calendar/render?" + q}


def numbering(spec):
    """Stable legal numbers from steps.json order, so a number always means the same thing.

    Sections are 1, 2, 3; maintainer-only sections are M1, M2, so they never shift the others. Steps are 1.1, 1.2. Within a step, the instructions (list items) and then the
    questions (fields) are 1.1.1, 1.1.2. A step that is hidden for some operators leaves a gap rather
    than renumbering the rest. Returns {step_id: {"num", "items": [[...] per block], "fields": [...]}}
    and {section_id: "n"}."""
    sec_num, n, m = {}, 0, 0
    for s in spec["sections"]:
        if s.get("maintainer"):
            m += 1
            sec_num[s["id"]] = "M%d" % m
        else:
            n += 1
            sec_num[s["id"]] = str(n)
    counts = {}
    out = {}
    for st in spec["steps"]:
        sec = st["section"]
        counts[sec] = counts.get(sec, 0) + 1
        num = "%s.%d" % (sec_num[sec], counts[sec])
        k = 0
        items = []
        for b in st.get("blocks", []):
            if b["type"] == "list":
                items.append(["%s.%d" % (num, k + i + 1) for i in range(len(b["items"]))])
                k += len(b["items"])
            else:
                items.append(None)
        fields = []
        for _f in st.get("fields", []):
            k += 1
            fields.append("%s.%d" % (num, k))
        out[st["id"]] = {"num": num, "items": items, "fields": fields}
    return out, sec_num


def atomic_write(path, text, mode=0o600):
    d = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".tmp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


# ---------------------------------------------------------------- secrets file

def secrets_get(path, key):
    """Return the value of KEY in the secrets file, or '' if missing or unset."""
    if not KEY_RE.match(key) or not os.path.isfile(path):
        return ""
    pat = re.compile(r"^%s=\s*([^\s#]*)" % re.escape(key))
    with open(path, encoding="utf-8") as f:
        for line in f:
            m = pat.match(line)
            if m:
                return m.group(1)
    return ""


def secrets_set(path, key, value):
    """Set KEY=value in the secrets file, keeping the template's trailing comment."""
    if not KEY_RE.match(key):
        raise ValueError("bad secret name")
    if not SAFE_SECRET_VALUE.match(value):
        raise ValueError("value contains characters that are not allowed in the secrets file")
    with open(path, encoding="utf-8") as f:
        lines = f.read().split("\n")
    pat = re.compile(r"^%s=(\s*)(\S*?)(\s*)(#.*)?$" % re.escape(key))
    done = False
    for i, line in enumerate(lines):
        m = pat.match(line)
        if m:
            comment = m.group(4)
            lines[i] = "%s=%s%s" % (key, value, ("  " + comment) if comment else "")
            done = True
            break
    if not done:
        if lines and lines[-1] == "":
            lines.insert(len(lines) - 1, "%s=%s" % (key, value))
        else:
            lines.append("%s=%s" % (key, value))
    atomic_write(path, "\n".join(lines), 0o600)


# ---------------------------------------------------------------- wizard state

class Wizard:
    def __init__(self, root=None, log=None, steps_path=STEPS_PATH, maintainer=False, maintainer_path=MAINTAINER_STEPS_PATH):
        self.root = os.path.realpath(root or os.environ.get("STARLIGHT_ROOT") or os.path.dirname(REPO))
        self.operator = os.path.join(self.root, "operator")
        self.maintainer = bool(maintainer)
        self.spec = load_steps(steps_path, maintainer_path if self.maintainer else None)
        self.steps = self.spec["steps"]
        self.by_id = {s["id"]: s for s in self.steps}
        self.nums, self.sec_nums = numbering(self.spec)
        self.progress_path = os.path.join(self.operator, "progress.json")
        self.config_path = os.path.join(self.operator, "starlight.config.json")
        self.lock = threading.RLock()
        self.data = {}          # per-step, in memory only (for example public keys)
        self.should_exit = False
        self._log = log or (lambda msg: None)
        os.makedirs(self.operator, exist_ok=True)
        self.progress = self._load_progress()

    # ---- logging (messages never contain values)
    def log(self, msg):
        self._log(msg)

    def label(self, step_id):
        """'3.2 github-owner': the legal number and the id, for logs."""
        n = self.nums.get(step_id)
        return "%s %s" % (n["num"], step_id) if n else step_id

    # ---- progress file
    def _load_progress(self):
        try:
            with open(self.progress_path, encoding="utf-8") as f:
                p = json.load(f)
            if p.get("version") == 1:
                p.setdefault("answers", {})
                p.setdefault("steps", {})
                p.setdefault("results", {})
                return p
        except (OSError, ValueError):
            pass
        return {"version": 1, "answers": {}, "steps": {}, "results": {}}

    def save(self):
        atomic_write(self.progress_path, json.dumps(self.progress, indent=2), 0o600)

    def reset(self):
        with self.lock:
            self.progress = {"version": 1, "answers": {}, "steps": {}, "results": {}}
            self.data = {}
            self.save()

    # ---- derived values and templating
    @property
    def answers(self):
        return self.progress["answers"]

    def expand(self, p):
        return os.path.abspath(os.path.expanduser(p)) if p else ""

    def context(self):
        a = self.answers
        support = os.path.join(os.path.dirname(self.root), os.path.basename(self.root) + "Support")
        base = self.expand(a.get("base")) or support
        feed = os.path.join(os.path.dirname(self.root), os.path.basename(self.root) + "Feed")
        owner = a.get("owner_name", "")
        ctx = {
            "root": self.root,
            "operator": self.operator,
            "base": base,
            "support": support,
            "feed": feed,
            "home": os.path.join(base, "home"),
            "secrets": os.path.join(base, "secrets"),
            "owner_type": a.get("owner_type", ""),
            "owner_name": owner,
            "slug": owner.lower(),
            "agent_username": a.get("agent_username", ""),
            "license": a.get("license", ""),
            "domain": a.get("domain", ""),
            "local_feed": a.get("local_feed", ""),
            "account_label": "your own GitHub account" if self.answer_or_default("github_mode") == "own" else "the agent account",
        }
        gid, user = self.progress.get("github_id", ""), a.get("agent_username", "")
        ctx["noreply_email"] = "%s+%s@users.noreply.github.com" % (gid, user) if gid and user else ""
        return ctx

    def secrets_file(self):
        return os.path.join(self.context()["secrets"], "starlight.secrets.env")

    def tpl(self, text, ctx=None):
        ctx = ctx or self.context()
        def sub(m):
            k = m.group(1)
            v = ctx.get(k)
            return m.group(0) if v in (None, "") else str(v)
        return re.sub(r"\{([a-z_]+)\}", sub, text)

    # ---- step visibility and status
    def visible(self, step):
        when = step.get("when")
        if not when:
            return True
        return all(self._matches(k, v) for k, v in when.items())

    def _matches(self, key, want):
        have = self.answer_or_default(key)
        return have in want if isinstance(want, list) else have == want

    def answer_or_default(self, key):
        """A question not answered yet counts as its default, so the step list does not jump around."""
        if key in self.answers:
            return self.answers[key]
        for s in self.steps:
            for f in s.get("fields", []):
                if f["key"] == key and isinstance(f.get("default"), str) and "{" not in f["default"]:
                    return f["default"]
        return None

    def visible_steps(self):
        return [s for s in self.steps if self.visible(s)]

    def status(self, step_id):
        return self.progress["steps"].get(step_id, {}).get("status", "pending")

    def set_status(self, step_id, status):
        self.progress["steps"][step_id] = {"status": status, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
        self.save()

    def current_id(self):
        for s in self.visible_steps():
            if self.status(s["id"]) not in ("done", "skipped"):
                return s["id"]
        return None

    def can_act(self, step_id):
        """A step can be acted on when every earlier visible step is done or skipped."""
        for s in self.visible_steps():
            if s["id"] == step_id:
                return True
            if self.status(s["id"]) not in ("done", "skipped"):
                return False
        return False

    # ---- rendering for the page
    def render_step(self, step, ctx):
        n = self.nums[step["id"]]
        out = {
            "id": step["id"], "num": n["num"], "section": step["section"], "type": step["type"],
            "title": step["title"], "summary": self.tpl(step.get("summary", ""), ctx),
            "why": self.tpl(step.get("why", ""), ctx),
            "prefill": ({"label": step["prefill"]["label"], "map": step["prefill"]["map"]} if step.get("prefill") else None),
            "status": self.status(step["id"]),
            "skippable": bool(step.get("skippable")),
            "button": step.get("button", "Run"),
            "confirm": step.get("confirm", ""),
            "hasCheck": bool(step.get("check")),
            "hasOpen": bool(step.get("onOpen")),
            "blocks": [], "fields": [],
            "result": self.progress["results"].get(step["id"]),
        }
        data = self.data.get(step["id"], {})
        for bi, b in enumerate(step.get("blocks", [])):
            if b.get("when") and not all(self._matches(k, v) for k, v in b["when"].items()):
                continue            # the block is for another mode; its number is left as a gap
            nb = dict(b)
            if n["items"][bi]:
                nb["nums"] = n["items"][bi]
            for k in ("text", "label", "value"):
                if k in nb:
                    nb[k] = self.tpl(nb[k], ctx)
            if "items" in nb:
                nb["items"] = [self.tpl(i, ctx) if isinstance(i, str) else i for i in nb["items"]]
            if b["type"] == "reminder":
                nb.update(reminder_view(b))
            if b["type"] == "data":
                cur = data
                for part in b["key"].split("."):
                    cur = cur.get(part, "") if isinstance(cur, dict) else ""
                nb["value"] = cur if isinstance(cur, str) else ""
            out["blocks"].append(nb)
        for fi, f in enumerate(step.get("fields", [])):
            nf = {k: v for k, v in f.items() if k not in ("secret_key", "pattern")}
            nf["num"] = n["fields"][fi]
            nf["default"] = self.tpl(f["default"], ctx) if isinstance(f.get("default"), str) else f.get("default", "")
            nf["defaultTemplate"] = f.get("default", "") if isinstance(f.get("default"), str) else ""
            if f.get("private"):
                nf["isSet"] = bool(secrets_get(self.secrets_file(), f["secret_key"])) if os.path.isfile(self.secrets_file()) else False
                nf["value"] = ""
            else:
                nf["value"] = self.answers.get(f["key"], "" if f["type"] != "multiselect" else [])
            out["fields"].append(nf)
        return out

    def state(self):
        with self.lock:
            ctx = self.context()
            steps = []
            for s in self.steps:
                if self.visible(s):
                    steps.append(dict(self.render_step(s, ctx), active=True))
                else:
                    steps.append({"id": s["id"], "num": self.nums[s["id"]]["num"], "section": s["section"], "title": s["title"],
                                  "active": False, "reason": inactive_reason(s)})
            return {
                "title": self.spec["title"],
                "maintainer": self.maintainer,
                "sections": [dict(s, num=self.sec_nums[s["id"]]) for s in self.spec["sections"]],
                "steps": steps,
                "current": self.current_id(),
                "root": self.root,
            }

    # ---- validation
    def validate(self, step, values):
        """Return (clean_public_values, private_values, errors)."""
        ctx = self.context()
        clean, private, errors = {}, {}, {}
        merged = dict(self.answers)
        merged.update({k: v for k, v in values.items() if isinstance(v, (str, list))})
        slug = str(merged.get("owner_name", "")).lower()
        for f in step["fields"]:
            key = f["key"]
            raw = values.get(key, "")
            if f["type"] == "multiselect":
                allowed = {o["value"] for o in f["options"]}
                if not isinstance(raw, list) or any(not isinstance(x, str) or x not in allowed for x in raw):
                    errors[key] = "Choose from the listed options."
                    continue
                clean[key] = raw
                continue
            if not isinstance(raw, str):
                errors[key] = "Not a valid value."
                continue
            val = raw.strip()
            if f.get("private") and val == "":
                already = os.path.isfile(self.secrets_file()) and bool(secrets_get(self.secrets_file(), f["secret_key"]))
                if already:
                    continue          # keep the value already saved
            if val == "" and isinstance(f.get("default"), str) and f["default"] != "":
                val = self.tpl(f["default"].replace("{slug}", slug))
                if re.search(r"\{[a-z_]+\}", val):
                    val = ""          # a default that could not be worked out is not a value
            if val == "":
                if f.get("required"):
                    errors[key] = "This is required." if not f.get("default") else "This could not be filled in automatically. Type it in."
                    continue
                clean_or_private = private if f.get("private") else clean
                clean_or_private[key] = ""
                continue
            if len(val) > 255:
                errors[key] = "Too long."
                continue
            if f["type"] == "select":
                if val not in {o["value"] for o in f["options"]}:
                    errors[key] = "Choose from the listed options."
                    continue
            elif f.get("pattern") and not re.match(f["pattern"], val):
                errors[key] = f.get("patternMessage", "Not a valid value.")
                continue
            if f.get("path"):
                if "\x00" in val or ".." in val.split("/") or not (val.startswith("~") or val.startswith("/")):
                    errors[key] = "Use an absolute path, or one starting with ~."
                    continue
            (private if f.get("private") else clean)[key] = val
        # the secrets folder must sit outside the workspace (Charter 2.15)
        if "base" in clean:
            base = self.expand(clean["base"])
            root = self.root
            if base == root or base.startswith(root + os.sep) or root.startswith(base + os.sep):
                errors["base"] = "This must be a separate folder outside your workspace (%s)." % root
        return clean, private, errors

    # ---- config file (public values only; never a secret or a private address)
    def write_config(self, completed=False):
        ctx = self.context()
        a = self.answers
        cfg = {
            "schemaVersion": 1,
            "githubMode": a.get("github_mode", "agent"),
            "edition": edition_info()["edition"],
            "upstream": UPSTREAM_ORG_URL,
            "repos": self.progress.get("repos", {}),
            "owner": {"type": a.get("owner_type", ""), "name": a.get("owner_name", ""), "slug": ctx["slug"]},
            "agent": {"username": a.get("agent_username", "")},
            "git": {"authorName": a.get("git_name", ""), "authorEmail": a.get("git_email", "")},
            "license": a.get("license", "MIT"),
            "npmScope": ("@" + ctx["slug"]) if ctx["slug"] else "",     # GitHub Packages needs the owner's name
            "domain": a.get("domain", ""),
            "localFeed": a.get("local_feed") or ctx["feed"],
            "paths": {
                "root": ctx["root"], "operator": ctx["operator"], "base": ctx["base"],
                "home": ctx["home"], "secrets": ctx["secrets"],
                "secretsFile": os.path.join(ctx["secrets"], "starlight.secrets.env"),
            },
            "setupCompleted": bool(completed),
        }
        atomic_write(self.config_path, json.dumps(cfg, indent=2) + "\n", 0o644)

    # ---- running things from steps.json only
    def run_named(self, step, which):
        from actions import ACTIONS
        if which == "reminder":
            blocks = [b for b in step.get("blocks", []) if b.get("type") == "reminder"]
            if not blocks:
                return {"ok": False, "message": "Nothing to run for this step.", "details": []}
            fn = ACTIONS["add_calendar_reminder"][0]
            try:
                res = fn(self, blocks[0])
            except Exception as e:
                res = {"ok": False, "message": "That did not work: %s." % type(e).__name__, "details": []}
            res.setdefault("details", []); res.setdefault("data", {}); res.setdefault("links", [])
            self.log("step %s: calendar reminder -> %s" % (self.label(step["id"]), "ok" if res["ok"] else "needs attention"))
            return res
        name = {"action": step.get("action"), "check": step.get("check"), "open": step.get("onOpen"), "after": step.get("afterSave"),
                "prefill": (step.get("prefill") or {}).get("action")}.get(which)
        if not name or name not in ACTIONS:
            return {"ok": False, "message": "Nothing to run for this step.", "details": []}
        fn, _readonly = ACTIONS[name]
        self.log("step %s: running %s" % (self.label(step["id"]), name))
        try:
            res = fn(self)
        except Exception as e:                        # never leak internals or values
            self.log("step %s: %s failed (%s)" % (self.label(step["id"]), name, type(e).__name__))
            res = {"ok": False, "message": "That did not work: %s." % type(e).__name__, "details": []}
        res.setdefault("details", [])
        res.setdefault("data", {})
        self.log("step %s: %s -> %s" % (self.label(step["id"]), name, "ok" if res["ok"] else "needs attention"))
        if res["data"] and which != "prefill":
            self.data[step["id"]] = res["data"]
        res.setdefault("links", [])
        stored = {"ok": res["ok"], "message": res["message"], "details": res["details"], "links": res["links"]}
        if which not in ("open", "after", "prefill"):
            self.progress["results"][step["id"]] = stored
            self.save()
        return res


def run(cmd, timeout=30, env=None, cwd=None):
    """Run a fixed command (a list, never a shell string)."""
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env, cwd=cwd)
