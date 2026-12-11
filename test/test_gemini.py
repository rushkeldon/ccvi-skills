#!/usr/bin/env python3
"""
Harness for plugin/skills/gemini/scripts/gemini.py.

Runs the real script as a subprocess against a throwaway HOME. A fake `security`
(backed by $HOME/keychain.txt) and a fake `osascript` (logging its argv) sit first on
PATH, and GEMINI_API_BASE points at a local fake Gemini server that serves queued
responses and 302s for the grounding redirects. Retry sleeps and configure waits are
shrunk through the script's env hooks, so the run takes a few seconds.

Run:  python3 test/test_gemini.py     (exit 0 = all green; exit 1 = failures)

Dev artifact - NOT shipped in any package (lives outside the skill dir).
"""

import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SCRIPT = os.path.join(REPO, "plugin", "skills", "gemini", "scripts", "gemini.py")
KEY = "AIzaFAKE-test-key-0123456789"

FAKE = {"queue": [], "requests": [], "models": []}


class Handler(http.server.BaseHTTPRequestHandler):
  def _record(self, body=None):
    FAKE["requests"].append({"method": self.command, "path": self.path,
                             "headers": dict(self.headers), "body": body})

  def _send(self, status, payload):
    data = json.dumps(payload).encode()
    self.send_response(status)
    self.send_header("Content-Type", "application/json")
    self.send_header("Content-Length", str(len(data)))
    self.end_headers()
    self.wfile.write(data)

  def do_HEAD(self):
    if self.path.startswith("/redirect/"):
      n = self.path.rsplit("/", 1)[1]
      self.send_response(302)
      self.send_header("Location", "https://real.example/{}".format(n))
      self.end_headers()
    else:
      self.send_response(200)
      self.end_headers()

  def do_GET(self):
    self._record()
    if self.path.startswith("/v1beta/models"):
      self._send(200, {"models": FAKE["models"]})
    else:
      self._send(404, {"error": {"status": "NOT_FOUND", "message": "no"}})

  def do_POST(self):
    n = int(self.headers.get("Content-Length", "0"))
    body = json.loads(self.rfile.read(n) or b"{}")
    self._record(body)
    if FAKE["queue"]:
      status, payload = FAKE["queue"].pop(0)
    else:
      status, payload = 500, {"error": {"status": "INTERNAL", "message": "queue empty"}}
    self._send(status, payload)

  def log_message(self, *a):
    pass


SECURITY = r"""#!/bin/sh
store="$HOME/keychain.txt"
case "$1" in
  find-generic-password)
    [ -f "$store" ] || { echo "security: The specified item could not be found in the keychain." >&2; exit 44; }
    cat "$store"; exit 0 ;;
  add-generic-password)
    last=""; for a in "$@"; do last="$a"; done
    if [ "$last" = "-w" ]; then IFS= read -r v || exit 1; printf '%s\n' "$v" > "$store"; exit 0; fi
    exit 1 ;;
esac
exit 1
"""

OSASCRIPT = """#!/bin/sh
printf '%s\\n' "$*" >> "$HOME/osascript.log"
exit 0
"""

results = []


def check(name, cond, detail=""):
  results.append((name, bool(cond)))
  mark = "ok  " if cond else "FAIL"
  print("{} {}{}".format(mark, name, "" if cond else "  -- " + str(detail)[:400]))


def grounded(text="Node 26.13.0 is the LTS.", chunks=2, queries=("node lts",)):
  port = FAKE["port"]
  gm = {"webSearchQueries": list(queries),
        "searchEntryPoint": {"renderedContent": "<div>chips</div>"},
        "groundingChunks": [{"web": {"title": "site{}.example".format(i),
                                     "uri": "http://127.0.0.1:{}/redirect/{}".format(port, i)}}
                            for i in range(chunks)],
        "groundingSupports": [{"segment": {"text": "0, short"}, "groundingChunkIndices": [0]},
                              {"segment": {"text": "Node 26.13.0 is the current LTS line."},
                               "groundingChunkIndices": [0]}] if chunks else []}
  if not chunks:
    gm = {}
  return 200, {"candidates": [{"content": {"parts": [{"text": text}]},
                               "finishReason": "STOP", "groundingMetadata": gm}]}


def err(status, code, message="m", reason=None):
  e = {"error": {"code": code, "status": status, "message": message}}
  if reason:
    e["error"]["details"] = [{"reason": reason}]
  return code, e


class Env:
  def __init__(self, key=True):
    self.home = tempfile.mkdtemp(prefix="gemini_test_")
    self.bin = os.path.join(self.home, "bin")
    os.makedirs(self.bin)
    for name, body in (("security", SECURITY), ("osascript", OSASCRIPT)):
      p = os.path.join(self.bin, name)
      with open(p, "w") as fh:
        fh.write(body)
      os.chmod(p, 0o755)
    if key:
      with open(os.path.join(self.home, "keychain.txt"), "w") as fh:
        fh.write(KEY + "\n")

  def run(self, args, stdin="", extra=None):
    env = dict(os.environ, HOME=self.home, PATH=self.bin + os.pathsep + os.environ["PATH"],
               GEMINI_API_BASE="http://127.0.0.1:{}".format(FAKE["port"]),
               GEMINI_RETRY_SLEEP="0", GEMINI_WAIT_CHUNK="1", GEMINI_WAIT_TOTAL="3",
               GEMINI_PLATFORM="darwin")
    env.update(extra or {})
    r = subprocess.run([sys.executable, SCRIPT] + args, input=stdin, capture_output=True,
                       text=True, env=env, timeout=60)
    return r.returncode, r.stdout, r.stderr

  def path(self, *parts):
    return os.path.join(self.home, *parts)

  def close(self):
    shutil.rmtree(self.home, ignore_errors=True)


def reset(queue=()):
  FAKE["queue"] = list(queue)
  FAKE["requests"] = []


def posts():
  return [r for r in FAKE["requests"] if r["method"] == "POST"]


def main():
  server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
  FAKE["port"] = server.server_address[1]
  threading.Thread(target=server.serve_forever, daemon=True).start()
  leaks = []

  e = Env()
  try:
    # 1, 2
    code, out, _ = e.run([])
    check("1 no args exits 2", code == 2, code)
    code, out, _ = e.run(["search", "x"], extra={"GEMINI_PLATFORM": "linux"})
    check("2 non-macOS exits 4 with the macOS-only line",
          code == 4 and "macOS only" in out, (code, out))

    # 3, 5, 6
    reset([grounded()])
    code, out, errs = e.run(["search", "latest", "node", "lts"])
    leaks.append(out + errs)
    cfg = json.load(open(e.path(".ccvi", "gemini.json")))
    check("3 search seeds the default gemini.json",
          cfg.get("model") == "gemini-3.8-flash" and cfg.get("thinkingBudget") == 1024
          and "modelPro" not in cfg, cfg)
    check("5 search happy path output", code == 0 and "model: gemini-3.8-flash" in out
          and "queries: node lts" in out and "Node 26.13.0 is the LTS." in out
          and "sources:" in out and "https://real.example/0" in out
          and "   Node 26.13.0 is the current LTS line." in out
          and "chips" not in out, (code, out))
    req = posts()[0]
    hdrs = {k.lower(): v for k, v in req["headers"].items()}
    check("6 key in header only; google_search; thinkingBudget 1024",
          hdrs.get("x-goog-api-key") == KEY and "key=" not in req["path"]
          and req["body"]["tools"] == [{"google_search": {}}]
          and req["body"]["generationConfig"]["thinkingConfig"]["thinkingBudget"] == 1024
          and req["path"].endswith("/models/gemini-3.8-flash:generateContent"), req)

    # 8
    reset([grounded(chunks=0)])
    code, out, _ = e.run(["search", "q"])
    check("8 ungrounded answer says so", code == 0
          and "sources: none (answer not grounded)" in out, out)

    # 9
    reset([grounded()])
    q = "what's \"the\" deal with it's quotes"
    code, out, _ = e.run(["search", "--stdin"], stdin=q + "\n")
    check("9 --stdin carries quotes intact", code == 0
          and posts()[0]["body"]["contents"][0]["parts"][0]["text"] == q, posts())

    # 10, 11
    reset([err("UNAVAILABLE", 503), err("UNAVAILABLE", 503), grounded()])
    code, out, errs = e.run(["search", "q"])
    leaks.append(out + errs)
    check("10 503, 503, 200 succeeds after 3 requests", code == 0 and len(posts()) == 3,
          (code, len(posts())))
    reset([err("UNAVAILABLE", 503, "high demand")] * 3)
    code, out, errs = e.run(["search", "q"])
    leaks.append(out + errs)
    check("11 three 503s exit 6", code == 6 and "upstream 503" in out, (code, out))

    # 12, 13
    reset([err("RESOURCE_EXHAUSTED", 429, "quota")])
    code, out, _ = e.run(["search", "q"])
    check("12 429 exits 5, links limits, one request", code == 5
          and "https://ai.dev/rate-limit" in out and len(posts()) == 1, (code, out))
    reset([err("INVALID_ARGUMENT", 400, "API key not valid", reason="API_KEY_INVALID")])
    code, out, _ = e.run(["search", "q"])
    check("13 400 API_KEY_INVALID exits 9", code == 9 and "key rejected" in out, (code, out))

    # 14
    six = ["https://a.example/{}".format(i) for i in range(6)]
    c1 = e.run(["read"] + six)[0]
    c2 = e.run(["read"])[0]
    c3 = e.run(["read", "ftp://x"])[0]
    check("14 read rejects 6 URLs, none, and non-http", (c1, c2, c3) == (2, 2, 2), (c1, c2, c3))

    # 15
    reset([(200, {"candidates": [{"content": {"parts": [{"text": "Page says X."}]},
                                  "urlContextMetadata": {"urlMetadata": [
                                    {"retrievedUrl": "https://a.example/1",
                                     "urlRetrievalStatus": "URL_RETRIEVAL_STATUS_SUCCESS"},
                                    {"retrievedUrl": "https://a.example/1",
                                     "urlRetrievalStatus": "URL_RETRIEVAL_STATUS_SUCCESS"}]}}]})])
    code, out, _ = e.run(["read", "https://a.example/1", "https://b.example/2",
                          "--question", "what?"])
    body = posts()[0]["body"]
    check("15 read happy path: url_context, deduped pages, missing URL flagged",
          code == 0 and body["tools"] == [{"url_context": {}}]
          and "systemInstruction" not in body
          and "what?" in body["contents"][0]["parts"][0]["text"]
          and out.count("- https://a.example/1 - ok") == 1
          and "- https://b.example/2 - not retrieved" in out, (code, out, body))

    # 16
    FAKE["models"] = [
      {"name": "models/gemini-9-flash", "supportedGenerationMethods": ["generateContent"]},
      {"name": "models/gemini-8-flash", "supportedGenerationMethods": ["generateContent"]},
      {"name": "models/gemini-7-flash", "supportedGenerationMethods": ["generateContent"]},
      {"name": "models/gemini-9-flash-lite", "supportedGenerationMethods": ["generateContent"]},
      {"name": "models/gemini-9-pro", "supportedGenerationMethods": ["generateContent"]},
      {"name": "models/text-embedding", "supportedGenerationMethods": ["embedContent"]},
    ]
    # 21: a working configured model is kept, with no model listing at all
    reset([grounded()])
    code, out, errs = e.run(["configure"])
    leaks.append(out + errs)
    probed = [r["path"].split("/models/")[1].split(":")[0] for r in posts()]
    cfg = json.load(open(e.path(".ccvi", "gemini.json")))
    check("21 configure shows settings and keeps a working model",
          code == 0 and probed == ["gemini-3.8-flash"] and cfg["model"] == "gemini-3.8-flash"
          and "settings (" in out and "thinkingBudget  1024" in out and "key present" in out
          and "no change" in out
          and not any(r["method"] == "GET" for r in FAKE["requests"]), (code, out, probed))

    # 16: the configured model misses, so fall back: flash first, then flash-lite
    reset([err("RESOURCE_EXHAUSTED", 429), err("RESOURCE_EXHAUSTED", 429),
           err("NOT_FOUND", 404), grounded()])
    if os.path.exists(e.path("osascript.log")):
      os.remove(e.path("osascript.log"))
    code, out, errs = e.run(["configure"])
    leaks.append(out + errs)
    probed = [r["path"].split("/models/")[1].split(":")[0] for r in posts()]
    cfg = json.load(open(e.path(".ccvi", "gemini.json")))
    check("16 configure: dead model falls back, skips 429 and 404, saves winner",
          code == 0 and not os.path.exists(e.path("osascript.log"))
          and probed == ["gemini-3.8-flash", "gemini-9-flash", "gemini-8-flash", "gemini-7-flash"]
          and cfg["model"] == "gemini-7-flash"
          and "configured - model gemini-7-flash (was gemini-3.8-flash)" in out,
          (code, out, probed, cfg))

    # 22: --model that does not answer saves nothing
    reset([err("RESOURCE_EXHAUSTED", 429)])
    code, out, _ = e.run(["configure", "--model", "gemini-9-pro", "--thinking-budget", "0"])
    cfg = json.load(open(e.path(".ccvi", "gemini.json")))
    check("22 configure --model refuses a model that misses; nothing saved",
          code == 6 and "nothing saved" in out and cfg["model"] == "gemini-7-flash"
          and cfg["thinkingBudget"] == 1024, (code, out, cfg))

    # 23: --model that answers, plus other settings, saves them all
    reset([grounded()])
    code, out, _ = e.run(["configure", "--model", "gemini-9-pro", "--thinking-budget", "512",
                          "--max-sources", "5"])
    cfg = json.load(open(e.path(".ccvi", "gemini.json")))
    check("23 configure --model and settings save after a good probe",
          code == 0 and cfg["model"] == "gemini-9-pro" and cfg["thinkingBudget"] == 512
          and cfg["maxSources"] == 5 and "saved maxSources, model, thinkingBudget" in out,
          (code, out, cfg))

    # 24: settings without --model need no request; bad values are usage errors
    reset()
    code, out, _ = e.run(["configure", "--timeout", "90"])
    c2 = e.run(["configure", "--max-sources", "0"])[0]
    cfg = json.load(open(e.path(".ccvi", "gemini.json")))
    check("24 non-model settings save offline; invalid values exit 2",
          code == 0 and cfg["timeoutSeconds"] == 90 and not FAKE["requests"] and c2 == 2,
          (code, out, c2, cfg))

    # 25: --list-models lists text models, marks the configured one, skips embeddings
    reset()
    code, out, _ = e.run(["configure", "--list-models"])
    check("25 configure --list-models marks the configured model",
          code == 0 and "* gemini-9-pro" in out and "  gemini-9-flash-lite" in out
          and "embedding" not in out and not posts(), (code, out))
  finally:
    e.close()

  # 4, 17, 18, 19, 20 - no key
  e = Env(key=False)
  try:
    reset()
    code, out, _ = e.run(["search", "q"])
    check("4 search without a key exits 3 with no request",
          code == 3 and "configure" in out and not FAKE["requests"], (code, out))

    code, out, _ = e.run(["configure"])
    log = open(e.path("osascript.log")).read() if os.path.exists(e.path("osascript.log")) else ""
    pending = e.path(".ccvi", "gemini.configure.pending.json")
    check("17 configure without key launches Terminal and exits 7",
          code == 7 and "do script" in log and "configure --interactive --marker" in log
          and os.path.exists(pending) and "still waiting" in out, (code, out, log))

    marker = json.load(open(pending))["marker"]
    with open(marker, "w") as fh:
      fh.write("ok\n")
    with open(e.path("keychain.txt"), "w") as fh:
      fh.write(KEY + "\n")
    FAKE["models"] = [{"name": "models/gemini-2.5-flash",
                       "supportedGenerationMethods": ["generateContent"]}]
    reset([err("NOT_FOUND", 404), grounded()])
    code, out, _ = e.run(["configure", "--wait"])
    check("18 configure --wait completes once the marker says ok",
          code == 0 and not os.path.exists(pending) and not os.path.exists(marker)
          and "configured - model gemini-2.5-flash (was gemini-3.8-flash)" in out, (code, out))

    os.remove(e.path("keychain.txt"))
    code, out, _ = e.run(["configure"])
    check("19a second configure exits 7", code == 7, (code, out))
    time.sleep(3.2)
    code, out, _ = e.run(["configure", "--wait"])
    check("19 configure --wait past the deadline exits 8", code == 8
          and "timed out" in out and not os.path.exists(pending), (code, out))

    m = e.path("m.done")
    code, out, _ = e.run(["configure", "--interactive", "--marker", m], stdin=KEY + "\n")
    stored = open(e.path("keychain.txt")).read().strip() if os.path.exists(e.path("keychain.txt")) else ""
    check("20 --interactive stores the key and writes ok", code == 0
          and open(m).read().strip() == "ok" and stored == KEY, (code, out))
  finally:
    e.close()

  check("7 the key never appears in stdout or stderr", all(KEY not in s for s in leaks),
        [s for s in leaks if KEY in s])

  server.shutdown()
  failed = [n for n, ok in results if not ok]
  print("\n{} checks, {} failed".format(len(results), len(failed)))
  return 1 if failed else 0


if __name__ == "__main__":
  sys.exit(main())
