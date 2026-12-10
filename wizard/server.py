"""Starlight Grid setup wizard: a local web server for the setup UI.

Security model (see docs/DESIGN.md):
- binds to 127.0.0.1 only, on a random port
- a random token per run, required on every API call (sent in a header, never in a URL the server sees)
- the Host header must be this server, and POST requests must come from this server's own origin
- the page can only name a step. steps.json and the allowlist in actions.py decide what runs
- values are never logged, and secret values are never returned
"""
import argparse
import hmac
import json
import os
import re
import secrets
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)   # python is started with -I, which drops the script folder from sys.path

import actions  # noqa: E402,F401  (registers the allowlist)
from core import MAINTAINER_STEPS_PATH, REPO, Wizard, secrets_set  # noqa: E402

STATIC = os.path.join(HERE, "static")
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}
MAX_BODY = 64 * 1024
STEP_PATH = re.compile(r"^/api/step/([a-z0-9-]+)/(submit|confirm|run|skip)$")


class Logger:
    """Prints to the terminal and appends to logs/wizard-*.log. Messages never contain values."""

    def __init__(self):
        logdir = os.path.join(REPO, "logs")
        self.path = None
        try:
            os.makedirs(logdir, exist_ok=True)
            self.path = os.path.join(logdir, "wizard-%s.log" % time.strftime("%Y%m%d-%H%M%S"))
            olds = sorted(f for f in os.listdir(logdir) if f.startswith("wizard-") and f.endswith(".log"))
            for f in olds[:-19]:
                try:
                    os.unlink(os.path.join(logdir, f))
                except OSError:
                    pass
        except OSError:
            self.path = None

    def __call__(self, msg):
        line = "%s  %s" % (time.strftime("%H:%M:%S"), msg)
        print("    " + line, flush=True)
        if self.path:
            try:
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write(line + "\n")
            except OSError:
                pass


class Api:
    def __init__(self, wizard):
        self.w = wizard

    def handle_step(self, step_id, verb, body):
        w = self.w
        with w.lock:
            step = w.by_id.get(step_id)
            if not step or not w.visible(step):
                return 404, {"ok": False, "message": "No such step."}
            if not w.can_act(step_id):
                return 409, {"ok": False, "message": "Finish the earlier steps first."}
            if verb == "skip":
                if not step.get("skippable"):
                    return 400, {"ok": False, "message": "This step cannot be skipped."}
                w.set_status(step_id, "skipped")
                w.log("step %s: skipped" % w.label(step_id))
                return 200, {"ok": True}
            if verb == "confirm":
                if step["type"] not in ("manual", "info"):
                    return 400, {"ok": False, "message": "This step is not confirmed that way."}
                if step["type"] == "manual" and body.get("confirmed") is not True:
                    return 400, {"ok": False, "message": "Tick the box to confirm."}
                w.set_status(step_id, "done")
                w.log("step %s: confirmed" % w.label(step_id))
                return 200, {"ok": True}
            if verb == "run":
                which = body.get("which")
                if which not in ("action", "check", "open", "prefill", "reminder"):
                    return 400, {"ok": False, "message": "Unknown request."}
                res = w.run_named(step, which)
                if which == "action" and res["ok"]:
                    w.set_status(step_id, "done")
                out = {"ok": res["ok"], "message": res["message"], "details": res["details"], "links": res.get("links", [])}
                if which in ("open", "prefill"):
                    out["data"] = res.get("data", {})
                return 200, out
            if verb == "submit":
                return self.submit_form(step, body)
        return 400, {"ok": False, "message": "Unknown request."}

    def submit_form(self, step, body):
        w = self.w
        if step["type"] != "form":
            return 400, {"ok": False, "message": "This step has no form."}
        values = body.get("values")
        if not isinstance(values, dict):
            return 400, {"ok": False, "message": "No values."}
        clean, private, errors = w.validate(step, values)
        if errors:
            return 200, {"ok": False, "errors": errors, "message": "Please fix the highlighted fields."}
        sf = w.secrets_file()
        if private and not os.path.isfile(sf):
            return 200, {"ok": False, "message": "The secrets file does not exist yet. Go back and create the folders first."}
        for f in step["fields"]:
            if f.get("private") and f["key"] in private:
                try:
                    secrets_set(sf, f["secret_key"], private[f["key"]])
                except ValueError as e:
                    return 200, {"ok": False, "errors": {f["key"]: str(e)}, "message": "Please fix the highlighted fields."}
        w.answers.update(clean)
        infer = step.get("infer") or {}
        for dest, value in (infer.get("set") or {}).items():
            w.answers[dest] = value
        for dest, src in (infer.get("copy") or {}).items():
            if w.answers.get(src):
                w.answers[dest] = w.answers[src]
        w.save()
        if os.path.isdir(w.context()["secrets"]) and os.path.isfile(w.config_path):
            w.write_config()
        w.log("step %s: saved %d answers%s" % (w.label(step["id"]), len(clean), (" and %d private values" % len(private)) if private else ""))
        if step.get("afterSave"):
            res = w.run_named(step, "after")
            if not res["ok"] and step.get("afterSaveRequired"):
                return 200, {"ok": False, "message": res["message"], "details": res["details"]}
            if not res["ok"] and step.get("afterSaveOverridable") and body.get("ignoreCheck") is not True:
                return 200, {"ok": False, "message": res["message"], "details": res["details"],
                             "links": res.get("links", []), "canContinue": True}
        w.set_status(step["id"], "done")
        return 200, {"ok": True}


def make_handler(wizard, token, port, quit_event):
    api = Api(wizard)
    hosts = {"127.0.0.1:%d" % port, "localhost:%d" % port}
    origins = {"http://127.0.0.1:%d" % port, "http://localhost:%d" % port}

    class Handler(BaseHTTPRequestHandler):
        server_version = "StarlightWizard"
        sys_version = ""

        def log_message(self, fmt, *args):      # no request logging: paths and bodies stay out of logs
            return

        def _send(self, code, body, ctype="application/json; charset=utf-8"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)

        def _guard(self, post):
            if self.headers.get("Host", "") not in hosts:
                self._send(403, {"ok": False, "message": "Bad host."})
                return False
            if post:
                if self.headers.get("Origin", "") not in origins:
                    self._send(403, {"ok": False, "message": "Bad origin."})
                    return False
                if not self.headers.get("Content-Type", "").startswith("application/json"):
                    self._send(415, {"ok": False, "message": "JSON only."})
                    return False
            return True

        def _authed(self):
            sent = self.headers.get("X-Wizard-Token", "")
            if not hmac.compare_digest(sent.encode("utf-8"), token.encode("utf-8")):
                self._send(401, {"ok": False, "message": "Missing or wrong token. Open the address printed in the terminal."})
                return False
            return True

        def do_GET(self):
            if not self._guard(False):
                return
            path = self.path.split("?", 1)[0]
            if path in STATIC_FILES:
                name, ctype = STATIC_FILES[path]
                with open(os.path.join(STATIC, name), "rb") as f:
                    self._send(200, f.read(), ctype)
                return
            if path == "/api/state":
                if self._authed():
                    self._send(200, wizard.state())
                return
            self._send(404, {"ok": False, "message": "Not found."})

        def do_POST(self):
            if not self._guard(True) or not self._authed():
                return
            path = self.path.split("?", 1)[0]
            try:
                n = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                n = -1
            if n < 0 or n > MAX_BODY:
                self._send(413, {"ok": False, "message": "Request too large."})
                return
            try:
                body = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
                if not isinstance(body, dict):
                    raise ValueError
            except (ValueError, UnicodeDecodeError):
                self._send(400, {"ok": False, "message": "Bad JSON."})
                return
            if path == "/api/reset":
                wizard.reset()
                wizard.log("progress reset (your files, keys, and secrets are untouched)")
                self._send(200, {"ok": True})
                return
            if path == "/api/quit":
                wizard.log("quit requested from the page")
                self._send(200, {"ok": True})
                quit_event.set()
                return
            m = STEP_PATH.match(path)
            if not m:
                self._send(404, {"ok": False, "message": "Not found."})
                return
            code, payload = api.handle_step(m.group(1), m.group(2), body)
            self._send(code, payload)
            if wizard.should_exit:
                quit_event.set()

    return Handler


def main(argv=None):
    ap = argparse.ArgumentParser(description="Starlight Grid setup wizard")
    ap.add_argument("--check", action="store_true", help="check the wizard files and exit; changes nothing")
    ap.add_argument("--no-browser", action="store_true", help="do not open a browser")
    ap.add_argument("--port", type=int, default=0, help="port (default: a random free port)")
    ap.add_argument("--maintainer", action="store_true",
                    help="also show the steps only the brand owner needs when building everything from scratch (steps.maintainer.json)")
    args = ap.parse_args(argv)

    if args.check:
        try:
            from core import load_steps
            spec = load_steps(maintainer_path=MAINTAINER_STEPS_PATH)   # checks both files, merged
            import actions as a
            known = set(a.ACTIONS)
            for s in spec["steps"]:
                for k in ("action", "check", "onOpen", "afterSave"):
                    if s.get(k) and s[k] not in known:
                        raise ValueError("step %s names an action that is not on the allowlist: %s" % (s["id"], s[k]))
            print("    ok: %d steps, %d allowlisted actions" % (len(spec["steps"]), len(known)))
        except Exception as e:
            print("    STOPPED: %s" % e)
            return 1
        return 0

    log = Logger()
    wizard = Wizard(log=log, maintainer=args.maintainer)
    token = secrets.token_urlsafe(32)
    quit_event = threading.Event()
    httpd = ThreadingHTTPServer(("127.0.0.1", args.port), None)
    port = httpd.server_address[1]
    httpd.RequestHandlerClass = make_handler(wizard, token, port, quit_event)
    url = "http://127.0.0.1:%d/#token=%s" % (port, token)

    print()
    print("    Starlight Grid setup wizard%s" % (" (maintainer: includes the from-scratch steps)" if args.maintainer else ""))
    print("    Running on this computer only (127.0.0.1). Workspace: %s" % wizard.root)
    print("    Open this address if your browser does not open by itself:")
    print("    %s" % url)
    print("    Leave this window open. Press Ctrl-C to stop.")
    if log.path:
        print("    Log of this run: %s" % log.path)
    print(flush=True)

    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    if not args.no_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        while not quit_event.wait(0.5):
            pass
        time.sleep(0.8)         # let the last response reach the page
    except KeyboardInterrupt:
        print("\n    Stopped.")
    httpd.shutdown()
    httpd.server_close()
    log("wizard stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
