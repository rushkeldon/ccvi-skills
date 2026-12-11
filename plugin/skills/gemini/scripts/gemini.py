#!/usr/bin/env python3
"""
gemini.py - the /gemini skill's script: Google-grounded web search and page reading
through the Gemini API (generateContent), stdlib only, macOS only.

Usage:
  gemini.py search [--stdin] [query ...]
  gemini.py read <url> [<url> ...] [--question TEXT]      (1-5 URLs)
  gemini.py configure [--force] [--model NAME] [--thinking-budget N]
                      [--max-sources N] [--timeout N]
  gemini.py configure --list-models
  gemini.py configure --wait
  gemini.py configure --interactive --marker PATH         (runs inside Terminal only)

Exit codes (the contract with SKILL.md):
  0 ok
  2 usage error
  3 no key in the Keychain             -> run configure, retry once
  4 not macOS
  5 quota exhausted (429)              -> report, never retry
  6 upstream or network failure after retries
  7 configure still waiting            -> run configure --wait
  8 configure timed out or cancelled
  9 key rejected (400 API_KEY_INVALID, 401, 403) -> configure --force, retry once

The key lives in the macOS Keychain (service/account from ~/.ccvi/gemini.json) and is
read with `security find-generic-password -w`. It is sent only in the x-goog-api-key
header (never in the URL, so no error text can echo it) and is never printed.

Test hooks (env):
  GEMINI_API_BASE     API origin (default https://generativelanguage.googleapis.com)
  GEMINI_PLATFORM     overrides sys.platform for the macOS gate
  GEMINI_RETRY_SLEEP  seconds between 5xx retries (default 5)
  GEMINI_WAIT_CHUNK   seconds one configure call waits (default 300; Bash-safe)
  GEMINI_WAIT_TOTAL   seconds the whole key entry may take (default 600)

Probed facts (2026-11-15, free-tier key, gemini-2.5-flash): grounding chunk uris are
vertexaisearch redirects that answer HEAD with 302 + Location (the real page);
thinkingBudget 0 removes thoughtsTokenCount; one large page via url_context cost
~105k toolUsePromptTokenCount, hence the 5-URL cap; 503 UNAVAILABLE clears on retry;
429 is rate, daily cap, OR zero entitlement (gemini-3.1-pro-preview on free tier).

Probed 2026-12-11 (binventory key): on the free tier gemini-2.5-flash had dropped out of
the rate-limit table entirely (every call 429), and Grounding with Google Search is "Not
available" on the free tier for every Gemini 3+ model; only gemini-2.5-flash-lite still
grounds for free (20 RPD). On the paid tier gemini-3.8-flash grounds fine ($0.75/$3.75
per 1M tokens, 5,000 free searches a month), hence the defaults below.

configure keeps a working model: it shows the settings, probes the CONFIGURED model, and
only falls back to the candidate list when that probe misses. Changes are explicit flags.
"""

import argparse
import json
import os
import shlex
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor

DEFAULTS = {
  "keychain": {"service": "ccvi.gemini", "account": "apiKey"},
  "model": "gemini-3.8-flash",
  "maxSources": 8,
  "timeoutSeconds": 60,
  "thinkingBudget": 1024,
}

READ_MAX_URLS = 5
RATE_LIMIT_URL = "https://ai.dev/rate-limit"
SEARCH_SYSTEM = "Answer directly and concisely, at most 8 lines, no preamble. Prefer primary sources."
READ_SYSTEM = "Answer from the given pages only. Be concise, no preamble."
READ_DEFAULT_QUESTION = "Summarize what each page says, one short paragraph per page."
MODEL_EXCLUDE = ("image", "tts", "live", "audio", "embedding", "transcribe", "omni",
                 "nano-banana", "robotics", "customtools")
MODEL_PROBE_MAX = 6


class Exit(Exception):
  def __init__(self, code, lines=()):
    super().__init__(code)
    self.code = code
    self.lines = list(lines)


def ccvi_dir():
  return os.path.join(os.path.expanduser("~"), ".ccvi")


def config_path():
  return os.path.join(ccvi_dir(), "gemini.json")


def pending_path():
  return os.path.join(ccvi_dir(), "gemini.configure.pending.json")


def api_base():
  return os.environ.get("GEMINI_API_BASE", "https://generativelanguage.googleapis.com").rstrip("/")


def env_num(name, default):
  try:
    return float(os.environ.get(name, default))
  except ValueError:
    return float(default)


def write_json(path, data):
  os.makedirs(os.path.dirname(path), exist_ok=True)
  tmp = path + ".tmp"
  with open(tmp, "w", encoding="utf-8") as fh:
    json.dump(data, fh, indent=2)
    fh.write("\n")
  os.replace(tmp, path)


def load_config():
  path = config_path()
  if not os.path.exists(path):
    write_json(path, DEFAULTS)
    return json.loads(json.dumps(DEFAULTS))
  with open(path, encoding="utf-8") as fh:
    stored = json.load(fh)
  cfg = json.loads(json.dumps(DEFAULTS))
  for k, v in stored.items():
    if k == "keychain" and isinstance(v, dict):
      cfg["keychain"].update(v)
    else:
      cfg[k] = v
  return cfg


def save_settings(changes):
  path = config_path()
  with open(path, encoding="utf-8") as fh:
    stored = json.load(fh)
  stored.update(changes)
  write_json(path, stored)


def read_key(cfg):
  kc = cfg["keychain"]
  try:
    r = subprocess.run(["security", "find-generic-password", "-s", kc["service"],
                        "-a", kc["account"], "-w"], capture_output=True, text=True)
  except OSError:
    return None
  key = r.stdout.strip()
  if r.returncode != 0 or not key:
    return None
  return key


def require_key(cfg):
  key = read_key(cfg)
  if key is None:
    raise Exit(3, ["gemini: no key - run: gemini.py configure"])
  return key


def _error_fields(raw):
  try:
    err = json.loads(raw).get("error", {})
  except (ValueError, AttributeError):
    return "", raw[:200].decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)[:200]
  return err.get("status", ""), err.get("message", "")


def _is_key_rejected(code, raw):
  if code in (401, 403):
    return True
  return code == 400 and b"API_KEY_INVALID" in raw


def http_json(method, url, key, body=None, timeout=60):
  data = json.dumps(body).encode("utf-8") if body is not None else None
  headers = {"x-goog-api-key": key}
  if data is not None:
    headers["Content-Type"] = "application/json"
  req = urllib.request.Request(url, data=data, headers=headers, method=method)
  with urllib.request.urlopen(req, timeout=timeout) as resp:
    return json.load(resp)


def generate(cfg, key, body, model=None, retries=True):
  """POST generateContent. Raises Exit on every failure; returns the parsed JSON.
  With retries=False (the configure probe), 404 and 429 raise ProbeMiss instead."""
  model = model or cfg["model"]
  url = "{}/v1beta/models/{}:generateContent".format(api_base(), model)
  attempts = 3 if retries else 1
  sleep = env_num("GEMINI_RETRY_SLEEP", 5)
  last = ""
  for attempt in range(attempts):
    try:
      return http_json("POST", url, key, body, timeout=cfg["timeoutSeconds"])
    except urllib.error.HTTPError as e:
      raw = e.read() or b""
      status, message = _error_fields(raw)
      if _is_key_rejected(e.code, raw):
        raise Exit(9, ["gemini: key rejected ({}) - run: gemini.py configure --force".format(e.code)])
      if not retries and e.code in (404, 429):
        raise ProbeMiss(e.code)
      if e.code == 429:
        raise Exit(5, ["gemini: quota exhausted (429): {}".format(message),
                       "limits: {}".format(RATE_LIMIT_URL)])
      if e.code in (500, 503):
        last = "gemini: upstream {} {}: {}".format(e.code, status, message)
      else:
        raise Exit(6, ["gemini: request failed {} {}: {}".format(e.code, status, message)])
    except (urllib.error.URLError, socket.timeout, ConnectionError) as e:
      last = "gemini: network failure: {}".format(getattr(e, "reason", e))
    if attempt + 1 < attempts:
      time.sleep(sleep)
  if not retries:
    raise ProbeMiss(0)
  raise Exit(6, [last])


class ProbeMiss(Exception):
  pass


def answer_text(resp):
  cands = resp.get("candidates") or [{}]
  parts = (cands[0].get("content") or {}).get("parts") or []
  text = "".join(p.get("text", "") for p in parts).strip()
  if not text:
    return "(empty answer; finishReason {})".format(cands[0].get("finishReason", "unknown"))
  return text


class _NoRedirect(urllib.request.HTTPRedirectHandler):
  def redirect_request(self, *args, **kwargs):
    return None


def resolve_redirect(uri):
  opener = urllib.request.build_opener(_NoRedirect)
  try:
    opener.open(urllib.request.Request(uri, method="HEAD"), timeout=10)
  except urllib.error.HTTPError as e:
    if 300 <= e.code < 400 and e.headers.get("Location"):
      return e.headers["Location"]
  except Exception:
    pass
  return uri


def one_line(text, limit=100):
  text = " ".join(text.split())
  return text if len(text) <= limit else text[:limit].rstrip() + "..."


def cmd_search(args, cfg):
  query = sys.stdin.read() if args.stdin else " ".join(args.query)
  query = query.strip()
  if not query:
    raise Exit(2, ["gemini: search needs a query"])
  key = require_key(cfg)
  body = {
    "systemInstruction": {"parts": [{"text": SEARCH_SYSTEM}]},
    "contents": [{"parts": [{"text": query}]}],
    "tools": [{"google_search": {}}],
    "generationConfig": {"thinkingConfig": {"thinkingBudget": cfg["thinkingBudget"]}},
  }
  resp = generate(cfg, key, body)
  cand = (resp.get("candidates") or [{}])[0]
  gm = cand.get("groundingMetadata") or {}
  chunks = (gm.get("groundingChunks") or [])[:int(cfg["maxSources"])]
  supports = gm.get("groundingSupports") or []

  out = ["model: {}".format(cfg["model"])]
  queries = gm.get("webSearchQueries") or []
  if queries:
    out.append("queries: " + " | ".join(queries))
  out.append("")
  out.append(answer_text(resp))
  out.append("")
  if not chunks:
    out.append("sources: none (answer not grounded)")
  else:
    uris = [(c.get("web") or {}).get("uri", "") for c in chunks]
    with ThreadPoolExecutor(max_workers=8) as pool:
      resolved = list(pool.map(lambda u: resolve_redirect(u) if u else u, uris))
    out.append("sources:")
    for i, chunk in enumerate(chunks):
      web = chunk.get("web") or {}
      out.append("{}. {} - {}".format(i + 1, web.get("title", ""), resolved[i]))
      # Longest supporting segment, not the first: Gemini segments split on the dots
      # inside version numbers, so the first one can start at "0, codenamed ...".
      texts = [(s.get("segment") or {}).get("text", "") for s in supports
               if i in (s.get("groundingChunkIndices") or [])]
      note = one_line(max(texts, key=len)) if texts else ""
      if note:
        out.append("   " + note)
  print("\n".join(out))
  return 0


def cmd_read(args, cfg):
  urls = args.urls
  if not urls or len(urls) > READ_MAX_URLS:
    raise Exit(2, ["gemini: read takes 1-{} URLs".format(READ_MAX_URLS)])
  for u in urls:
    if not (u.startswith("http://") or u.startswith("https://")):
      raise Exit(2, ["gemini: not an http(s) URL: {}".format(u)])
  key = require_key(cfg)
  question = args.question or READ_DEFAULT_QUESTION
  # READ_SYSTEM rides in the user text, NOT systemInstruction: probed 2026-11-15,
  # url_context + systemInstruction on gemini-2.5-flash returned STOP with zero parts.
  body = {
    "contents": [{"parts": [{"text": READ_SYSTEM + "\n\n" + question + "\n\n" + "\n".join(urls)}]}],
    "tools": [{"url_context": {}}],
    "generationConfig": {"thinkingConfig": {"thinkingBudget": cfg["thinkingBudget"]}},
  }
  resp = generate(cfg, key, body)
  cand = (resp.get("candidates") or [{}])[0]
  meta = (cand.get("urlContextMetadata") or {}).get("urlMetadata") or []
  seen = {}
  for m in meta:
    u = m.get("retrievedUrl", "")
    if u and u not in seen:
      st = m.get("urlRetrievalStatus", "")
      st = st.replace("URL_RETRIEVAL_STATUS_", "").lower()
      seen[u] = "ok" if st == "success" else st
  out = ["model: {}".format(cfg["model"]), "", answer_text(resp), "", "pages:"]
  for u, st in seen.items():
    out.append("- {} - {}".format(u, st))
  for u in urls:
    if u not in seen:
      out.append("- {} - not retrieved".format(u))
  print("\n".join(out))
  return 0


def applescript_quote(s):
  return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def configure_wait():
  path = pending_path()
  if not os.path.exists(path):
    raise Exit(2, ["gemini: no key entry is pending - run: gemini.py configure"])
  with open(path, encoding="utf-8") as fh:
    pending = json.load(fh)
  marker, deadline = pending["marker"], float(pending["deadline"])
  chunk_end = min(deadline, time.time() + env_num("GEMINI_WAIT_CHUNK", 300))

  def cleanup():
    for p in (marker, path):
      try:
        os.remove(p)
      except OSError:
        pass

  while True:
    if os.path.exists(marker):
      with open(marker, encoding="utf-8") as fh:
        state = fh.read().strip()
      cleanup()
      if state == "ok":
        return
      raise Exit(8, ["gemini: key entry cancelled"])
    now = time.time()
    if now >= deadline:
      cleanup()
      raise Exit(8, ["gemini: timed out waiting for the key (10 minutes)"])
    if now >= chunk_end:
      raise Exit(7, ["gemini: still waiting - run: gemini.py configure --wait"])
    time.sleep(min(2, max(0.05, chunk_end - now)))


PROBE_BODY = {"contents": [{"parts": [{"text": "Reply with the single word: ok"}]}],
              "tools": [{"google_search": {}}]}


def list_models(cfg, key):
  try:
    listing = http_json("GET", "{}/v1beta/models?pageSize=1000".format(api_base()), key,
                        timeout=cfg["timeoutSeconds"])
  except urllib.error.HTTPError as e:
    raw = e.read() or b""
    if _is_key_rejected(e.code, raw):
      raise Exit(9, ["gemini: key rejected ({}) - run: gemini.py configure --force".format(e.code)])
    status, message = _error_fields(raw)
    raise Exit(6, ["gemini: model list failed {} {}: {}".format(e.code, status, message)])
  except (urllib.error.URLError, socket.timeout, ConnectionError) as e:
    raise Exit(6, ["gemini: network failure: {}".format(getattr(e, "reason", e))])
  names = []
  for m in listing.get("models") or []:
    name = m.get("name", "")
    if name.startswith("models/"):
      name = name[len("models/"):]
    if "generateContent" not in (m.get("supportedGenerationMethods") or []):
      continue
    if not name.startswith("gemini") or any(x in name for x in MODEL_EXCLUDE):
      continue
    names.append(name)
  return sorted(set(names), reverse=True)


def probe(cfg, key, name):
  """One grounded call. Returns None on success, else a short reason."""
  try:
    generate(cfg, key, PROBE_BODY, model=name, retries=False)
  except ProbeMiss as e:
    return {404: "404 not found", 429: "429 no quota on this tier"}.get(e.args[0], "no answer")
  except Exit as e:
    if e.code == 9:
      raise
    return "failed: " + " ".join(e.lines)[:120]
  return None


def print_settings(cfg, key_present):
  kc = cfg["keychain"]
  print("gemini: settings ({})".format(config_path()))
  print("  model           {}".format(cfg["model"]))
  print("  thinkingBudget  {}".format(cfg["thinkingBudget"]))
  print("  maxSources      {}".format(cfg["maxSources"]))
  print("  timeoutSeconds  {}".format(cfg["timeoutSeconds"]))
  print("  keychain        {} / {} ({})".format(kc["service"], kc["account"],
                                               "key present" if key_present else "no key"))


def check_and_heal(cfg):
  """Show the settings, probe the configured model, and keep it if it answers. Only a
  miss triggers the fallback: grounded flash candidates first, then flash-lite."""
  key = require_key(cfg)
  print_settings(cfg, True)
  current = cfg["model"]
  why = probe(cfg, key, current)
  if why is None:
    print("gemini: {} answers a grounded call - no change".format(current))
    return 0
  print("gemini: {} did not answer ({}); looking for a replacement".format(current, why))
  names = [n for n in list_models(cfg, key) if "flash" in n and n != current]
  ordered = [n for n in names if "lite" not in n] + [n for n in names if "lite" in n]
  for name in ordered[:MODEL_PROBE_MAX]:
    if probe(cfg, key, name) is None:
      save_settings({"model": name})
      print("gemini: configured - model {} (was {})".format(name, current))
      return 0
  raise Exit(6, ["gemini: no grounded flash model available on this key's tier",
                 "limits: {}".format(RATE_LIMIT_URL)])


def apply_changes(args, cfg):
  changes = {}
  for flag, field in (("thinking_budget", "thinkingBudget"), ("max_sources", "maxSources"),
                      ("timeout", "timeoutSeconds")):
    v = getattr(args, flag)
    if v is not None:
      if v < 0 or (field != "thinkingBudget" and v == 0):
        raise Exit(2, ["gemini: --{} must be {}".format(flag.replace("_", "-"),
                       "0 or more" if field == "thinkingBudget" else "1 or more")])
      changes[field] = v
  if args.model:
    key = require_key(cfg)
    why = probe(cfg, key, args.model)
    if why is not None:
      raise Exit(6, ["gemini: {} did not answer a grounded call ({}); nothing saved".format(
        args.model, why)])
    changes["model"] = args.model
  save_settings(changes)
  cfg.update(changes)
  print_settings(cfg, read_key(cfg) is not None)
  print("gemini: saved {}".format(", ".join(sorted(changes))))
  return 0


def cmd_list_models(cfg):
  key = require_key(cfg)
  print("gemini: live text models on this key (configured one marked *)")
  for name in list_models(cfg, key):
    print("{} {}".format("*" if name == cfg["model"] else " ", name))
  return 0


def configure_interactive(args, cfg):
  kc = cfg["keychain"]
  print("Paste your Gemini API key (from aistudio.google.com/apikey) at the prompt.")
  print("It is asked for twice and nothing echoes while you type.")
  state = "cancelled"
  try:
    r = subprocess.run(["security", "add-generic-password", "-U", "-s", kc["service"],
                        "-a", kc["account"], "-w"])
    if r.returncode == 0:
      state = "ok"
  except KeyboardInterrupt:
    pass
  with open(args.marker, "w", encoding="utf-8") as fh:
    fh.write(state + "\n")
  print("Done - you can close this window." if state == "ok" else "Key entry cancelled.")
  return 0 if state == "ok" else 8


def cmd_configure(args, cfg):
  if args.interactive:
    if not args.marker:
      raise Exit(2, ["gemini: --interactive needs --marker"])
    return configure_interactive(args, cfg)
  if args.list_models:
    return cmd_list_models(cfg)
  if any(v is not None for v in (args.model, args.thinking_budget, args.max_sources,
                                 args.timeout)):
    return apply_changes(args, cfg)
  if args.wait:
    configure_wait()
    return check_and_heal(cfg)
  if read_key(cfg) is not None and not args.force:
    return check_and_heal(cfg)
  token = uuid.uuid4().hex[:8]
  marker = os.path.join(ccvi_dir(), "gemini.configure.{}.done".format(token))
  write_json(pending_path(), {"marker": marker,
                              "deadline": time.time() + env_num("GEMINI_WAIT_TOTAL", 600)})
  cmd = "{} {} configure --interactive --marker {}; exit".format(
    shlex.quote(sys.executable), shlex.quote(os.path.abspath(__file__)), shlex.quote(marker))
  subprocess.run(["osascript", "-e", 'tell application "Terminal" to activate',
                  "-e", 'tell application "Terminal" to do script {}'.format(applescript_quote(cmd))],
                 check=False, capture_output=True)
  print("gemini: a Terminal window is asking for the Gemini API key "
        "(from aistudio.google.com/apikey); waiting up to 10 minutes", flush=True)
  configure_wait()
  return check_and_heal(cfg)


def build_parser():
  ap = argparse.ArgumentParser(prog="gemini.py")
  sub = ap.add_subparsers(dest="verb")
  sub.required = True
  s = sub.add_parser("search")
  s.add_argument("--stdin", action="store_true")
  s.add_argument("query", nargs="*")
  r = sub.add_parser("read")
  r.add_argument("urls", nargs="*")
  r.add_argument("--question")
  c = sub.add_parser("configure")
  c.add_argument("--force", action="store_true")
  c.add_argument("--wait", action="store_true")
  c.add_argument("--interactive", action="store_true")
  c.add_argument("--marker")
  c.add_argument("--model")
  c.add_argument("--thinking-budget", type=int)
  c.add_argument("--max-sources", type=int)
  c.add_argument("--timeout", type=int)
  c.add_argument("--list-models", action="store_true")
  return ap


def main(argv=None):
  args = build_parser().parse_args(argv)
  platform = os.environ.get("GEMINI_PLATFORM", sys.platform)
  if platform != "darwin":
    print("gemini: macOS only for now")
    return 4
  try:
    cfg = load_config()
    handler = {"search": cmd_search, "read": cmd_read, "configure": cmd_configure}[args.verb]
    return handler(args, cfg)
  except Exit as e:
    for line in e.lines:
      print(line)
    return e.code


if __name__ == "__main__":
  sys.exit(main())
