---
name: gemini
description: search•read•configure - Google-grounded web search and web-page reading through the Gemini API, via /gemini [verb]. Use in any session, whenever you or the user want to search the web with Gemini, look something up online, check a current fact, version, or release, or read a web page. It is a web search in its own right, usable alongside or instead of any other search tool. macOS only; the API key lives in the Keychain.
argument-hint: "[verb] {query | urls} [question] [force]"
allowed-tools: Bash(python3:*)
# Machine-readable verb schema (host-facing). The prose below remains authoritative
# for the model; this block MIRRORS it for a host that renders a verb menu and
# generates each verb's dialog from `params`. Every fact here MUST also be stated in
# the prose - the skill stays fully usable in vanilla Claude Code.
verbs:
  search:    { order: 1, params: [ { name: query, type: string, required: true } ] }
  read:      { order: 2, params: [ { name: urls,     type: string, required: true },
                                   { name: question, type: string, required: false } ] }
  configure: { order: 3, params: [ { name: force, type: boolean, required: false, default: false } ] }
---

# gemini

Web search through Gemini, for any session. Gemini answers with Google Search grounding
and returns its sources. One stdlib Python script calls the Gemini API directly over HTTPS.
The key sits in the macOS Keychain and never enters the transcript.

**This is a search tool in its own right, not a fallback.** It does not depend on which
other search tools the session has, or on where the session is hosted. Use it whenever the
user or an agent wants a Gemini search; when another web search tool is also available,
either is fine, and a user's `CLAUDE.md` may say which to prefer (including "always use
Gemini"). The only requirement is a Gemini API key, which `configure` sets up. A user with
no key who does not want one simply never uses the skill.

**Gemini is a librarian sent on errands.** You write the brief, because you know the
jargon and what a wrong answer would look like. Gemini comes back with a short answer and
its sources, and you relay the result **in your own words**. The user never meets Gemini.
Treat an answer as documentation-tier evidence, the same as a page you read yourself, with
no confidence theater. The probe-over-promises rule still applies: if a fact is
load-bearing (a flag's semantics, an API's behavior), run the thing instead of quoting the
answer.

## Invocation

Single entry point - **`/gemini [verb] [args]`**:

| Form | Effect |
|---|---|
| `/gemini search {query}` | Grounded answer plus sources (title, real URL, one-line note each) |
| `/gemini read {urls} [question]` | Gemini fetches 1-5 pages itself and answers `question` from them (default: summarize each) |
| `/gemini configure [force]` | Confirm the key works and pick a working model; with no key (or `force`), open a Terminal for key entry |
| `/gemini` (no args) | Print the help cheat-sheet (see **Help output**) |

Natural language maps the obvious way: "look up the latest Gradle release" means `search`,
"what does this page say about X" means `read`, and "set up / fix the Gemini key" means
`configure` (`force` when the key is known bad or being rotated).

## Run the script

Substitute `{SKILL_DIR}` with the "Base directory for this skill" path. Send the query on
stdin through a **quoted** heredoc so quotes in it never break the shell:

```bash
python3 "{SKILL_DIR}/scripts/gemini.py" search --stdin <<'GEMINI_EOF'
<the brief you wrote>
GEMINI_EOF
```

```bash
python3 "{SKILL_DIR}/scripts/gemini.py" read "<url>" ["<url>" ...] [--question "<question>"]
python3 "{SKILL_DIR}/scripts/gemini.py" configure [--force]
python3 "{SKILL_DIR}/scripts/gemini.py" configure --wait
```

Run every `configure` and `configure --wait` call with a Bash `timeout` of **400000** ms:
one call waits up to 300 s for the key entry. (`configure --interactive` is what the opened
Terminal runs; never call it yourself.)

## Writing the brief

Name the thing precisely (product, version, platform), say what a wrong answer looks like,
and ask for the shape you need.

```text
bad:  gradle latest
good: What is the latest stable Gradle release (not a milestone or RC), and its release
      date? Answer with the version and date on one line.
```

## Context discipline

`search` prints roughly ten lines by design: the model, the queries Gemini ran, the answer,
and then one line per source with a short note. It never prints page bodies. To go deeper on
a source, use `/gemini read`, WebFetch, or `curl`, not another broad search. `read` takes at
most 5 URLs, and one large page can cost about 100k free-tier tokens, so read only the 1-2
pages that matter.

**The free tier allows 5 requests per minute** (`gemini-2.5-flash`, measured 2026-11-15),
and `configure` spends one or more of them on its model probe. Batch your questions into
one brief rather than firing several searches in a row.

## Exit codes and self-healing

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

**Self-healing, in the same turn:**

1. **Exit 3:** tell the user in one line that a Terminal window is about to ask for their
   Gemini API key (from `aistudio.google.com/apikey`). Run `configure`. While it exits 7,
   run `configure --wait`. The whole wait is capped at 10 minutes. Once it exits 0, retry
   the original verb **once**.
2. **Exit 9:** the same, but start with `configure --force`.
3. **Exit 8:** tell the user the key entry did not finish, and stop.
4. **Exit 5:** report it and stop. Never loop on a 429. The message says whether it was a
   per-minute limit (it includes "retry in Ns") or a daily cap. A 429 on the first call to
   a model means zero quota for that model on this key's tier.

The script retries 500 and 503 errors itself (3 attempts), so do not add your own retry
loop on exit 6.

## Config

`~/.ccvi/gemini.json` is created with defaults on first run. It holds no secrets and is
safe to hand-edit:

| key | default | meaning |
|---|---|---|
| `keychain.service` / `keychain.account` | `ccvi.gemini` / `apiKey` | where the key lives in the Keychain |
| `model` | `gemini-2.5-flash` | the model every verb uses; `configure` rewrites it after probing live models |
| `maxSources` | `8` | how many sources `search` lists |
| `timeoutSeconds` | `60` | per-request HTTP timeout |
| `thinkingBudget` | `0` | Gemini thinking tokens; 0 is fastest |

`configure` never trusts model names. It lists the live models, then probes the flash
candidates with a real grounded call, because on the free tier a listed model can still
answer 404 ("no longer available") or 429 (zero quota).

## What this skill does not do

- **No Pro tier.** On the free tier, `gemini-2.5-pro` returns 404 and
  `gemini-3.1-pro-preview` returns 429 (probed 2026-11-15). Turning on billing is the
  user's decision, and it costs real money.
- No video, audio, image, deep-research, or Maps verbs yet.
- Never prints, logs, or passes the key in argv. It is read inside the script and sent
  only in a request header.
- macOS only: every verb exits 4 elsewhere.

## Help output

When the user runs `/gemini` with no arguments (or asks what it can do), reply with exactly
this - no preamble, no postscript:

```text
/gemini · v0.0.51 - grounded web search and page reading via the Gemini API:
• search {query}           - grounded answer + sources (real URLs, one-line notes)
• read {urls} [question]   - Gemini fetches 1-5 pages and answers from them
• configure [force]        - verify the key and pick a live model; no key or force: Terminal key entry

Key: macOS Keychain (ccvi.gemini / apiKey). Config: ~/.ccvi/gemini.json. Free tier: 5 requests/minute.
```
