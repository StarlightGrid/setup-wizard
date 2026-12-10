"""Wizard tests. They run the real server against a temporary workspace and a temporary HOME,
so nothing outside the temp folder is touched. Run: python3 -m unittest discover -s tests -v
(no network: the GitHub checks are not exercised)."""
import http.client
import json
import os
import shutil
import stat
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "wizard"))

import core  # noqa: E402
import actions  # noqa: E402
import server  # noqa: E402


def rd(path):
    with open(path) as f:
        return f.read()


def wr(path, text):
    with open(path, "w") as f:
        f.write(text)


class WizardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="wizard-test-"))
        self.old_home = os.environ.get("HOME")
        os.environ["HOME"] = self.tmp
        self.root = os.path.join(self.tmp, "Development", "StarlightGrid")
        os.makedirs(self.root)
        self.messages = []
        # saving the owner looks it up on GitHub; tests never touch the network
        self.owner_lookup = {"ok": True, "message": "Found.", "details": [], "data": {}, "links": []}
        self.lookups = []
        self._real_check = actions.ACTIONS["check_owner"]
        def fake_check(w):
            self.lookups.append((w.answers.get("owner_type"), w.answers.get("owner_name")))
            return dict(self.owner_lookup)
        actions.ACTIONS["check_owner"] = (fake_check, True)
        self.name_lookup = {"ok": True, "message": "Free.", "details": [], "data": {}, "links": []}
        self.name_lookups = []
        self._real_name_check = actions.ACTIONS["check_agent_username"]
        def fake_name(w):
            actions.update_denylist(w)          # the real action does this first, then the lookup
            self.name_lookups.append(w.answers.get("agent_username"))
            return dict(self.name_lookup)
        actions.ACTIONS["check_agent_username"] = (fake_name, True)
        self.w = core.Wizard(root=self.root, log=self.messages.append)
        self.token = "test-token-123"
        self.quit = threading.Event()
        from http.server import ThreadingHTTPServer
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), None)
        self.port = self.httpd.server_address[1]
        self.httpd.RequestHandlerClass = server.make_handler(self.w, self.token, self.port, self.quit)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        actions.ACTIONS["check_owner"] = self._real_check
        actions.ACTIONS["check_agent_username"] = self._real_name_check
        self.httpd.shutdown()
        self.httpd.server_close()
        if self.old_home is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = self.old_home
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---- helpers
    def call(self, method, path, body=None, token=True, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        h = {"Host": "127.0.0.1:%d" % self.port}
        if token:
            h["X-Wizard-Token"] = self.token
        if method == "POST":
            h["Origin"] = "http://127.0.0.1:%d" % self.port
            h["Content-Type"] = "application/json"
        h.update(headers or {})
        c.request(method, path, json.dumps(body) if body is not None else None, h)
        r = c.getresponse()
        raw = r.read()
        try:
            data = json.loads(raw)
        except ValueError:
            data = raw
        return r.status, data, r

    def step(self, sid, verb, body):
        return self.call("POST", "/api/step/%s/%s" % (sid, verb), body)

    def start(self, mode="agent"):
        """Welcome, the tools check, and the GitHub-mode question, which every later step waits for."""
        self.assertEqual(self.step("welcome", "confirm", {})[0], 200)
        s, d, _ = self.step("tools", "run", {"which": "action"})
        self.assertEqual(s, 200)
        self.assertTrue(d["ok"], d)
        s, d, _ = self.step("github-mode", "submit", {"values": {"github_mode": mode}})
        self.assertTrue(d["ok"], d)

    def owner(self, **over):
        v = {"owner_type": "organization", "owner_name": "Acme"}
        v.update(over)
        return self.step("github-owner", "submit", {"values": v})

    def where(self, base="~/Development/StarlightGridSupport"):
        return self.step("where", "submit", {"values": {"base": base}})

    def through_locations(self, **owner_over):
        self.start()
        s, d, _ = self.owner(**owner_over)
        self.assertTrue(d["ok"], d)
        s, d, _ = self.where()
        self.assertTrue(d["ok"], d)
        s, d, _ = self.step("locations", "run", {"which": "action"})
        self.assertTrue(d["ok"], d)

    def identity(self, username="acme-agent", email="agent-secret@private.example"):
        if self.w.status("a-signup") != "done":
            self.step("a-signup", "confirm", {"confirmed": True})        # the account is created first
        return self.step("agent-identity", "submit", {"values": {"agent_username": username, "agent_email": email}})

    # ---- security
    def test_api_requires_token(self):
        self.assertEqual(self.call("GET", "/api/state", token=False)[0], 401)
        s, _, _ = self.call("GET", "/api/state", headers={"X-Wizard-Token": "wrong"})
        self.assertEqual(s, 401)
        self.assertEqual(self.call("GET", "/api/state")[0], 200)

    def test_host_and_origin_checks(self):
        self.assertEqual(self.call("GET", "/", headers={"Host": "evil.example"})[0], 403)
        s, _, _ = self.call("POST", "/api/reset", {}, headers={"Origin": "http://evil.example"})
        self.assertEqual(s, 403)
        s, _, _ = self.call("POST", "/api/reset", {}, headers={"Content-Type": "text/plain"})
        self.assertEqual(s, 415)

    def test_static_files_have_security_headers_and_only_the_allowlist(self):
        s, _, r = self.call("GET", "/", token=False)
        self.assertEqual(s, 200)
        self.assertIn("default-src 'none'", r.getheader("Content-Security-Policy"))
        self.assertEqual(r.getheader("Cache-Control"), "no-store")
        self.assertEqual(self.call("GET", "/steps.json", token=False)[0], 404)
        self.assertEqual(self.call("GET", "/../core.py", token=False)[0], 404)

    def test_page_cannot_name_an_arbitrary_action(self):
        self.start()
        s, d, _ = self.step("tools", "run", {"which": "rm -rf /"})
        self.assertEqual(s, 400)
        s, d, _ = self.call("POST", "/api/step/not-a-step/run", {"which": "action"})
        self.assertEqual(s, 404)

    def test_every_step_action_is_on_the_allowlist(self):
        import actions
        for s in self.w.steps:
            for k in ("action", "check", "onOpen", "afterSave"):
                if s.get(k):
                    self.assertIn(s[k], actions.ACTIONS, s["id"])

    # ---- flow
    def test_steps_are_in_a_sensible_order(self):
        ids = [x["id"] for x in self.w.steps]
        # tools come before any account question, and each question sits in its own section
        self.assertLess(ids.index("tools"), ids.index("github-owner"))
        self.assertLess(ids.index("github-owner"), ids.index("agent-identity"))
        self.assertLess(ids.index("agent-identity"), ids.index("commit-identity-agent"))
        first = self.w.steps[0]
        self.assertEqual(first["type"], "info")
        self.assertNotIn("owner_name", {f["key"] for f in self.w.by_id["agent-identity"]["fields"]})
        self.assertNotIn("npm_scope", {f["key"] for f in self.w.by_id["github-owner"]["fields"]})
        self.assertNotIn("agent_username", {f["key"] for f in self.w.by_id["github-owner"]["fields"]})

    def test_every_link_is_https_and_the_tools_check_reports_links_for_missing_tools(self):
        for st in self.w.steps:
            for b in st.get("blocks", []):
                for l in b.get("items", []) if b["type"] == "links" else []:
                    self.assertTrue(l["url"].startswith("https://"), l)
        import actions
        res = actions.check_tools(self.w)
        self.assertIn("details", res)
        self.assertIsInstance(res["links"], list)

    def test_the_checklist_is_generated_from_steps_json_and_up_to_date(self):
        import subprocess
        gen = os.path.join(os.path.dirname(HERE), "tools", "generate_checklist.py")
        r = subprocess.run([sys.executable, gen, "--check"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        text = rd(os.path.join(os.path.dirname(HERE), "docs", "PHASE0_CEO_CHECKLIST.md"))
        self.assertNotIn("[x]", text)
        self.assertNotIn("[ ]", text)

    def test_nothing_can_be_answered_before_the_welcome_and_tools_steps(self):
        self.assertEqual(self.owner()[0], 409)
        self.step("welcome", "confirm", {})
        self.assertEqual(self.owner()[0], 409)       # the tools check is still pending
        self.step("tools", "run", {"which": "action"})
        self.assertEqual(self.owner()[0], 409)       # the GitHub-mode question is still pending
        self.step("github-mode", "submit", {"values": {"github_mode": "agent"}})
        self.assertEqual(self.owner()[0], 200)

    def test_local_only_mode_skips_github_agent_and_npm(self):
        self.start(mode="local")
        ids = [s["id"] for s in self.call("GET", "/api/state")[1]["steps"] if s["active"]]
        for gone in ("github-owner", "github-owner-own", "agent-identity", "a-signup", "a-keys", "a-token", "a-test"):
            self.assertNotIn(gone, ids)
        for kept in ("where", "locations", "finish"):
            self.assertIn(kept, ids)
        # folders can be created with no owner at all
        self.assertTrue(self.where()[1]["ok"])
        s, d, _ = self.step("locations", "run", {"which": "action"})
        self.assertTrue(d["ok"], d)
        cfg = json.loads(rd(os.path.join(self.root, "operator", "starlight.config.json")))
        self.assertEqual(cfg["githubMode"], "local")
        self.assertEqual(cfg["owner"]["name"], "")

    def test_tools_check_reports_the_copy_and_the_feed_defaults_to_a_visible_sibling(self):
        res = actions.check_tools(self.w)
        self.assertTrue(any(x.startswith("**Copy**") for x in res["details"]), res)
        self.assertNotIn("edition", self.w.by_id)
        feed = self.w.context()["feed"]
        self.assertEqual(os.path.basename(feed), "StarlightGridFeed")
        self.assertEqual(os.path.dirname(feed), os.path.dirname(self.root))
        self.w.write_config()                                  # no settings step: the defaults are written
        cfg = json.load(open(self.w.config_path))
        self.assertEqual((cfg["license"], cfg["localFeed"]), ("MIT", feed))

    def test_own_account_mode_uses_your_login_and_skips_the_agent_account_steps(self):
        self.start(mode="own")
        ids = [s["id"] for s in self.call("GET", "/api/state")[1]["steps"] if s["active"]]
        for gone in ("agent-identity", "a-signup", "a-2fa", "a-profile", "a-access-org", "a-access-personal", "a-org-settings"):
            self.assertNotIn(gone, ids, gone)
        for kept in ("github-owner-own", "a-keys", "a-add-keys", "a-token", "a-test"):
            self.assertIn(kept, ids, kept)
        # 1.4 already says this is a personal account that commits as you, so section 2 asks for one thing
        self.assertNotIn("github-owner", ids)
        self.assertIn("github-owner-own", ids)
        own_fields = [f["key"] for f in self.w.by_id["github-owner-own"]["fields"]]
        self.assertEqual(own_fields, ["owner_name"])
        s, d, _ = self.step("github-owner-own", "submit", {"values": {"owner_name": ""}})
        self.assertIn("owner_name", d["errors"])
        s, d, _ = self.step("github-owner-own", "submit", {"values": {"owner_name": "Pat-Real"}})
        self.assertTrue(d["ok"], d)
        self.assertEqual(self.w.answers["owner_type"], "personal")           # inferred from 1.4
        self.assertEqual(self.w.answers["owner_name"], "Pat-Real")
        self.assertEqual(self.w.answers["agent_username"], "Pat-Real")       # the agents commit as you
        self.assertTrue(self.where()[1]["ok"])
        self.step("locations", "run", {"which": "action"})
        # one commit identity step covers the email: nothing else asks for it, and no real email is stored
        self.assertNotIn("own-identity", self.w.by_id)
        cfg = json.loads(rd(os.path.join(self.root, "operator", "starlight.config.json")))
        self.assertEqual(cfg["githubMode"], "own")
        # the shared steps speak of the right account and carry the warning only in this mode
        steps = {s["id"]: s for s in self.call("GET", "/api/state")[1]["steps"] if s["active"]}
        self.assertIn("your own GitHub account", steps["a-add-keys"]["summary"])
        warn = [b for b in steps["a-token"]["blocks"] if b["type"] == "note" and "act as **you**" in b["text"]]
        self.assertEqual(len(warn), 1)

    def test_inactive_steps_stay_listed_struck_out_and_never_current(self):
        self.start(mode="local")
        st = self.call("GET", "/api/state")[1]
        byid = {s["id"]: s for s in st["steps"]}
        self.assertEqual(len(st["steps"]), len(self.w.steps))           # nothing is dropped
        for sid in ("github-owner", "a-signup", "agent-identity", "commit-identity-agent"):
            self.assertFalse(byid[sid]["active"], sid)
            self.assertTrue(byid[sid]["reason"].startswith("Only for:"), sid)
            self.assertNotIn("blocks", byid[sid])                       # no content to act on
        self.assertTrue(byid["commit-identity-local"]["active"])
        self.assertIn("separate agent account", byid["a-signup"]["reason"])
        s, d, _ = self.step("a-signup", "confirm", {"confirmed": True})
        self.assertFalse(d["ok"])                                       # unclickable on the server too
        self.assertNotIn(self.w.current_id(), [x for x, v in byid.items() if not v["active"]])

    def test_saving_the_owner_checks_it_and_a_failed_check_can_be_continued_past(self):
        self.start(mode="agent")
        self.assertNotIn("github-owner-check", self.w.by_id)             # no separate check step any more
        self.assertTrue(self.owner()[1]["ok"])
        self.assertEqual(self.lookups[-1], ("organization", "Acme"))
        self.assertEqual(self.w.status("github-owner"), "done")
        self.owner_lookup = {"ok": False, "message": "GitHub has no account named Nope.", "details": [], "data": {}, "links": []}
        self.w.set_status("github-owner", "pending")
        s, d, _ = self.owner(owner_name="Nope")
        self.assertFalse(d["ok"])
        self.assertTrue(d["canContinue"])
        self.assertNotEqual(self.w.status("github-owner"), "done")
        self.assertEqual(self.w.answers["owner_name"], "Nope")          # the answer itself is kept
        s, d, _ = self.step("github-owner", "submit", {"values": {"owner_type": "organization", "owner_name": "Nope"}, "ignoreCheck": True})
        self.assertTrue(d["ok"], d)
        self.assertEqual(self.w.status("github-owner"), "done")

    def test_the_account_is_created_first_and_the_wizard_then_confirms_it_exists(self):
        ids = [x["id"] for x in self.w.steps]
        self.assertLess(ids.index("a-signup"), ids.index("agent-identity"))
        self.assertEqual(self.w.by_id["agent-identity"]["fields"][0].get("default", ""), "")   # no invented name
        self.through_locations()
        self.step("a-signup", "confirm", {"confirmed": True})
        self.name_lookup = {"ok": False, "message": "GitHub has no account named Nope-Bot.", "details": [], "data": {}, "links": []}
        s, d, _ = self.identity(username="Nope-Bot")
        self.assertFalse(d["ok"])
        self.assertTrue(d["canContinue"])
        self.assertEqual(self.name_lookups[-1], "Nope-Bot")
        self.assertNotEqual(self.w.status("agent-identity"), "done")
        self.name_lookup = {"ok": True, "message": "Found.", "details": [], "data": {}, "links": []}
        s, d, _ = self.identity(username="Real-Bot")
        self.assertTrue(d["ok"], d)
        self.assertEqual(self.w.status("agent-identity"), "done")

    def test_the_github_id_for_the_noreply_address_comes_from_the_public_lookup(self):
        import io
        class Resp:
            def __init__(self, b): self.b = b; self.headers = {}
            def read(self): return json.dumps(self.b).encode()
            def __enter__(self): return self
            def __exit__(self, *a): return False
        self.through_locations()
        self.w.answers["agent_username"] = "real-bot"                 # typed in lowercase
        old = actions.urllib.request.urlopen
        try:
            actions.urllib.request.urlopen = lambda req, timeout=0: Resp({"login": "Real-Bot", "id": 987654, "type": "User"})
            res = self._real_name_check[0](self.w)
            self.assertTrue(res["ok"], res)
            self.assertEqual(self.w.progress["github_id"], "987654")
            self.assertEqual(self.w.context()["noreply_email"], "987654+Real-Bot@users.noreply.github.com")   # GitHub's casing
            # an id for a different account is never taken
            self.w.progress["github_id"] = ""
            actions.urllib.request.urlopen = lambda req, timeout=0: Resp({"login": "someone-else", "id": 1, "type": "User"})
            self._real_name_check[0](self.w)
            self.assertEqual(self.w.progress["github_id"], "")
        finally:
            actions.urllib.request.urlopen = old

    def test_own_account_save_checks_the_inferred_personal_owner(self):
        self.start(mode="own")
        s, d, _ = self.step("github-owner-own", "submit", {"values": {"owner_name": "Pat-Real"}})
        self.assertTrue(d["ok"], d)
        self.assertEqual(self.lookups[-1], ("personal", "Pat-Real"))

    def test_data_folder_defaults_to_a_sibling_of_the_workspace(self):
        self.start()
        ctx = self.w.context()
        self.assertEqual(ctx["base"], os.path.join(self.tmp, "Development", "StarlightGridSupport"))
        st = self.w.render_step(self.w.by_id["where"], ctx)
        self.assertEqual(st["fields"][0]["default"], ctx["base"])
        for sid in self.w.steps[:[x["id"] for x in self.w.steps].index("where")]:
            if self.w.visible(sid): self.w.set_status(sid["id"], "done")
        s, d, _ = self.step("where", "submit", {"values": {"base": ""}})     # leaving it empty takes the default
        self.assertTrue(d["ok"], d)
        self.assertEqual(self.w.answers["base"], ctx["base"])
        self.assertFalse(ctx["base"].startswith(self.root + os.sep))          # still outside the workspace

    def test_token_step_offers_calendar_reminders_from_fixed_text(self):
        import datetime, urllib.parse
        self.start(mode="agent")
        step = self.w.by_id["a-token"]
        view = [b for b in self.w.render_step(step, self.w.context())["blocks"] if b["type"] == "reminder"]
        self.assertEqual(len(view), 1)
        due = datetime.date.today() + datetime.timedelta(days=80)
        self.assertEqual(view[0]["date"], due.isoformat())
        u = urllib.parse.urlparse(view[0]["googleUrl"])
        self.assertEqual((u.scheme, u.netloc, u.path), ("https", "calendar.google.com", "/calendar/render"))
        q = urllib.parse.parse_qs(u.query)
        self.assertEqual(q["dates"][0], "%s/%s" % (due.strftime("%Y%m%d"), (due + datetime.timedelta(days=1)).strftime("%Y%m%d")))
        self.assertIn("Renew", q["text"][0])

    def test_apple_calendar_reminder_writes_an_ics_and_opens_calendar(self):
        import datetime
        self.start(mode="agent")
        calls = []
        real_run = actions.run
        class R: returncode = 0
        actions.run = lambda cmd, **kw: (calls.append(cmd), R())[1]
        old = actions.sys.platform
        actions.sys.platform = "darwin"
        try:
            self.w.set_status("a-keys", "done")
            for sid in [x["id"] for x in self.w.steps[:[y["id"] for y in self.w.steps].index("a-token")]]:
                self.w.set_status(sid, "done")
            s, d, _ = self.step("a-token", "run", {"which": "reminder", "title": "ignored", "path": "/etc/passwd"})
        finally:
            actions.run = real_run
            actions.sys.platform = old
        self.assertEqual(s, 200)
        self.assertTrue(d["ok"], d)
        self.assertEqual(calls[0][:3], ["open", "-a", "Calendar"])
        with open(calls[0][3], "rb") as fh:
            text = fh.read().decode("utf-8")
        self.assertTrue(calls[0][3].endswith(".ics"))
        due = datetime.date.today() + datetime.timedelta(days=80)
        self.assertIn("DTSTART;VALUE=DATE:" + due.strftime("%Y%m%d"), text)
        self.assertIn("SUMMARY:Renew the Starlight Grid agent's GitHub token", text)
        self.assertIn("\r\n", text)
        self.assertNotIn("ignored", text)                 # the page cannot choose the content
        self.assertNotIn("passwd", text)
        # other steps have no reminder to run
        s, d, _ = self.step("a-keys", "run", {"which": "reminder"})
        self.assertFalse(d["ok"])

    def test_ics_escapes_special_characters(self):
        import datetime
        t = actions.ics_text("A, B; C", "line1\nline2", datetime.date(2027, 3, 1), "x@y")
        self.assertIn("SUMMARY:A\\, B\\; C", t)
        self.assertIn("DESCRIPTION:line1\\nline2", t)
        self.assertIn("DTEND;VALUE=DATE:20270302", t)

    def test_every_step_has_its_own_title(self):
        titles = [s["title"] for s in self.w.steps]
        self.assertEqual(len(titles), len(set(titles)), [t for t in titles if titles.count(t) > 1])

    def test_every_step_explains_why_it_is_needed(self):
        missing = [s["id"] for s in self.w.steps if not s.get("why")]
        self.assertEqual(missing, [])

    def test_commit_identity_per_mode(self):
        d = {}
        for mode, sid in (("agent", "commit-identity-agent"), ("own", "commit-identity-own"), ("local", "commit-identity-local")):
            self.start(mode=mode)
            ids = [s["id"] for s in self.call("GET", "/api/state")[1]["steps"] if s["active"]]
            others = [i for i in ("commit-identity-agent", "commit-identity-own", "commit-identity-local") if i != sid]
            self.assertIn(sid, ids)
            for o in others: self.assertNotIn(o, ids)
        # prefill exists only where the operator's own identity is a sensible source
        self.assertIsNone(self.w.render_step(self.w.by_id["commit-identity-agent"], self.w.context())["prefill"])
        self.assertIsNotNone(self.w.render_step(self.w.by_id["commit-identity-own"], self.w.context())["prefill"])
        self.assertIsNotNone(self.w.render_step(self.w.by_id["commit-identity-local"], self.w.context())["prefill"])
        # local defaults are safe and contain nothing personal
        f = {x["key"]: x for x in self.w.by_id["commit-identity-local"]["fields"]}
        self.assertEqual(f["git_name"]["default"], "Starlight Agent")
        self.assertTrue(f["git_email"]["default"].endswith(".invalid"))

    def test_commit_identity_fills_from_the_agent_and_the_noreply_address(self):
        self.start(mode="agent")
        self.w.answers["agent_username"] = "Bot-One"
        step = self.w.by_id["commit-identity-agent"]
        for sid in [x["id"] for x in self.w.steps if x["id"] != "commit-identity-agent"]:
            self.w.set_status(sid, "done")
        # before GitHub has been asked, the address cannot be worked out, so the operator must type it
        s, d, _ = self.step("commit-identity-agent", "submit", {"values": {"git_name": "", "git_email": ""}})
        self.assertIn("git_email", d["errors"])
        self.w.progress["github_id"] = "4242"
        self.w.save()
        s, d, _ = self.step("commit-identity-agent", "submit", {"values": {"git_name": "", "git_email": ""}})
        self.assertTrue(d["ok"], d)
        self.assertEqual(self.w.answers["git_name"], "Bot-One")
        self.assertEqual(self.w.answers["git_email"], "4242+Bot-One@users.noreply.github.com")
        os.makedirs(os.path.dirname(self.w.config_path), exist_ok=True)
        self.w.write_config()
        cfg = json.loads(rd(self.w.config_path))
        self.assertEqual(cfg["git"]["authorEmail"], "4242+Bot-One@users.noreply.github.com")

    def test_reading_the_git_identity_never_writes_and_is_not_stored(self):
        self.start(mode="local")
        home = self.tmp
        with open(os.path.join(home, ".gitconfig"), "w") as fh:
            fh.write("[user]\n\tname = Pat Real\n\temail = pat@real.example\n")
        before = rd(os.path.join(home, ".gitconfig"))
        res = actions.read_git_identity(self.w)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["data"], {"name": "Pat Real", "email": "pat@real.example"})
        self.assertTrue(any("history" in x for x in res["details"]))     # push warning in local mode
        self.assertEqual(rd(os.path.join(home, ".gitconfig")), before)   # read only
        self.assertNotIn("pat@real.example", json.dumps(self.w.progress) + json.dumps(self.w.answers))

    def test_agent_mode_hides_the_own_account_step_and_the_warnings(self):
        self.start(mode="agent")
        steps = {s["id"]: s for s in self.call("GET", "/api/state")[1]["steps"] if s["active"]}
        self.assertNotIn("own-identity", steps)
        self.assertNotIn("github-owner-own", steps)
        self.assertIn("github-owner", steps)
        self.assertIn("the agent account", steps["a-add-keys"]["summary"])
        self.assertFalse([b for b in steps["a-token"]["blocks"] if b["type"] == "note" and "act as **you**" in b["text"]])

    def test_the_mode_question_offers_all_three_and_is_honest_about_the_trade_off(self):
        f = self.w.by_id["github-mode"]["fields"][0]
        self.assertEqual([o["value"] for o in f["options"]], ["agent", "own", "local"])
        text = json.dumps(self.w.by_id["github-mode"]).lower()
        self.assertIn("less separation", text)
        self.assertNotIn("not supported", text)

    def test_agent_mode_is_the_default_before_the_question_is_answered(self):
        ids = [s["id"] for s in self.call("GET", "/api/state")[1]["steps"] if s["active"]]
        for kept in ("github-owner", "agent-identity", "a-keys"):
            self.assertIn(kept, ids)

    def _git_repo(self, name, origin=None, dirty=False):
        import subprocess
        d = os.path.join(self.tmp, name)
        os.makedirs(d)
        run = lambda *a: subprocess.run(["git", "-C", d] + list(a), capture_output=True, text=True, check=True)
        run("init", "-q")
        run("-c", "user.name=t", "-c", "user.email=t@t.example", "commit", "-q", "--allow-empty", "-m", "x")
        if origin:
            run("remote", "add", "origin", origin)
        if dirty:
            wr(os.path.join(d, "changed.txt"), "local edit")
        return d

    def test_edition_detection_stock_fork_and_modified(self):
        official = "https://github.com/StarlightGrid"
        stock = self._git_repo("stock", origin=official + "/setup-wizard.git")
        info = core.edition_info(stock, upstream=official)
        self.assertEqual((info["edition"], info["state"]), ("stock", "clean"))
        for url in ("git@github.com:StarlightGrid/setup-wizard.git", "ssh://git@github.com/starlightgrid/setup-wizard"):
            ssh = self._git_repo("ssh-" + str(len(url)), origin=url)                 # an SSH clone is still official
            self.assertEqual(core.edition_info(ssh, upstream=official)["edition"], "stock", url)
        lookalike = self._git_repo("lookalike", origin="https://github.com/StarlightGridX/setup-wizard.git")
        self.assertEqual(core.edition_info(lookalike, upstream=official)["edition"], "fork")
        fork = self._git_repo("fork", origin="https://github.com/acme/setup-wizard.git")
        self.assertEqual(core.edition_info(fork, upstream=official)["edition"], "fork")
        pointed = core.edition_info(stock, upstream="https://github.com/acme")
        self.assertEqual(pointed["edition"], "fork")
        dirty = self._git_repo("dirty", origin=official + "/setup-wizard.git", dirty=True)
        info = core.edition_info(dirty, upstream=official)
        self.assertEqual((info["edition"], info["state"]), ("fork", "modified"))
        self.assertTrue(any("local changes" in r for r in info["reasons"]))
        # not a git clone (for example a downloaded ZIP) is treated as stock and clean of evidence
        plain = os.path.join(self.tmp, "plain")
        os.makedirs(plain)
        self.assertEqual(core.edition_info(plain, upstream=official)["state"], "not a git clone")

    def test_edition_is_recorded_in_the_config_with_the_upstream(self):
        self.through_locations()
        cfg = json.loads(rd(os.path.join(self.root, "operator", "starlight.config.json")))
        self.assertIn(cfg["edition"], ("stock", "fork"))
        self.assertTrue(cfg["upstream"].startswith("https://"))
        self.assertIn("repos", cfg)

    def test_upstream_comes_from_a_file_so_a_fork_can_repoint_it(self):
        p = os.path.join(self.tmp, "upstream.json")
        wr(p, json.dumps({"organizationUrl": "https://github.com/acme/"}))
        self.assertEqual(core.load_upstream(p), "https://github.com/acme")
        wr(p, json.dumps({"organizationUrl": "file:///etc"}))
        self.assertEqual(core.load_upstream(p), "https://github.com/StarlightGrid")   # only https is accepted
        self.assertEqual(core.load_upstream(os.path.join(self.tmp, "missing.json")), "https://github.com/StarlightGrid")

    def test_legal_numbering_is_unique_stable_and_leaves_gaps(self):
        nums, secs = core.numbering(self.w.spec)
        every = []
        for st in self.w.steps:
            n = nums[st["id"]]
            self.assertTrue(n["num"].startswith(secs[st["section"]] + "."), st["id"])
            every.append(n["num"])
            for per_block in n["items"]:
                every.extend(per_block or [])
            every.extend(n["fields"])
        self.assertEqual(len(every), len(set(every)), "a number is used twice")
        self.assertEqual(nums["welcome"]["num"], "1.1")
        # the numbers a person quotes do not move when the mode hides other steps
        before = {k: v["num"] for k, v in nums.items()}
        self.start(mode="local")
        state = self.call("GET", "/api/state")[1]
        shown = {s["id"]: s["num"] for s in state["steps"] if s["active"]}
        self.assertNotIn("github-owner", shown)
        for sid, num in shown.items():
            self.assertEqual(num, before[sid], sid)
        self.assertEqual([s["num"] for s in state["sections"]], [str(i + 1) for i in range(len(state["sections"]))])

    def test_state_carries_numbers_for_steps_instructions_and_questions(self):
        steps = {s["id"]: s for s in self.call("GET", "/api/state")[1]["steps"] if s["active"]}
        owner = steps["github-owner"]
        self.assertEqual(owner["num"], "2.1")
        self.assertEqual([f["num"] for f in owner["fields"]], ["2.1.1", "2.1.2"])
        listed = [b for b in steps["locations"]["blocks"] if b["type"] == "list"][0]
        self.assertEqual(listed["nums"], ["3.2.1", "3.2.2", "3.2.3", "3.2.4"])

    def test_log_labels_use_the_number(self):
        self.assertEqual(self.w.label("github-owner"), "2.1 github-owner")

    def test_the_welcome_says_who_the_wizard_is_for(self):
        text = json.dumps(self.w.by_id["welcome"]).lower()
        self.assertIn("your own virtual enterprise", text)
        # anyone running the wizard has chosen to build, so it does not talk to product users
        self.assertNotIn("finished product", text)
        self.assertNotIn("download the app", text)
        # the welcome introduces one idea. stock/fork and the GitHub modes are explained where they come up
        self.assertNotIn("fork", text)
        self.assertNotIn("local only", text)

    def test_defaults_validation_and_gating(self):
        self.start()
        s, d, _ = self.owner(owner_name="")
        self.assertIn("owner_name", d["errors"])
        s, d, _ = self.owner(owner_name="bad name!")
        self.assertIn("owner_name", d["errors"])
        self.assertTrue(self.owner(owner_name="Acme")[1]["ok"])
        # secrets must sit outside the workspace
        s, d, _ = self.where(self.root + "/inside")
        self.assertIn("base", d["errors"])
        # later steps stay locked until earlier ones are done
        self.assertEqual(self.identity()[0], 409)
        self.assertTrue(self.where()[1]["ok"])
        self.step("locations", "run", {"which": "action"})
        # the agent username has no invented default: the account already exists, so you say what it is
        s, d, _ = self.identity(username="")
        self.assertIn("agent_username", d["errors"])
        s, d, _ = self.identity()
        self.assertTrue(d["ok"], d)
        self.assertEqual(self.w.answers["agent_username"], "acme-agent")

    def test_any_agent_username_is_accepted_and_the_scope_follows_the_owner(self):
        self.through_locations()
        s, d, _ = self.identity(username="Whatever-Bot")
        self.assertTrue(d["ok"], d)
        self.assertEqual(self.w.answers["agent_username"], "Whatever-Bot")
        for sid in ("a-signup", "a-2fa", "a-profile", "a-access-org", "a-org-settings"):
            self.step(sid, "confirm", {"confirmed": True})
        for sid in ("a-keys",):
            self.step(sid, "run", {"which": "action"})
        self.step("a-add-keys", "confirm", {"confirmed": True})
        # the token step and key test need the network, so skip ahead is not possible: set statuses directly
        # the npm scope is never asked: GitHub Packages needs it to be the owner's name
        self.w.write_config()
        self.assertEqual(json.loads(rd(self.w.config_path))["npmScope"], "@acme")

    def test_locations_modes_and_config(self):
        self.through_locations()
        base = os.path.join(self.tmp, "Development", "StarlightGridSupport")
        sec = os.path.join(base, "secrets")
        mode = lambda p: stat.S_IMODE(os.stat(p).st_mode)
        self.assertEqual(mode(sec), 0o700)
        self.assertEqual(mode(os.path.join(sec, "agent")), 0o700)
        sf = os.path.join(sec, "starlight.secrets.env")
        self.assertEqual(mode(sf), 0o600)
        cfg = json.loads(rd(os.path.join(self.root, "operator", "starlight.config.json")))
        self.assertEqual(cfg["owner"]["slug"], "acme")
        self.assertEqual(cfg["license"], "MIT")
        self.assertEqual(cfg["paths"]["secrets"], sec)
        # running again never overwrites the secrets file
        core.secrets_set(sf, "NPM_EMAIL", "keep@me.example")
        self.step("locations", "run", {"which": "action"})
        self.assertEqual(core.secrets_get(sf, "NPM_EMAIL"), "keep@me.example")

    def test_private_values_go_only_to_the_secrets_file(self):
        self.through_locations()
        s, d, _ = self.identity()
        self.assertTrue(d["ok"], d)
        sf = os.path.join(self.tmp, "Development", "StarlightGridSupport", "secrets", "starlight.secrets.env")
        self.assertEqual(core.secrets_get(sf, "AGENT_EMAIL"), "agent-secret@private.example")
        self.assertIn("agent-secret@private.example", core.secrets_get(sf, "SCAN_DENYLIST"))
        # the template's comment on the line survives
        self.assertIn("login and recovery address", rd(sf))
        # the address appears in no operator file, no state response, and no log message
        for name in os.listdir(os.path.join(self.root, "operator")):
            self.assertNotIn("agent-secret@private.example", rd(os.path.join(self.root, "operator", name)), name)
        state = json.dumps(self.call("GET", "/api/state")[1])
        self.assertNotIn("agent-secret@private.example", state)
        self.assertNotIn("agent-secret@private.example", "\n".join(self.messages))
        # leaving a saved private field blank keeps it
        s, d, _ = self.identity(email="")
        self.assertTrue(d["ok"], d)
        self.assertEqual(core.secrets_get(sf, "AGENT_EMAIL"), "agent-secret@private.example")

    def test_keys_are_generated_once_and_never_overwritten(self):
        self.through_locations()
        self.identity(email="a@b.example")
        for sid in ("a-signup", "a-2fa", "a-profile", "a-access-org", "a-org-settings"):
            s, d, _ = self.step(sid, "confirm", {"confirmed": True})
            self.assertEqual(s, 200, (sid, d))
        s, d, _ = self.step("a-keys", "run", {"which": "action"})
        self.assertTrue(d["ok"], d)
        agent = os.path.join(self.tmp, "Development", "StarlightGridSupport", "secrets", "agent")
        before = rd(os.path.join(agent, "id_auth"))
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(agent, "id_auth")).st_mode), 0o600)
        s, d, _ = self.step("a-keys", "run", {"which": "action"})
        self.assertEqual(before, rd(os.path.join(agent, "id_auth")))
        # public keys come back from onOpen, and the private key is nowhere in any response
        self.step("a-keys", "confirm", {"confirmed": True})
        s, d, _ = self.step("a-add-keys", "run", {"which": "open"})
        self.assertTrue(d["data"]["public_keys"]["auth"].startswith("ssh-ed25519 "))
        everything = json.dumps(self.call("GET", "/api/state")[1]) + json.dumps(d)
        self.assertNotIn("BEGIN OPENSSH PRIVATE KEY", everything)
        sf = os.path.join(self.tmp, "Development", "StarlightGridSupport", "secrets", "starlight.secrets.env")
        self.assertTrue(core.secrets_get(sf, "GH_AGENT_SSH_AUTH_KEY").endswith("id_auth"))

    def test_personal_owner_swaps_the_access_steps(self):
        self.start()
        self.owner(owner_type="personal")
        ids = [s["id"] for s in self.call("GET", "/api/state")[1]["steps"] if s["active"]]
        self.assertIn("a-access-personal", ids)
        self.assertNotIn("a-access-org", ids)
        self.assertNotIn("a-org-settings", ids)

    def test_progress_persists_and_reset_keeps_files(self):
        self.through_locations()
        w2 = core.Wizard(root=self.root)
        self.assertEqual(w2.status("locations"), "done")
        self.call("POST", "/api/reset", {})
        self.assertEqual(self.w.answers, {})
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "Development", "StarlightGridSupport", "secrets", "starlight.secrets.env")))

    def test_names_take_githubs_casing_but_never_another_name(self):
        self.w.answers["agent_username"] = "acme-agent"
        actions._use_github_casing(self.w, "agent_username", {"login": "Acme-Agent"})
        self.assertEqual(self.w.answers["agent_username"], "Acme-Agent")         # commits show it as GitHub does
        actions._use_github_casing(self.w, "agent_username", {"login": "someone-else"})
        self.assertEqual(self.w.answers["agent_username"], "Acme-Agent")
        self.assertEqual(core.Wizard(root=self.root).answers["agent_username"], "Acme-Agent")   # saved

    # ---- maintainer path (steps.maintainer.json, Initialize.command --maintainer)
    def use_maintainer(self):
        self.w = core.Wizard(root=self.root, log=self.messages.append, maintainer=True)
        self.httpd.RequestHandlerClass = server.make_handler(self.w, self.token, self.port, self.quit)

    def test_consumers_never_see_maintainer_steps(self):
        st = self.call("GET", "/api/state")[1]
        self.assertFalse(st["maintainer"])
        self.assertFalse([s["id"] for s in st["steps"] if s["id"].startswith("m-")])
        self.assertEqual([s["num"] for s in st["sections"]], [str(i + 1) for i in range(len(st["sections"]))])

    def test_maintainer_steps_sit_where_needed_and_never_shift_consumer_numbers(self):
        mw = core.Wizard(root=self.root, maintainer=True)
        for sid, n in self.w.nums.items():
            self.assertEqual(mw.nums[sid]["num"], n["num"], sid)
        self.assertEqual([mw.sec_nums[s["id"]] for s in mw.spec["sections"] if s.get("maintainer")], ["M1", "M2", "M3", "M4"])
        ids = [s["id"] for s in mw.steps]
        # the domain and its mail exist before any account needs an address there
        self.assertLess(ids.index("github-owner"), ids.index("m-domain"))
        self.assertLess(ids.index("m-mail"), ids.index("a-signup"))
        self.assertLess(ids.index("m-npm"), ids.index("m-machine"))
        self.assertLess(ids.index("m-dns"), ids.index("finish"))
        self.assertLess(ids.index("m-host-account"), ids.index("m-dns"))
        for s in mw.steps:
            self.assertTrue(s.get("why"), s["id"])
            for k in ("action", "check", "onOpen", "afterSave"):
                if s.get(k):
                    self.assertIn(s[k], actions.ACTIONS, s["id"])
            if s["section"] == "m-hosting":
                self.assertTrue(s.get("skippable"), s["id"])      # Phase 6: skip now, come back later

    def test_maintainer_flow_saves_the_domain_and_keeps_emails_private(self):
        self.use_maintainer()
        self.start()
        self.assertTrue(self.call("GET", "/api/state")[1]["maintainer"])
        self.assertTrue(self.owner()[1]["ok"])
        s, d, _ = self.step("m-domain", "submit", {"values": {"domain": "Not A Domain"}})
        self.assertIn("domain", d["errors"])
        s, d, _ = self.step("m-domain", "submit", {"values": {"domain": ""}})
        self.assertTrue(d["ok"], d)
        self.assertEqual(self.w.answers["domain"], "acme.com")            # the default follows the owner
        self.assertEqual(self.step("m-mail", "confirm", {"confirmed": True})[0], 200)
        self.assertTrue(self.where()[1]["ok"])
        self.assertTrue(self.step("locations", "run", {"which": "action"})[1]["ok"])
        for s in self.w.steps:                                           # the agent steps need the network
            if s["id"] == "m-npm":
                break
            if self.w.status(s["id"]) not in ("done", "skipped"):
                self.w.set_status(s["id"], "done")
        s, d, _ = self.step("m-npm", "submit", {"values": {"npm_email": "npm-secret@private.example"}})
        self.assertTrue(d["ok"], d)
        sf = self.w.secrets_file()
        self.assertEqual(core.secrets_get(sf, "NPM_EMAIL"), "npm-secret@private.example")
        self.assertIn("npm-secret@private.example", core.secrets_get(sf, "SCAN_DENYLIST"))
        cfg = rd(self.w.config_path)
        self.assertNotIn("npm-secret", cfg)
        self.assertEqual(json.loads(cfg)["domain"], "acme.com")
        self.assertEqual(json.loads(cfg)["npmScope"], "@acme")

    def test_bad_maintainer_files_are_refused(self):
        base = {"schemaVersion": 1, "sections": [{"id": "m-x", "title": "X", "after": "github"}],
                "steps": [{"id": "m-a", "section": "m-x", "type": "info", "title": "A", "why": "w"}]}
        def load(spec):
            p = os.path.join(self.tmp, "m.json")
            wr(p, json.dumps(spec))
            return core.load_steps(core.STEPS_PATH, p)
        self.assertNotEqual(load(base)["steps"][-1]["section"], "m-x")     # merged in place, not left at the end
        bad_after = json.loads(json.dumps(base)); bad_after["sections"][0]["after"] = "nowhere"
        bad_section = json.loads(json.dumps(base)); bad_section["steps"][0]["section"] = "github"
        dup = json.loads(json.dumps(base)); dup["steps"][0]["id"] = "welcome"
        for spec in (bad_after, bad_section, dup):
            with self.assertRaises(ValueError):
                load(spec)

    def test_secrets_file_rules(self):
        p = os.path.join(self.tmp, "s.env")
        wr(p, "TOKEN=            # keep this note\nOTHER=1\n")
        core.secrets_set(p, "TOKEN", "abc123")
        self.assertIn("TOKEN=abc123  # keep this note", rd(p))
        core.secrets_set(p, "NEWKEY", "x")
        self.assertIn("NEWKEY=x", rd(p))
        self.assertEqual(core.secrets_get(p, "OTHER"), "1")
        for bad in ("two words", "line\nbreak", "has#hash", "$(cmd)", "`cmd`"):
            with self.assertRaises(ValueError):
                core.secrets_set(p, "TOKEN", bad)
        with self.assertRaises(ValueError):
            core.secrets_set(p, "bad key", "x")

    def test_checks_run_and_never_raise(self):
        import actions
        for name in ("check_machine", "check_claude"):
            res = actions.ACTIONS[name][0](self.w)
            self.assertIn("ok", res)
            self.assertIsInstance(res["message"], str)


if __name__ == "__main__":
    unittest.main()
