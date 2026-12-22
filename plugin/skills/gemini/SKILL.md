---
name: gemini
description: search•read•configure - Google-grounded web search and web-page reading through the Gemini API, via /gemini [verb]. Use in any session, whenever you or the user want to search the web with Gemini, look something up online, check a current fact, version, or release, or read a web page. It is a web search in its own right, usable alongside or instead of any other search tool. macOS only; the API key lives in the Keychain.
argument-hint: "[verb] {query | urls} [question] [force] [model]"
allowed-tools: Bash(python3:*)
# Machine-readable verb schema (host-facing). The prose below remains authoritative
# for the model; this block MIRRORS it for a host that renders a verb menu and
# generates each verb's dialog from `params`. Every fact here MUST also be stated in
# the prose - the skill stays fully usable in vanilla Claude Code.
verbs:
  search:    { order: 1, params: [ { name: query, type: string, required: true } ] }
  read:      { order: 2, params: [ { name: urls,     type: string, required: true },
                                   { name: question, type: string, required: false } ] }
  configure: { order: 3, params: [ { name: force, type: boolean, required: false, default: false },
                                   { name: model, type: string,  required: false } ] }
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
| `/gemini configure [force] [model]` | Show the settings and check the configured model; walk the user through any changes; with no key (or `force`), open a Terminal for key entry first |
| `/gemini` (no args) | Print the help cheat-sheet (see **Help output**) |

Natural language maps the obvious way: "look up the latest Gradle release" means `search`,
"what does this page say about X" means `read`, and "set up / fix the Gemini key" means
`configure` (`force` when the key is known bad or being rotated), and "switch Gemini to
model X" means `configure` with `model`.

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
python3 "{SKILL_DIR}/scripts/gemini.py" configure --list-models
python3 "{SKILL_DIR}/scripts/gemini.py" configure [--model NAME] [--thinking-budget N] [--max-sources N] [--timeout N]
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
most 5 URLs, and one large page can cost about 100k tokens, so read only the 1-2 pages
that matter.

**Batch your questions into one brief** rather than firing several searches in a row. On a
paid key that saves money; on a free key it saves a tiny quota.

## Tiers and cost

The free tier no longer supports this skill well (probed 2026-12-11): Grounding with Google
Search is "Not available" on the free tier for every Gemini 3 and newer model, and
`gemini-2.5-flash` dropped off the free rate-limit table. The only free model that still
grounds is `gemini-2.5-flash-lite`, at about 20 requests a day.

On the paid tier, the default `gemini-3.8-flash` costs $0.75 / $3.75 per 1M input / output
tokens (doubling on 2027-01-01), plus 5,000 free grounded searches a month and $14 per 1,000
after that: roughly $4 per 1,000 searches. Paid tier is a prepaid credit balance in AI Studio,
so calls stop with a 429 when the credit runs out rather than billing more. Enabling billing
is the user's decision; never click through a payment step for them.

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
| `model` | `gemini-3.8-flash` | the model every verb uses |
| `maxSources` | `8` | how many sources `search` lists |
| `timeoutSeconds` | `60` | per-request HTTP timeout |
| `thinkingBudget` | `1024` | Gemini thinking tokens, billed as output; a modest budget picks better queries and weighs conflicting sources; `0` is fastest and cheapest |

## The configure walk-through

`configure` with a key in place **keeps what works**. It prints the current settings, then
probes the configured model with one real grounded call:

- **It answers:** nothing changes (`... answers a grounded call - no change`).
- **It misses** (404 retired, 429 no quota on this tier): the script lists the live models
  and probes grounded flash candidates, newest first, then flash-lite, and saves the first
  that answers (`configured - model X (was Y)`). Tell the user it switched, and why.

Then **walk the user through changes**: relay the settings in prose, and ask whether they
want any of them changed. Apply only what they ask for, with the flags:

- `--model NAME` probes NAME first and saves nothing if it misses (exit 6). Use
  `--list-models` to show the live text models, the configured one marked `*`.
- `--thinking-budget N` (0 or more), `--max-sources N` and `--timeout N` (1 or more) save
  without any request.

Each change run prints the settings again. Never change a setting the user did not ask
for, and never pick a pricier model (a Pro or Gemini 4 tier) on the user's behalf.

## What this skill does not do

- **No automatic tier or model upgrades.** Billing, and any model pricier than the default,
  are the user's choice; the fallback only ever picks flash or flash-lite.
- No video, audio, image, deep-research, or Maps verbs yet.
- Never prints, logs, or passes the key in argv. It is read inside the script and sent
  only in a request header.
- macOS only: every verb exits 4 elsewhere.

## Help output

When the user runs `/gemini` with no arguments (or asks what it can do), reply with exactly
this - no preamble, no postscript:

```text
/gemini · v0.0.54 - grounded web search and page reading via the Gemini API:
• search {query}           - grounded answer + sources (real URLs, one-line notes)
• read {urls} [question]   - Gemini fetches 1-5 pages and answers from them
• configure [force] [model] - show settings, check the model, change what you ask; no key or force: Terminal key entry

Key: macOS Keychain (ccvi.gemini / apiKey). Config: ~/.ccvi/gemini.json. Default model gemini-3.8-flash (paid tier; free tier no longer grounds Gemini 3+).
```
