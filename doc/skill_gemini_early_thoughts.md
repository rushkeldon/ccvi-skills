# Gemini skill - early thoughts

Brainstorm notes from 2026-11-12, captured before any plan is written. This is the
shape we agreed on in conversation; the plan (`gemini_skill.plan.md`, when asked for)
turns it into rails.

## Why

CCVI runs on the Disney Bedrock account during work hours now (decision 2026-11-12:
CCVI is a personal tool hosted in Keldon's own GitHub, never committed to Disney's,
and using the work AI account on it is fine because it is the harness for work). The
one thing lost by leaving the personal Anthropic account behind is **WebSearch**. It
is a server-side tool inside Anthropic's API, Bedrock does not have it, and nothing in
AIX provisions a substitute (checked 2026-11-12: no CLI, skill, or MCP server for web
search in the registry).

MCP servers are out: their tool schemas ride in context on every turn. A **skill** costs
nothing until invoked, and its work happens in a shell command whose output we control.

Google's reach beats Anthropic's search, and Gemini's grounded answers are the thing
that makes Gemini feel so well-read. So the skill talks to Gemini.

## The shape

- **A skill named `gemini` in the ccvi-skills suite**, shipped with the plugin so it
  reaches everyone CCVI is shared with. One skill per noun, verbs on it, per the suite
  doctrine.
- **One Python file**, `scripts/gemini.py`, stdlib only (`urllib`, `json`), calling the
  Gemini API's `generateContent` endpoint directly over HTTPS. **No Gemini CLI.** The CLI
  is an agent with its own tool loop and prose output; calling it would be an agent
  talking to an agent, and its output is not fields we can parse. Its one real advantage
  is the Google-sign-in free quota; revisit only if quota becomes the problem.
- **Mac-first.** One secret path (`security`), one terminal launcher (`open -a Terminal`
  or `osascript`). On any other platform the script exits with a distinct code and one
  plain line saying the skill is macOS-only for now. Same posture as `/aio html toast`.
- **The key lives in the macOS Keychain, never in context.** `configure` launches an
  interactive Terminal that asks for the key with echo off and stores it with
  `security add-generic-password -s ccvi.gemini -a apiKey -w` (no value given, so
  `security` prompts itself). `search` reads it back with
  `security find-generic-password -w` inside the script and never prints it. The key
  never touches argv, stdin from the agent, or the transcript.
- **`~/.ccvi/gemini.json` holds everything that is not secret**: the keychain service and
  account names, the default model, the pro model, a result cap, a timeout. Hand-editable.
- **Self-healing.** `search` with no key exits with a distinct code; the skill then runs
  `configure`, which launches the terminal and **waits** for a done-marker (a few minutes'
  timeout), so the original search completes in the same turn once the terminal closes.
  If the user walks away it times out and says so.
- **Interactive mode lives in the same file** (`gemini.py --interactive` or similar), so
  the secret-store functions are single-sourced.

## Verbs

`search` first. The rest are candidates, ordered by how much of a gap they fill. The
lens is "what Gemini does that Claude in a Bedrock session cannot"; overlap is waste.

- **`search {query} [pro]`** - grounded answer plus sources. The reason the skill exists.
- **`read {url...}`** - Gemini's URL-context tool fetches pages itself; handles
  JavaScript-heavy pages and several URLs at once. The natural second step after search.
- **`watch {url}`** - YouTube URL or video file in, timestamped answers out. Claude cannot
  watch video at all.
- **`listen {file}`** - transcription and Q&A over audio. Check overlap with the local
  `fm` skill before building.
- **`research {question}`** - Google's Deep Research agent; minutes long, a cited report.
- **`image {prompt}`** - generation and editing (native Gemini image model, Imagen).
  Writes a file. Paid-only on some models: say "this costs money" before, not after.
- **`digest {files}`** - very long context; whole PDFs or log directories in one call.
- **`maps {query}`** - Google Maps grounding. Niche, nearly free once grounding exists.

Not worth verbs: embeddings, text-to-speech, video generation, computer use.

Every verb is the same HTTP call with a different tool or input part, so the core stays
one function and each verb is a thin front on it.

## Decisions made

- **Trust Gemini's answer; no confidence theater.** Scoring trustworthiness per answer is
  unsolvable from inside one call and would be performed skepticism. Treat a Gemini
  answer as documentation-tier evidence, the same as a page read with our own eyes. The
  existing probe-over-promises rule picks up the load-bearing cases (a flag's semantics
  gets run, not quoted) exactly as it would for any doc.
- **Gemini is a librarian sent on errands.** The agent writes the brief (it knows the
  jargon and what a wrong answer looks like), tells Gemini the output shape (short
  answer, then every source URL with a one-line note), and comes back in its own words.
  The user never meets Gemini.
- **Context discipline at the source.** `search` prints roughly ten lines: answer,
  then title / URL / one-line note per source. Never page bodies. Reading a source is a
  separate step (`read`, WebFetch, or `curl`).
- **Flash default, pro flag.** Flash is the workhorse and plenty for lookups; Pro for
  hard multi-hop questions. Grounding is billed per grounded request regardless of model,
  so the tier moves token cost, not search cost. `configure` fetches the live model list
  from the API rather than hard-coding names. Keldon wants to explore the tiers: once
  `configure` works, run the same five questions through Flash and Pro side by side.
- **Google AI Studio key**, not the Workspace Gemini app. Keldon's binventory key is
  already in the Keychain (see Probed below), so `configure` on this machine is a no-op
  for the secret.
- **Plan and notes live in ccvi-skills/doc**, where the skill is built.

## Probed 2026-11-12 (facts, not memory)

The key from binventory (`binventory/binventory/Secrets.xcconfig`, an AI Studio key the
app sends as `?key=` on the Live WebSocket, so the same credential the REST API takes) is
now in the Keychain as `ccvi.gemini` / `apiKey`. It never entered the transcript: it went
in through `security add-generic-password -w` prompting in Keldon's terminal, and the
probes read it with `$(security find-generic-password -w ...)` inside the command.

- **The key's project is free tier**, and that is a property of the Google Cloud project
  behind the key, not of the account. No billing account is linked, so it stays Free; the
  Google One / Workspace Gemini subscription buys no API quota. **Decision: stay on free
  tier for now and see how it holds up.** Upgrading is "Set up billing" on
  `aistudio.google.com/apikey`, which unlocks the 3.x models and raises limits. Real money,
  Keldon's call only.
- **Free tier means the 2.5 generation.** `gemini-2.5-flash` grounds fine.
  `gemini-3.5-flash` and `gemini-flash-latest` return **429 RESOURCE_EXHAUSTED** on the
  very first call, which here means "quota of zero on this plan," not a burst. Google
  overloads 429 for all three of rate, daily cap, and entitlement; read it the way we read
  403. `gemini-2.5-flash-lite` is 404 "no longer available to new users." So the
  `-latest` aliases are useless on this tier and **`configure` must probe candidate models
  with a real call** rather than trusting names. `gemini-2.5-pro` grounded is still
  unprobed.
- **`ListModels` works** and returned 63 models, far past anything in memory. Fetch live.
- **Grounded response shape, pinned on `gemini-2.5-flash`:**
  - answer text: `candidates[0].content.parts[].text`
  - sources: `candidates[0].groundingMetadata.groundingChunks[].web.{title, uri}`. The
    title is only the domain (`npmjs.com`), and the uri is a redirect on
    `vertexaisearch.cloud.google.com/grounding-api-redirect/...`, not the real page. To
    show real URLs, `search` follows each redirect with one HEAD request. Cheap; do it.
  - `groundingSupports[]`: `{segment: {startIndex, endIndex, text}, groundingChunkIndices}`
    maps answer spans to chunks, if we ever want per-sentence attribution.
  - `webSearchQueries[]`: the queries Gemini ran. Print as one line; it shows how the
    brief was read.
  - `searchEntryPoint.renderedContent`: ~5 KB of HTML for Google's branded chips. Drop it.
  - `usageMetadata`: `thoughtsTokenCount` was 504 of 684 total, so **thinking is on by
    default**. `thinkingBudget: 0` is a config knob to measure against answer quality.
- **503 UNAVAILABLE "high demand"** hit on the first grounded attempt and cleared on
  retry. The script needs a short retry loop on 503 (a few attempts, several seconds
  apart).
- The answer itself was right (Claude Code 2.1.322, released 2026-11-10) with three
  sources, in well under a second of model time.

### Proposed `~/.ccvi/gemini.json` (schema may change)

```json
{
  "keychain": { "service": "ccvi.gemini", "account": "apiKey" },
  "model": "gemini-2.5-flash",
  "modelPro": "gemini-2.5-pro",
  "maxSources": 8,
  "timeoutSeconds": 60,
  "thinkingBudget": 0
}
```

Not yet written: plan mode blocks non-markdown writes. First act after `/modes agent`.

### Still to probe

- `gemini-2.5-pro` with `google_search`, to confirm the pro flag has a model on this tier.
- Free-tier daily grounding allotment for this project, read from `ai.dev/rate-limit`, so
  the skill can say how many searches a day are left before a 429 arrives.
- `security add-generic-password -w` prompting inside a Terminal launched by
  `open -a Terminal` (it prompted fine from a hand-opened terminal).

## Suite plumbing the plan will have to name

`SKILL.md` with a `verbs:` frontmatter block, mirrored into `MANIFEST_SKILLS` in
`build.py` in the same commit; a stamp line in `STAMPS`; `test/test_gemini.py` running
the script against a fake `HOME` with the keychain and the network stubbed; a README
table row; the marketplace blurb; BBPI at the end.
