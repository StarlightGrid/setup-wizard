"""The allowlist of actions the wizard may perform.

Every action is a fixed function: it takes the wizard state, runs fixed commands as
argument lists (never a shell string), and returns {ok, message, details, data}. The
page can only name a step; steps.json decides which action runs. No result ever
contains a secret value.
"""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

from core import (TEMPLATE_SECRETS, UPSTREAM_ORG_URL, edition_info, git_out, run, secrets_get, secrets_set)


def _ok(message, details=None, data=None, links=None):
    return {"ok": True, "message": message, "details": details or [], "data": data or {}, "links": links or []}


def _bad(message, details=None, links=None):
    return {"ok": False, "message": message, "details": details or [], "data": {}, "links": links or []}


def _paths(w):
    ctx = w.context()
    secrets = ctx["secrets"]
    agent = os.path.join(secrets, "agent")
    return ctx, secrets, agent


def _inside_git_worktree(path):
    try:
        r = run(["git", "-C", path, "rev-parse", "--is-inside-work-tree"], timeout=10)
        return r.returncode == 0 and r.stdout.strip() == "true"
    except (OSError, subprocess.SubprocessError):
        return False


# --------------------------------------------------------------- tools and owner

# (name, command, needed, link, purpose)
TOOLS = [
    ("git", ["git", "--version"], "now", "https://git-scm.com/download/mac", "version control"),
    ("Python 3", None, "now", "https://www.python.org/downloads/macos/", "runs this wizard"),
    ("ssh and ssh-keygen", ["ssh", "-V"], "now", None, "the agent's keys"),
    ("Claude Code", ["claude", "--version"], "the workshop", "https://docs.claude.com/en/docs/claude-code/overview", "runs the agents"),
    (".NET 10 SDK", ["dotnet", "--version"], "Phase 1", "https://dotnet.microsoft.com/download/dotnet/10.0", "builds the backend"),
    ("Node.js", ["node", "--version"], "Phase 1", "https://nodejs.org/en/download", "builds the Angular frontend"),
    ("npm", ["npm", "--version"], "Phase 1", "https://nodejs.org/en/download", "installs frontend packages (comes with Node.js)"),
]


def check_tools(w):
    import sys
    details, links, blocking = [], [], False
    for name, cmd, needed, link, purpose in TOOLS:
        ver = ""
        if name == "Python 3":
            ver = "%d.%d.%d" % sys.version_info[:3]
        elif cmd and shutil.which(cmd[0]):
            try:
                r = run(cmd, timeout=15)
                text = (r.stdout.strip() or r.stderr.strip()).splitlines()
                ver = text[0] if text else "found"
            except (OSError, subprocess.SubprocessError):
                ver = ""
        wrong = name == ".NET 10 SDK" and ver and not ver.startswith("10.")
        if ver and not wrong:
            details.append("**%s**: found (%s)" % (name, ver[:60]))
            continue
        if wrong:
            details.append("**%s**: found %s, but version 10 is required (needed %s)" % (name, ver[:30], needed))
        else:
            details.append("**%s**: not found (needed %s: %s)" % (name, needed, purpose))
        if link:
            links.append({"label": "Get %s" % name, "url": link})
        if needed == "now":
            blocking = True
    info = edition_info()
    details.append("**Copy**: %s (%s)" % ("the official copy (stock), which receives updates" if info["edition"] == "stock"
                                          else "a fork, which you maintain yourself", info["state"]))
    if blocking:
        return _bad("Something the wizard needs is missing. Install it, then check again.", details, links)
    if links:
        return _ok("You have what the wizard needs. The items below are needed later, so you can carry on.", details, links=links)
    return _ok("Everything is installed.", details)


def read_git_identity(w):
    """Read the operator's own git name and email, only when they ask. Nothing is stored: the page shows it
    and the operator decides whether to save it. This never writes to any git configuration."""
    vals = {}
    for key in ("user.name", "user.email"):
        try:
            r = run(["git", "config", "--global", "--get", key], timeout=10)
            vals[key] = r.stdout.strip() if r.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):
            vals[key] = ""
    if not vals["user.name"] and not vals["user.email"]:
        return _bad("No git identity was found in your git configuration. Type one instead.")
    mode = w.answer_or_default("github_mode")
    warn = []
    email = vals["user.email"]
    if email and "noreply" not in email:
        if mode == "own":
            warn.append("This looks like a real email address. It will appear on every commit your agents make, including in public history if you push. Consider your GitHub no-reply address instead.")
        else:
            warn.append("If you later push these repositories to GitHub, this address will appear in their history.")
    return _ok("Filled in from your git configuration. Check it before saving.", warn,
               {"name": vals["user.name"], "email": vals["user.email"]})


def _ics_escape(t):
    return t.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def ics_text(title, details, due, uid):
    """An all-day calendar event with a reminder at 9am on the day. Fixed text only; nothing secret."""
    d = due.strftime("%Y%m%d")
    end = (due + datetime.timedelta(days=1)).strftime("%Y%m%d")
    stamp = datetime.datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Starlight Grid//Setup wizard//EN", "CALSCALE:GREGORIAN", "BEGIN:VEVENT",
             "UID:" + uid, "DTSTAMP:" + stamp, "DTSTART;VALUE=DATE:" + d, "DTEND;VALUE=DATE:" + end,
             "SUMMARY:" + _ics_escape(title), "DESCRIPTION:" + _ics_escape(details),
             "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:" + _ics_escape(title), "TRIGGER;VALUE=DURATION:PT9H", "END:VALARM",
             "END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(lines) + "\r\n"


def add_calendar_reminder(w, block):
    """Write a small calendar file to a temporary folder and open it in Apple Calendar. The file holds only
    the fixed reminder text from steps.json and a date."""
    import uuid
    from core import reminder_due
    if sys.platform != "darwin":
        return _bad("Opening Apple Calendar only works on a Mac. Use the Google Calendar link instead.")
    due = reminder_due(block.get("daysFromNow", 80))
    folder = tempfile.mkdtemp(prefix="starlight-reminder-")
    path = os.path.join(folder, "Starlight-Grid-reminder.ics")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(ics_text(block.get("title", "Reminder"), block.get("details", ""), due, "%s@starlight-grid-setup" % uuid.uuid4()))
    try:
        r = run(["open", "-a", "Calendar", path], timeout=20)
    except (OSError, subprocess.SubprocessError):
        return _bad("Could not open Apple Calendar. Use the Google Calendar link instead.")
    if r.returncode != 0:
        return _bad("Could not open Apple Calendar. Use the Google Calendar link instead.")
    return _ok("Opened Apple Calendar for %s. Choose which calendar to add it to." % due.isoformat())


def _remember_github_id(w, body):
    """GitHub's numeric id for the account is public. It builds the no-reply commit address."""
    if str(body.get("login", "")).lower() == w.answers.get("agent_username", "").lower() and str(body.get("id", "")).isdigit():
        w.progress["github_id"] = str(body["id"])
        w.save()


def _use_github_casing(w, key, body):
    """GitHub names ignore case, but commits and settings should show the account as GitHub spells it."""
    login = str(body.get("login", ""))
    have = w.answers.get(key, "")
    if login and login != have and login.lower() == have.lower():
        w.answers[key] = login
        w.save()
        if os.path.isfile(w.config_path):
            w.write_config()


def check_agent_username(w):
    """After the agent identity is saved: refresh the denylist, then ask GitHub whether the account exists.
    A public lookup with no sign-in; only the username is sent."""
    import urllib.parse
    update_denylist(w)
    name = w.answers.get("agent_username", "")
    if not name:
        return _bad("Enter the agent account's username first.")
    req = urllib.request.Request("https://api.github.com/users/" + urllib.parse.quote(name, safe=""),
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "starlight-grid-setup-wizard"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return _bad("GitHub has no account named %s. Check the spelling, or create the account first, then save again." % name,
                        links=[{"label": "GitHub: create an account", "url": "https://github.com/signup"}])
        return _bad("GitHub answered with an error (%d), so the account could not be checked. Try again, or continue anyway." % e.code)
    except (urllib.error.URLError, OSError, ValueError):
        return _bad("Could not reach GitHub to check the account. Check your network, or continue anyway.")
    if body.get("type") == "Organization":
        return _bad("%s is an organization, not a user. The agent needs its own user account." % name)
    _use_github_casing(w, "agent_username", body)
    _remember_github_id(w, body)
    return _ok("Found the GitHub account %s." % body.get("login", name))


def check_owner(w):
    import urllib.parse
    name = w.answers.get("owner_name", "")
    kind = w.answers.get("owner_type", "")
    if not name:
        return _bad("Say who owns the repositories first.")
    create = [{"label": "GitHub: create an organization", "url": "https://github.com/account/organizations/new"},
              {"label": "GitHub: create an account", "url": "https://github.com/signup"}]
    req = urllib.request.Request("https://api.github.com/users/" + urllib.parse.quote(name, safe=""),
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "starlight-grid-setup-wizard"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return _bad("GitHub has no account or organization named %s yet. Create it, then check again, or skip this and create it later." % name, links=create)
        return _bad("GitHub answered with an error (%d). Try again in a moment, or skip this check." % e.code)
    except (urllib.error.URLError, OSError, ValueError):
        return _bad("Could not reach GitHub. Check your network, or skip this check.")
    _use_github_casing(w, "owner_name", body)
    _remember_github_id(w, body)           # in own-account mode the owner is the account the agents use
    actual = body.get("type", "")
    want = "Organization" if kind == "organization" else "User"
    if actual != want:
        return _bad("%s exists on GitHub, but it is %s, and you chose %s. Go back and change the owner type, or the name." %
                    (name, "an organization" if actual == "Organization" else "a personal account", "an organization" if want == "Organization" else "a personal account"))
    return _ok("Found %s %s on GitHub." % ("organization" if want == "Organization" else "account", body.get("login", name)))


# ------------------------------------------------------------------ locations

def create_locations(w):
    if w.answer_or_default("github_mode") != "local" and not w.answers.get("owner_name"):
        return _bad("Say who owns the repositories (the GitHub step) before creating folders.")
    ctx, secrets, agent = _paths(w)
    details = []

    def mk(path, mode, label):
        existed = os.path.isdir(path)
        os.makedirs(path, exist_ok=True)
        os.chmod(path, mode)
        details.append("%s %s" % ("kept" if existed else "created", label))

    mk(w.operator, 0o755, "settings folder (operator)")
    mk(ctx["base"], 0o755, "base folder")
    mk(ctx["home"], 0o755, "home folder")
    mk(secrets, 0o700, "secrets folder (private)")
    mk(agent, 0o700, "agent key folder (private)")

    for p in (secrets, ctx["base"]):
        if _inside_git_worktree(p):
            return _bad("%s is inside a git repository. Choose a base folder outside every repository." % p, details)

    sf = w.secrets_file()
    if os.path.isfile(sf):
        os.chmod(sf, 0o600)
        details.append("kept secrets file (not overwritten)")
    else:
        shutil.copyfile(TEMPLATE_SECRETS, sf)
        os.chmod(sf, 0o600)
        details.append("created secrets file from the template (private)")

    w.write_config()
    details.append("wrote settings file (no secrets in it)")
    return _ok("Your folders, settings file, and secrets file are ready.", details)


# ----------------------------------------------------------------------- keys

def _key_paths(w):
    _, _, agent = _paths(w)
    return os.path.join(agent, "id_auth"), os.path.join(agent, "id_signing")


def generate_ssh_keys(w):
    user = w.answers.get("agent_username", "")
    if not user:
        return _bad("Give the GitHub username the agents will use (section 4) before generating keys.")
    ctx, secrets, agent = _paths(w)
    if not os.path.isdir(agent):
        return _bad("Create the folders first.")
    auth, signing = _key_paths(w)
    details = []
    for path, label in ((auth, "auth"), (signing, "signing")):
        if os.path.exists(path):
            details.append("kept existing %s key (never overwritten)" % label)
            continue
        r = run(["ssh-keygen", "-q", "-t", "ed25519", "-C", "%s %s" % (user, label), "-f", path, "-N", ""], timeout=30)
        if r.returncode != 0:
            return _bad("ssh-keygen failed for the %s key." % label, details)
        os.chmod(path, 0o600)
        os.chmod(path + ".pub", 0o644)
        details.append("generated %s key" % label)
    sf = w.secrets_file()
    if os.path.isfile(sf):
        secrets_set(sf, "GH_AGENT_SSH_AUTH_KEY", auth)
        secrets_set(sf, "GH_AGENT_SSH_SIGNING_KEY", signing)
        details.append("recorded the key paths (not the keys) in the secrets file")
    res = read_public_keys(w)
    res["details"] = details + res["details"]
    res["message"] = "Both keys are ready."
    return res


def read_public_keys(w):
    auth, signing = _key_paths(w)
    keys = {}
    for k, p in (("auth", auth), ("signing", signing)):
        try:
            with open(p + ".pub", encoding="utf-8") as f:
                keys[k] = f.read().strip()
        except OSError:
            keys[k] = ""
    if not keys["auth"] or not keys["signing"]:
        return _bad("The public keys were not found. Go back and generate the keys.")
    return _ok("Public keys loaded.", [], {"public_keys": keys})


def ssh_test(w):
    user = w.answers.get("agent_username", "")
    ctx, secrets, agent = _paths(w)
    auth, _ = _key_paths(w)
    if not os.path.isfile(auth):
        return _bad("The agent's key was not found. Generate the keys first.")
    cmd = ["ssh", "-F", "/dev/null", "-i", auth, "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
           "-o", "StrictHostKeyChecking=accept-new", "-o", "UserKnownHostsFile=" + os.path.join(agent, "known_hosts"),
           "-o", "ConnectTimeout=15", "-T", "git@github.com"]
    try:
        r = run(cmd, timeout=40)
    except subprocess.TimeoutExpired:
        return _bad("The connection to GitHub timed out. Check your network and try again.")
    out = (r.stdout + "\n" + r.stderr).strip()
    m = re.search(r"Hi ([A-Za-z0-9-]+)!", out)
    if not m:
        lines = [l for l in out.splitlines() if l.strip()][-3:]
        return _bad("GitHub did not accept the key. Check that you added the public key to the agent account as an Authentication key.", lines)
    if m.group(1).lower() != user.lower():
        return _bad("The key belongs to %s, but you said the account is %s. Add the key to the right account." % (m.group(1), user))
    return _ok("GitHub accepted the key as %s." % m.group(1))


REQUIRED_SCOPES = ["repo", "workflow", "read:org", "write:packages"]
SCOPE_COVERED_BY = {"read:org": {"write:org", "admin:org"}}


def verify_token(w):
    sf = w.secrets_file()
    token = secrets_get(sf, "GH_AGENT_TOKEN")
    if not token:
        return _bad("No token is saved yet.")
    req = urllib.request.Request("https://api.github.com/user", headers={
        "Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
        "User-Agent": "starlight-grid-setup-wizard"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            scopes = {s.strip() for s in resp.headers.get("X-OAuth-Scopes", "").split(",") if s.strip()}
            expires = resp.headers.get("github-authentication-token-expiration", "")
    except urllib.error.HTTPError as e:
        if e.code == 401:
            return _bad("GitHub rejected the token. Check that you copied all of it, then paste it again.")
        return _bad("GitHub answered with an error (%d). Try again in a moment." % e.code)
    except (urllib.error.URLError, OSError, ValueError):
        return _bad("Could not reach GitHub to check the token. Check your network and try again.")
    login = str(body.get("login", ""))
    user = w.answers.get("agent_username", "")
    _remember_github_id(w, body)
    if login.lower() != user.lower():
        return _bad("The token belongs to %s, but you said the account is %s. Create the token while signed in to that account." % (login, user))
    missing = [s for s in REQUIRED_SCOPES if s not in scopes and not (SCOPE_COVERED_BY.get(s, set()) & scopes)]
    details = ["token belongs to %s" % login, "scopes: %s" % (", ".join(sorted(scopes)) or "none")]
    if expires:
        details.append("expires: %s" % expires)
    if missing:
        return _bad("The token is missing scopes: %s. Create a new token with all four scopes and paste it again." % ", ".join(missing), details)
    return _ok("GitHub accepted the token for %s." % login, details)


def update_denylist(w):
    sf = w.secrets_file()
    existing = [x for x in secrets_get(sf, "SCAN_DENYLIST").split(",") if x]
    for k in ("AGENT_EMAIL", "NPM_EMAIL", "HOSTING_EMAIL"):
        v = secrets_get(sf, k)
        if v and v not in existing:
            existing.append(v)
    secrets_set(sf, "SCAN_DENYLIST", ",".join(existing))
    return _ok("Added your private addresses to the scan denylist.")


# ----------------------------------------------------------------- checks (read only)

def check_machine(w):
    details, good = [], True
    try:
        r = run(["fdesetup", "status"], timeout=10)
        text = r.stdout.strip() or r.stderr.strip()
        on = "On" in text
        details.append("FileVault: %s" % ("on" if on else "not on (%s)" % text[:60]))
        good = good and on
    except (OSError, subprocess.SubprocessError):
        details.append("FileVault: could not be checked")
        good = False
    try:
        r = run(["pmset", "-g"], timeout=10)
        m = re.search(r"^\s*sleep\s+(\d+)", r.stdout, re.M)
        if m:
            n = int(m.group(1))
            details.append("system sleep: %s" % ("never" if n == 0 else "after %d minutes" % n))
            good = good and n == 0
        m = re.search(r"^\s*autorestart\s+(\d+)", r.stdout, re.M)
        if m:
            n = int(m.group(1))
            details.append("automatic restart after power loss: %s" % ("off" if n == 0 else "on"))
        else:
            details.append("automatic restart: not reported by this Mac (check System Settings)")
    except (OSError, subprocess.SubprocessError):
        details.append("power settings: could not be checked")
        good = False
    return {"ok": good, "message": "Everything checked looks right." if good else "Some settings need attention. Fix them, or confirm below if you accept them.",
            "details": details, "data": {}}


def check_claude(w):
    path = shutil.which("claude")
    if not path:
        return _bad("The `claude` command was not found. Install Claude Code using the official instructions, then check again.")
    try:
        r = run([path, "--version"], timeout=20)
    except (OSError, subprocess.SubprocessError):
        return _bad("`claude --version` did not run.")
    if r.returncode != 0:
        return _bad("`claude --version` failed.")
    return _ok("Claude Code is installed: %s" % (r.stdout.strip().splitlines() or ["version unknown"])[0], ["This was a local check. No API call was made."])


# --------------------------------------------------------------------- finish

def _record_baseline(w, repo, dest):
    """Remember each repository's starting commit, so update tooling can tell clean from modified (roadmap 3.51)."""
    code, head = git_out(dest, "rev-parse", "HEAD")
    if code == 0 and head:
        w.progress.setdefault("repos", {})[repo] = {"baseline": head}
        w.save()


def finish(w):
    details = []
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    for repo in ("governance", "claude-library", "nexus"):
        dest = os.path.join(w.root, repo)
        if os.path.isdir(os.path.join(dest, ".git")):
            details.append("%s: already in your workspace" % repo)
            _record_baseline(w, repo, dest)
            continue
        if os.path.exists(dest):
            details.append("%s: a folder is already there, left alone" % repo)
            continue
        try:
            r = run(["git", "clone", "--quiet", "%s/%s.git" % (UPSTREAM_ORG_URL, repo), dest], timeout=180, env=env)
            if r.returncode == 0:
                details.append("%s: fetched" % repo)
                _record_baseline(w, repo, dest)
            else:
                details.append("%s: not available yet (it has not been published)" % repo)
        except (OSError, subprocess.SubprocessError):
            details.append("%s: could not be fetched" % repo)
    w.write_config(completed=True)
    details.append("wrote the final settings file (edition: %s)" % edition_info()["edition"])
    nexus = os.path.join(w.root, "nexus", "Initialize.command")
    started = False
    if os.path.isfile(nexus) and os.access(nexus, os.X_OK):
        try:
            subprocess.Popen(["open", nexus], start_new_session=True)
            started = True
            details.append("nexus: started")
        except OSError:
            details.append("nexus: could not be started")
    else:
        details.append("nexus: not started (it is not in your workspace yet)")
    w.should_exit = True
    msg = "Setup is complete. Nexus is starting." if started else "Setup is complete. Nexus is not available yet, so setup ends here."
    return _ok(msg, details)


# name -> (function, read_only)
ACTIONS = {
    "check_tools": (check_tools, True),
    "check_owner": (check_owner, True),
    "check_agent_username": (check_agent_username, True),
    "add_calendar_reminder": (add_calendar_reminder, False),
    "read_git_identity": (read_git_identity, True),
    "create_locations": (create_locations, False),
    "generate_ssh_keys": (generate_ssh_keys, False),
    "read_public_keys": (read_public_keys, True),
    "ssh_test": (ssh_test, False),
    "verify_token": (verify_token, False),
    "update_denylist": (update_denylist, False),
    "check_machine": (check_machine, True),
    "check_claude": (check_claude, True),
    "finish": (finish, False),
}
