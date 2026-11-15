---
name: Gemini skill - grounded web search for Bedrock sessions
version: "1.0"
overview: "Add a `gemini` skill to the ccvi-skills suite: one stdlib Python script calling the Gemini API directly, with verbs search, read, and configure, the API key held only in the macOS Keychain. Restores web search to CCVI sessions running on Bedrock, where WebSearch does not exist."
todos:
  - id: spike-terminal-prompt
    content: "Spike: confirm `security add-generic-password ... -w` prompts inside a Terminal window opened by osascript `do script`; record the outcome in the plan's Spike results"
    status: completed
  - id: script-core
    content: "Write plugin/skills/gemini/scripts/gemini.py: config load/seed, keychain read, generateContent call with 503 retry, exit-code map, macOS gate"
    status: completed
  - id: script-search
    content: "Implement `gemini.py search`: google_search tool, thinkingBudget from config, redirect resolution, compact answer+sources output"
    status: completed
  - id: script-read
    content: "Implement `gemini.py read`: url_context tool over 1-5 URLs with an optional question, answer plus per-URL retrieval status"
    status: completed
  - id: script-configure
    content: "Implement `gemini.py configure [--force]` and `configure --wait`: Terminal key entry via osascript, done-marker wait in 300 s chunks up to a 600 s deadline, live model probe, gemini.json write"
    status: completed
  - id: skill-md
    content: "Write plugin/skills/gemini/SKILL.md: frontmatter + verbs block, librarian doctrine, self-heal procedure, exit-code table, help output with `/gemini · v0.0.0` stamp"
    status: completed
  - id: tests
    content: "Write test/test_gemini.py: real script as subprocess, fake HOME, fake `security` and `osascript` on PATH, local fake Gemini server via GEMINI_API_BASE"
    status: completed
  - id: suite-plumbing
    content: "Wire the suite: STAMPS and MANIFEST_SKILLS in build.py, README intro + table row + skill-name list, marketplace.json descriptions, repo CLAUDE.md layout"
    status: completed
  - id: global-claude-md
    content: "Add a `## Web search` section to ~/.claude/CLAUDE.md pointing Bedrock sessions at /gemini search"
    status: completed
  - id: bbpi
    content: "Run BBPI: bump plugin.json 0.0.46 -> 0.0.47, build, --check, all test harnesses, commit, push, install, then one live search through the installed copy"
    status: completed
isProject: false
---

# Gemini skill - grounded web search for Bedrock sessions

## Problem / Context

CCVI now runs on the Disney Bedrock account during work hours. Bedrock has no
**WebSearch** (it is a server-side tool inside Anthropic's own API), and AIX
provisions no substitute. An MCP server would put its tool schemas into context on
every turn, while a skill costs nothing until it is invoked. So the suite gains a
`gemini` skill: Gemini's Google-grounded answers, called over plain HTTPS from one
Python script whose output we control.

The brainstorm and its probes live in
[skill_gemini_early_thoughts.md](skill_gemini_early_thoughts.md). This plan supersedes
it wherever the two differ. The differences are listed under Conventions.

## Approach

One skill, `gemini`, with three verbs: `search {query}`, `read {urls} [question]`, and
`configure [force]`. One file, `plugin/skills/gemini/scripts/gemini.py`, stdlib only
(`urllib`, `json`, `subprocess`), does all of it. It calls
`POST {base}/v1beta/models/{model}:generateContent` and sends the key in the
`x-goog-api-key` header, never in the URL, so no error text can ever echo the key.
Each verb is a thin front on one `generate(body)` function. The verbs differ only in
the `tools` entry (`google_search` or `url_context`) and in how the response is printed.

The key lives in the macOS Keychain (service `ccvi.gemini`, account `apiKey`) and is
read inside the script with `security find-generic-password -w`. It never appears in
argv, stdout, stderr, or the transcript. Everything that is not secret lives in
`~/.ccvi/gemini.json`. When `search` or `read` finds no key, or a rejected key, it exits
with a distinct code. The SKILL.md then tells the agent to run `configure`, which opens
a Terminal for key entry, waits for it, and lets the original verb complete in the same
turn.

Gemini is a librarian sent on errands. The agent writes the brief, Gemini answers, and
the agent reports back in its own words. The user never meets Gemini, and an answer
counts as documentation-tier evidence: trust it, with no confidence scoring. The
existing probe-over-promises rule covers anything load-bearing.

## Conventions & assumptions

- **Indentation: 2 spaces**, matching the repo's Python (`build.py`, `modes.py`).
  Python 3.9+ syntax only, so no `match` statements and no `X | Y` type unions.
- **Mac-only.** When `sys.platform != "darwin"` (or env `GEMINI_PLATFORM` is set to
  anything other than `darwin`, which is the test hook), every verb prints
  `gemini: macOS only for now` and exits 4. This is the same posture as `/aio html toast`.
- **Changes from the brainstorm doc (decided 2026-11-15):**
  - **No `pro` param in v1, and no `modelPro` config key.** Probed 2026-11-15:
    `gemini-2.5-pro` returns 404 ("no longer available to new users") and
    `gemini-3.1-pro-preview` returns 429 (zero quota on the free tier). It comes back
    when billing exists.
  - **v1 verbs are `search`, `read`, and `configure`.** `watch`, `listen`, `research`,
    `image`, `digest`, and `maps` are out of scope.
  - **The self-heal wait is 10 minutes (600 s)**, split into Bash-safe chunks (see
    `configure`).
  - **There is no "searches left today" counter.** The limit page needs a signed-in
    browser. A 429 is reported plainly with the link instead.
- **Probed facts this plan builds on (2026-11-15, free-tier key, `gemini-2.5-flash`):**
  - `google_search` grounding works: 2.8 s, with chunks at
    `candidates[0].groundingMetadata.groundingChunks[].web.{title,uri}`.
  - `thinkingConfig.thinkingBudget: 0` is accepted and removes `thoughtsTokenCount`
    entirely.
  - Each chunk `uri` is a `vertexaisearch.cloud.google.com` redirect. A HEAD request
    with redirects disabled returns **302** with the real page in `Location`. Probed:
    `nodejs.org/en/blog/release/v26.13.0`.
  - `url_context` works. `candidates[0].urlContextMetadata.urlMetadata[]` carries
    `{retrievedUrl, urlRetrievalStatus}`, and success is
    `URL_RETRIEVAL_STATUS_SUCCESS`. Entries can repeat, so dedupe by `retrievedUrl`.
    **One large page cost 104,873 `toolUsePromptTokenCount`**, so `read` caps input at
    5 URLs.
  - 503 `UNAVAILABLE` happens and clears on retry. 429 `RESOURCE_EXHAUSTED` means a
    rate limit, the daily cap, or zero entitlement. Never retry it.
- **Assumption: `security add-generic-password -U -s S -a A -w` prompts for the
  password when `-w` is the last argument and has no value.** It prompted in a
  hand-opened terminal on 2026-11-12. Spike `spike-terminal-prompt` confirms it inside
  an osascript-opened window. If the spike fails, `configure` changes as described in
  its branch.
- **Exit codes** are the contract between the script and SKILL.md. The SKILL.md table
  must list exactly these:

  | code | meaning | the agent's next move |
  |---|---|---|
  | 0 | ok | relay in its own words |
  | 2 | usage error | fix the invocation |
  | 3 | no key in Keychain | run `configure`, then retry the verb once |
  | 4 | not macOS | say the skill is macOS-only; stop |
  | 5 | quota (429) | report the message and the rate-limit link; never retry |
  | 6 | upstream or network failure after retries | report it; may retry later in the session |
  | 7 | configure still waiting | run `configure --wait` |
  | 8 | configure timed out or the key never arrived | say so; stop |
  | 9 | key rejected (400 `API_KEY_INVALID`, 401, or 403) | run `configure --force`, then retry once |

- **Every stdout line the script prints is safe for the transcript.** Error lines print
  Google's `error.status` and `error.message`, never request headers.

## The steps

### 1. Spike: Terminal key prompt (`spike-terminal-prompt`)

Run this **with Keldon watching**: it opens a Terminal window and waits for a typed
throwaway value. Use the Bash tool with a 300000 ms timeout:

```bash
osascript -e 'tell application "Terminal" to activate' \
  -e 'tell application "Terminal" to do script "security add-generic-password -U -s ccvi.gemini.spike -a probe -w && touch /tmp/ccvi_gemini_spike.done; exit"'
for i in $(seq 1 120); do [ -f /tmp/ccvi_gemini_spike.done ] && break; sleep 2; done
security find-generic-password -s ccvi.gemini.spike -a probe >/dev/null 2>&1 && echo STORED || echo MISSING
security delete-generic-password -s ccvi.gemini.spike -a probe >/dev/null 2>&1; rm -f /tmp/ccvi_gemini_spike.done
```

Before running it, tell Keldon in one line: "A Terminal window will ask for a password
twice. Type anything (it's a throwaway entry that gets deleted right after)."

- **STORED:** the assumption holds, and `configure` uses `do script` exactly as in step 5.
- **MISSING after Keldon typed a value:** switch the interactive path to the script
  reading the key itself with `getpass.getpass()` and storing it with
  `security add-generic-password -U -s S -a A -w <value>` run from inside the
  interactive process. This briefly puts the key in that process's own argv, which is
  acceptable for a local one-shot. Note the switch under Spike results.
- **MISSING because nobody typed** (the window timed out): record "unverified", go on
  with the step-5 design, and flag it in the final report.

Record the outcome by appending a `## Spike results` section at the end of this plan.
DONE-WHEN: that section exists and names one of the three branches.

### 2. Script core (`script-core`)

Create `plugin/skills/gemini/scripts/gemini.py` with a shebang of
`#!/usr/bin/env python3` and a module docstring giving usage and the exit-code table.

- **Paths and env hooks** (the test hooks are documented in the docstring):
  - config path `~/.ccvi/gemini.json` (from `os.path.expanduser`, so a fake `HOME` works)
  - `GEMINI_API_BASE`, default `https://generativelanguage.googleapis.com`
  - `GEMINI_PLATFORM`, which overrides `sys.platform` for the macOS gate
  - `GEMINI_RETRY_SLEEP` (seconds, default `5`), so tests do not sleep
  - `GEMINI_WAIT_CHUNK` (seconds, default `300`) and `GEMINI_WAIT_TOTAL` (seconds,
    default `600`), so tests do not wait
- **`load_config()`**: if the file is missing, create `~/.ccvi/` and write these
  defaults (2-space JSON plus a newline), then return them:

  ```json
  {
    "keychain": { "service": "ccvi.gemini", "account": "apiKey" },
    "model": "gemini-2.5-flash",
    "maxSources": 8,
    "timeoutSeconds": 60,
    "thinkingBudget": 0
  }
  ```

  If the file exists, merge it over the defaults so missing keys get default values.
  Unknown keys are preserved, and the file is never rewritten except by `configure`.
- **`read_key(cfg)`**: run `security find-generic-password -s S -a A -w` with
  `capture_output=True`. A non-zero exit or empty stdout returns `None`. The value is
  never logged.
- **`generate(cfg, key, body)`**: POST JSON to
  `{base}/v1beta/models/{cfg.model}:generateContent` with headers `Content-Type:
  application/json` and `x-goog-api-key`, using `timeout=cfg.timeoutSeconds`.
  - Retry 3 attempts total, `GEMINI_RETRY_SLEEP` seconds apart, on HTTP 500 or 503 and
    on `urllib.error.URLError` or a socket timeout. Then exit 6 with `gemini: upstream
    <code> <status>: <message>`.
  - On HTTP 429, print `gemini: quota exhausted (429): <message>` and
    `limits: https://ai.dev/rate-limit`, then exit 5.
  - On 400 with `API_KEY_INVALID` in the body, or on 401 or 403, print `gemini: key
    rejected (<code>)` and exit 9.
  - Any other 4xx prints `gemini: request failed <code> <status>: <message>` and exits 6.
- **`main()`**: argparse with subcommands `search`, `read`, and `configure`. Apply the
  macOS gate first (exit 4). A bad invocation exits 2, which is argparse's default.

DONE-WHEN: `python3 plugin/skills/gemini/scripts/gemini.py` with no args exits 2, and
`GEMINI_PLATFORM=linux python3 .../gemini.py search x` prints the macOS-only line and
exits 4.

### 3. `search` (`script-search`)

`gemini.py search [--stdin] [query ...]`: the query is the joined positional args, or
the whole of stdin when `--stdin` is passed. An empty query exits 2.

- **Key:** if `read_key` returns `None`, print `gemini: no key - run: gemini.py
  configure` and exit 3.
- **Body:**

  ```python
  {"systemInstruction": {"parts": [{"text": "Answer directly and concisely, at most 8 lines, no preamble. Prefer primary sources."}]},
   "contents": [{"parts": [{"text": query}]}],
   "tools": [{"google_search": {}}],
   "generationConfig": {"thinkingConfig": {"thinkingBudget": cfg["thinkingBudget"]}}}
  ```

- **Sources:** take the first `cfg.maxSources` chunks. Resolve each `web.uri` with one
  HEAD request through an opener whose redirect handler returns `None`, using a 10 s
  timeout. A 3xx with `Location` gives the real URL. Anything else (an error, no
  `Location`, or a 2xx) keeps the original uri. Resolve in parallel with a
  `ThreadPoolExecutor(max_workers=8)`.
- **Per-source note:** the `segment.text` of the first `groundingSupports[]` entry
  whose `groundingChunkIndices` contains that chunk's index, collapsed to one line and
  cut to 100 chars with `...` appended. If there is none, the note is empty.
- **Output** (stdout, nothing else):

  ```text
  model: gemini-2.5-flash
  queries: <webSearchQueries joined with " | ">   (line omitted when absent)

  <answer text: all parts[].text concatenated, stripped>

  sources:
  1. <title> - <resolved url>
     <note>                                          (line omitted when empty)
  ```

  Drop `searchEntryPoint`. When there are no chunks, print `sources: none (answer not
  grounded)`.

DONE-WHEN: the test cases in step 7 for search pass. A live `python3 .../gemini.py
search "latest Node.js LTS version"` on this machine prints an answer and at least one
source URL that does not contain `vertexaisearch`.

### 4. `read` (`script-read`)

`gemini.py read <url> [<url> ...] [--question TEXT]`. URLs must start with `http://` or
`https://`. More than 5 URLs, or none, exits 2 with a line naming the cap.

- **Body:** like search, but with `"tools": [{"url_context": {}}]`. The user text is
  `question` (or the default `Summarize what each page says, one short paragraph per
  page.`), followed by a blank line and the URLs one per line. The system instruction
  is `Answer from the given pages only. Be concise, no preamble.`
- **Output:**

  ```text
  model: gemini-2.5-flash

  <answer text>

  pages:
  - <retrievedUrl> - ok | <status with the URL_RETRIEVAL_STATUS_ prefix removed, lowercased>
  ```

  Dedupe `urlMetadata` by `retrievedUrl`. Any input URL missing from the metadata is
  listed as `- <url> - not retrieved`.

DONE-WHEN: the test cases in step 7 for read pass. A live `read
https://docs.python.org/3/whatsnew/3.14.html --question "headline features?"` prints an
answer and `- https://docs.python.org/3/whatsnew/3.14.html - ok`.

### 5. `configure` (`script-configure`)

Three entry forms on one subcommand:

- **`configure [--force]`** (what the agent runs):
  1. `load_config()`, which seeds the file if absent.
  2. If a key exists and `--force` is not given, skip to the **model probe**.
  3. Otherwise, start the interactive key entry. Make a token (`uuid4().hex[:8]`) and a
     marker path `~/.ccvi/gemini.configure.<token>.done`. Write
     `~/.ccvi/gemini.configure.pending.json` holding `{"marker": path, "deadline":
     now + GEMINI_WAIT_TOTAL}`. Launch:

     ```python
     cmd = f"{shlex.quote(sys.executable)} {shlex.quote(__file__)} configure --interactive --marker {shlex.quote(marker)}; exit"
     subprocess.run(["osascript", "-e", 'tell application "Terminal" to activate',
                     "-e", f'tell application "Terminal" to do script {applescript_quote(cmd)}'], check=False)
     ```

     `applescript_quote` wraps the string in `"` and escapes `\` and `"`. Print
     `gemini: a Terminal window is asking for the Gemini API key (from aistudio.google.com/apikey); waiting up to 10 minutes`,
     then **wait** (below).
- **`configure --wait`**: read the pending file. If it is missing, exit 2. Otherwise
  **wait**.
- **wait**: poll for the marker every 2 s until `min(deadline, now + GEMINI_WAIT_CHUNK)`.
  - The marker exists and holds `ok`: delete the marker and the pending file, then run
    the **model probe**.
  - The marker holds `cancelled`: clean up and exit 8 with `gemini: key entry
    cancelled`.
  - The deadline has passed: clean up and exit 8 with `gemini: timed out waiting for
    the key (10 minutes)`.
  - Only the chunk has elapsed: print `gemini: still waiting - run: gemini.py configure
    --wait` and exit 7.
- **`configure --interactive --marker PATH`** (runs inside the Terminal; never
  documented as an agent entry point):
  - Print a two-line explanation: paste the AI Studio key at the prompt, and it is
    typed twice with no echo.
  - Run `security add-generic-password -U -s S -a A -w` with **no value**, inheriting
    the terminal, so `security` prompts by itself.
  - On exit 0, write `ok` to the marker. Otherwise, or on `KeyboardInterrupt`, write
    `cancelled`.
  - (Spike branch "MISSING": replace the `security` prompt with `getpass` twice,
    compare the two entries, and pass the value via `-w <value>`.)
- **model probe**:
  - Read the key. If absent, exit 3.
  - `GET {base}/v1beta/models?pageSize=1000` with the key header. Candidates are the
    names (with the `models/` prefix removed) whose `supportedGenerationMethods`
    contains `generateContent`, whose name contains `flash`, and whose name contains
    none of `lite`, `image`, `tts`, `live`, `audio`, or `embedding`.
  - Order them with the current `cfg.model` first, then the rest by name descending.
  - Probe at most 6, stopping at the first success. A probe is one `generate` call with
    the `google_search` tool and the text `Reply with the single word: ok`, made with
    retries **off** and the 429 and 404 results **caught** (a 429 or 404 means "next
    candidate", not an exit).
  - On a success, write `cfg.model = <winner>` back to `gemini.json` and print
    `gemini: configured - model <winner>`, then exit 0.
  - If every candidate fails, print `gemini: no grounded flash model available on this
    key's tier` and exit 6.
  - A 401, 403, or `API_KEY_INVALID` during the probe still exits 9.

DONE-WHEN: the configure cases in step 7 pass. On this machine, `python3 .../gemini.py
configure` (the key is already present) prints `configured - model gemini-2.5-flash`
and exits 0 **without opening a Terminal**.

### 6. SKILL.md (`skill-md`)

Create `plugin/skills/gemini/SKILL.md`, modelled on
[autoprompt's SKILL.md](../plugin/skills/autoprompt/SKILL.md).

**Frontmatter:**

```yaml
---
name: gemini
description: search•read•configure - Google-grounded web search and web-page reading through the Gemini API, via /gemini [verb]. Use whenever you need to search the web, look something up online, check a current fact, version, or release, or read a web page - WebSearch is unavailable on Bedrock-hosted sessions, and this skill replaces it. macOS only; the API key lives in the Keychain.
argument-hint: "[verb] {query | urls} [question] [force]"
allowed-tools: Bash(python3:*)
verbs:
  search:    { order: 1, params: [ { name: query, type: string, required: true } ] }
  read:      { order: 2, params: [ { name: urls,     type: string, required: true },
                                   { name: question, type: string, required: false } ] }
  configure: { order: 3, params: [ { name: force, type: boolean, required: false, default: false } ] }
---
```

Keep autoprompt's comment block above `verbs:`.

**Body sections, in order:**

1. **What it is.** Two paragraphs. It replaces WebSearch on Bedrock. Gemini is a
   librarian sent on errands: you write the brief with the jargon and the shape of a
   good answer, then relay the result in your own words. The user never meets Gemini.
   Treat answers as documentation-tier evidence, with no confidence theater. The
   probe-over-promises rule still applies to anything load-bearing.
2. **Invocation.** A table of `/gemini search {query}`, `/gemini read {urls}
   [question]`, and `/gemini configure [force]`. The literal strings `/gemini search`,
   `/gemini read`, and `/gemini configure` must appear (the `build.py --check` drift
   tripwire looks for them).
3. **Run the script.** The exact commands, with `{SKILL_DIR}` substituted from "Base
   directory for this skill":
   - `python3 "{SKILL_DIR}/scripts/gemini.py" search --stdin <<'EOF' ... EOF`. Use the
     heredoc form so quotes in the query never break the shell.
   - `python3 "{SKILL_DIR}/scripts/gemini.py" read <url>... --question "..."`
   - `python3 "{SKILL_DIR}/scripts/gemini.py" configure [--force]`
   - Run every `configure` and `configure --wait` call with a Bash `timeout` of
     **400000** ms.
4. **Writing the brief.** Name the thing precisely (product, version, platform), say
   what a wrong answer looks like, and ask for the shape you need. Show one bad brief
   and one good brief.
5. **Context discipline.** Search output is about ten lines, by design. To read a
   source, use `/gemini read`, WebFetch, or `curl`, never a second broad search.
   `read` takes at most 5 URLs, and one large page can cost about 100k free-tier
   tokens, so read the 1-2 pages that matter.
6. **Exit codes and self-healing.** The table from Conventions, verbatim, plus the
   procedure:
   - Exit 3: run `configure`. While it exits 7, run `configure --wait`. Once it exits 0,
     retry the original verb **once** in the same turn.
   - Exit 9: the same, but start with `configure --force`.
   - Exit 8: tell the user the key entry did not finish, and stop.
   - Exit 5: report it and stop. Never loop.
   - Before the first `configure` that will open a Terminal, tell the user in one line
     that a Terminal window is about to ask for their Gemini API key.
7. **Config.** The `~/.ccvi/gemini.json` keys and what each one does. `configure`
   rewrites `model` after probing live. The key itself is never in the file.
8. **What this skill does not do.** No Pro tier (free-tier probe, 2026-11-15), no video,
   audio, image, or deep-research verbs yet, and never prints the key.
9. **Help output.** A `text` fence whose first line is `/gemini · v0.0.46 - grounded web
   search and page reading via the Gemini API:`, then one line per verb in signature
   form. `build.py` restamps the version.

Tag every code fence (`bash`, `text`, `yaml`). Use no em dashes in new prose.

DONE-WHEN: the file exists, its frontmatter parses as YAML, and the three
`/gemini <verb>` strings and the exit-code table are present.

### 7. Tests (`tests`)

Create `test/test_gemini.py` in the same shape as
[test_autoprompt.py](../test/test_autoprompt.py): a `check(name, cond, detail)` helper,
`main()` returning an exit code, and a summary line.

- **Fixtures** (per case, in `tempfile.mkdtemp()`):
  - Fake `HOME`.
  - A `bin/` dir prepended to `PATH` holding:
    - `security`: a shell script backed by `$HOME/keychain.txt`. `find-generic-password
      ... -w` prints the file's contents (exit 44 when the file is absent, as the real
      tool does). `add-generic-password` with a trailing `-w` and no value reads one
      line from stdin into the file.
    - `osascript`: appends its argv to `$HOME/osascript.log` and exits 0.
  - Env: `GEMINI_API_BASE=http://127.0.0.1:<port>`, `GEMINI_RETRY_SLEEP=0`,
    `GEMINI_WAIT_CHUNK=1`, and `GEMINI_WAIT_TOTAL=3`.
- **Fake Gemini server:** `http.server` on a thread. It records each request's path,
  headers, and JSON body. A per-test queue of responses (status plus JSON) is served
  for `:generateContent`. `GET /v1beta/models` returns a fixture list. `HEAD
  /redirect/<n>` returns 302 with `Location: https://real.example/<n>`, and grounding
  chunks in the fixtures use `http://127.0.0.1:<port>/redirect/<n>` uris.
- **Cases (each is one `check`):**
  1. With no args, the script exits 2.
  2. `GEMINI_PLATFORM=linux` gives exit 4 and the macOS-only line.
  3. With the config absent, `search` writes the default `gemini.json`.
  4. `search` with no key exits 3 and makes no HTTP request.
  5. `search` happy path: exit 0, and the output has the `model:` line, the `queries:`
     line, the answer, `sources:`, a `real.example` URL, and a note line.
  6. The request carried the `x-goog-api-key` header, the URL has no `key=`, and the
     body has `google_search` and `thinkingBudget` 0.
  7. **The key string never appears in stdout or stderr** in cases 5, 10, and 11.
  8. A grounded answer with no chunks prints `sources: none (answer not grounded)`.
  9. `search --stdin` reads the query from stdin, including a query containing `'` and
     `"`.
  10. A 503, a 503, then a 200 gives exit 0 after three requests.
  11. Three 503s give exit 6.
  12. A 429 gives exit 5, the rate-limit link, and exactly one request.
  13. A 400 with `API_KEY_INVALID` gives exit 9.
  14. `read` with 6 URLs exits 2. `read` with no URLs exits 2. `read ftp://x` exits 2.
  15. `read` happy path: the body has `url_context`, and the `pages:` list is deduped
      and lists a missing URL as `not retrieved`.
  16. `configure` with a key present: no `osascript` call, and the model probe skips a
      429 candidate and a 404 candidate, then writes the winner to `gemini.json`.
  17. `configure` with no key: `osascript.log` has a `do script` line containing
      `configure --interactive --marker`, and the call exits 7 (still waiting) once the
      1 s chunk ends.
  18. Then the test writes `ok` to the marker named in the pending file and adds a key
      to `keychain.txt`. `configure --wait` exits 0, and the pending file is gone.
  19. `configure --wait` past the deadline (sleep 3 s, no marker) exits 8.
  20. `configure --interactive --marker M` with the fake `security` fed a key on stdin
      writes `ok` to M and stores the key.

DONE-WHEN: `python3 test/test_gemini.py` exits 0 with all checks green.

### 8. Suite plumbing (`suite-plumbing`)

- **[build.py](../build.py) `STAMPS`:** append
  `(p("plugin", "skills", "gemini", "SKILL.md"), re.compile(r"/gemini · v\d+\.\d+\.\d+"), "/gemini · v{v}"),`.
- **`MANIFEST_SKILLS`:** append

  ```python
  {
    "name": "gemini",
    "invocation": "/gemini [verb] [args]",
    "verbs": [
      {"name": "search", "params": [_param("query", True, "freeform")]},
      {"name": "read", "params": [_param("urls", True, "freeform"),
                                  _param("question", False, "freeform")]},
      {"name": "configure", "params": [_param("force", False, "flag")]},
    ],
  },
  ```

- **[README.md](../README.md):**
  - Add `gemini` to the intro sentence's skill list (the line ending "shipped as **one
    plugin with one version**").
  - Append a table row after `autoprompt`, in the same HTML-list style: `| gemini |
    \`/gemini [verb] [args]\` | Google-grounded web search and page reading through the
    Gemini API, replacing WebSearch on Bedrock-hosted sessions; key in the macOS
    Keychain.<br>verbs<ul>...` with `search` (`query`), `read` (`urls`, `question`), and
    `configure` (`force` - re-enter the key).
  - Add `ccvi-skills:gemini` to the namespaced-names list.
- **[marketplace.json](../.claude-plugin/marketplace.json):** rewrite both
  `description` strings to name the whole suite (modes, plans, seedprompt, cleancode,
  repos, aio, autoprompt, and gemini) in the existing sentence style. Keep it valid JSON.
- **[CLAUDE.md](../CLAUDE.md) Layout block:** add
  `skills/gemini/SKILL.md`, `skills/gemini/scripts/gemini.py - gemini fast-path script`,
  and `test/test_gemini.py - gemini script tests; dev-only, never packaged`.
- **Do not edit** the "What this repo is" paragraph beyond what is listed here.

DONE-WHEN: `python3 build.py` succeeds, then `python3 build.py --check` exits 0, and
`manifest.json` contains a `gemini` skill with three verbs.

### 9. Global CLAUDE.md line (`global-claude-md`)

In `~/.claude/CLAUDE.md`, insert a new section **directly before** `## Coding
preferences`:

```markdown
## Web search

**On Bedrock-hosted sessions WebSearch does not exist; use `/gemini search` instead**
(the ccvi-skills `gemini` skill: Google-grounded answers via the Gemini API, key in the
Keychain). Read a found page with `/gemini read`, WebFetch, or `curl`. On a session that
does have WebSearch, either is fine.
```

DONE-WHEN: `grep -n "## Web search" ~/.claude/CLAUDE.md` shows exactly one hit, sitting
above `## Coding preferences`.

### 10. BBPI (`bbpi`)

Follow the repo CLAUDE.md BBPI ritual exactly:

- Bump `plugin/.claude-plugin/plugin.json` from 0.0.46 to 0.0.47.
- Run `python3 build.py`, then `python3 build.py --check`, `python3 test/test_modes.py`,
  `python3 test/test_autoprompt.py`, and `python3 test/test_gemini.py`. All must exit 0.
- Run `git add -A` and commit with the message `gemini: a new skill - grounded web
  search, page reading, and Keychain-backed configure; v0.0.47`. This includes
  `doc/skill_gemini_early_thoughts.md` and this plan. Push to `main`.
- Run `unzip -o -q ccvi-skills.zip -d ~/.ccvi/ccvi-skills/plugin/` and confirm the
  installed `plugin.json` says 0.0.47.
- Run one live `search` through the **installed** script path,
  `~/.ccvi/ccvi-skills/plugin/skills/gemini/scripts/gemini.py`.

DONE-WHEN: the installed version reads 0.0.47 and the live search exits 0 with a
resolved source URL.

## Out of scope

- The `pro` param, any billing setup, and the Flash-vs-Pro bake-off: free tier has no
  Pro model. Upgrading costs real money and is Keldon's call alone.
- The `watch`, `listen`, `research`, `image`, `digest`, and `maps` verbs.
- Non-macOS secret stores. Exit 4 is the whole story there.
- Measuring `thinkingBudget` against answer quality. The default stays 0, and the
  config key is the knob.
- Any edit to `~/.ccvi/ccvi-skills/` other than the BBPI unzip, to ccvi-idea, or to
  `../skills-anthropic`.
- Writing the key anywhere but the Keychain, or printing it anywhere, ever.

**If reality does not match this plan** (an API shape differs from the probed facts, an
exit code collides, or a file named here is not where it says), STOP and surface it.
Don't improvise.

## Verification

- `python3 test/test_gemini.py`, `python3 test/test_modes.py`, `python3
  test/test_autoprompt.py`, and `python3 build.py --check` all exit 0.
- `unzip -l ccvi-skills.zip | grep skills/gemini/` lists `SKILL.md` and
  `scripts/gemini.py`, and no `test_gemini.py`.
- A live `/gemini search` from the installed copy prints at most about 15 lines, at
  least one source has a non-`vertexaisearch` URL, and the key appears nowhere in the
  output.
- A live `/gemini read` of one page reports `- <url> - ok`.
- `configure` on this machine (key present) exits 0 without opening a Terminal.
- In a **new** Claude Code session, the skill list shows `ccvi-skills:gemini`.

## Spike results

**spike-terminal-prompt (2026-11-15): branch STORED (the step-5 design stands), with one
part unexercised.** The osascript `do script` window ran `security add-generic-password
-U -s ccvi.gemini.spike -a probe -w`, and `security` showed its own `password data for new
item:` prompt in that window. That proves the prompt works in an osascript-opened Terminal,
which was the open question. Nobody typed within the 240 s window, so the store step itself
was not exercised there; it was exercised by hand on 2026-11-12. The waiting process was
killed and the throwaway item was deleted.

## Build notes (deviations found against live behavior, 2026-11-15)

- **`read` sends its instruction in the user text, not `systemInstruction`.** Live, on
  `gemini-2.5-flash`: `url_context` plus `systemInstruction` returned `finishReason: STOP`
  with zero parts. The same request without it answered correctly on 3 of 3 runs. Step 4's
  body is changed accordingly, and test case 15 asserts that `systemInstruction` is absent.
- **A search source's note is the LONGEST supporting segment, not the first.** Gemini splits
  segments on the dots inside version numbers, so the first one began `0, codenamed ...`.
- **An empty answer prints `(empty answer; finishReason X)`** instead of a blank line.
- **The free tier allows 5 requests per minute** (from the 429 body). SKILL.md says so and
  tells agents to batch questions into one brief.
