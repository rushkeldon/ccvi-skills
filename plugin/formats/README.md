# Document formats: the `.<kind>.md` files

The index of the `.<kind>.md` formats this plugin writes: what each is for, which skill owns its
syntax, and where that syntax is defined. The owner's definition is the only one; this file
points at it and never restates it. This folder holds a full template only for a format that no
skill owns.

Paths in this file are relative to the plugin root (installed at `~/.ccvi/ccvi-skills/plugin/`).
A skill cites this index as `formats/README.md`.

## Common front matter

Three keys mean the same thing in every format. Each format keeps its own keys on top.

| Key | Meaning |
|---|---|
| `kind` | the format: `plan`, `review`, `changes`, and so on. Matches the file name's `.<kind>.md`. |
| `subject` | what the file is about: a command, a ticket key, a plan's path. |
| `updated` | `YYYY-MM-DD` of the last change, set by whatever writes the file, never by hand later. |

No schema version, author, status, or tags: add a key on the day something reads it.

Adopted so far: `.changes.md` only. The skill-owned formats carry their own keys, listed below.
Where one of those keys already does a common key's job, the table says so; that key is the
format's spelling of it and is not duplicated under the common name.

## Formats

| Format | For | Owner | Syntax defined in | Front matter the owner writes | Does a common key's job |
|---|---|---|---|---|---|
| `.plan.md` | a build plan with todos, Cursor-compatible | `/plans` | `skills/plans/SKILL.md` | `name`, `overview`, `todos`, `isProject`, `version`; `updates` once the plan has been revised; `humanEngineerDifficulty` added by the plan tooling | `name` is the subject; `updates` dates the changes |
| `.review.md` | a pre-build review of a plan | `/plans review` | same | `plan`, `model` (files from before the report contract have none) | `plan` is the subject |
| `.verify.md` | a post-build check of the work against its plan | `/plans verify` | same | `plan`, `model` (files from before the report contract have none) | `plan` is the subject |
| `.prompt.md` | a prompt handed to another session: a seed prompt or an autoprompt | `/seedprompt`, `/autoprompt` | `skills/seedprompt/SKILL.md`, `skills/autoprompt/SKILL.md`; the envelope itself is specified in ccvi-idea's `doc/contracts/prompt_file.md` | optional, and every key is a directive the host EXECUTES and discards: `session`, `modes`, `model`, `model_id`, `context_min`, `effort`, `thoughts`, `yolo`, `label`, `title` | none, and none may be added: a key here is an instruction to the host, not a description |
| `.conventions.md` | a project's naming and comment conventions, exported for editing and import | `/cleancode conventions` | `skills/cleancode/SKILL.md` | export: `topic` (`naming`, `comments`, or `all`), `exported-at`, and a baseline marker (the bundled docs' content hash; the skill does not fix its key name). generate adds `strategy`, `generated-from` (repo @ HEAD sha), and `sampled` | `exported-at` is the date |
| `.naming.proposal.md` | a dry-run rename proposal | `/cleancode naming propose` | same | the skill specifies none; files on disk carry `topic`, `scope`, `tier`, `verdict` (sampled 2026-12-23) | `scope` is the subject |
| `.changes.md` | a change log or release notes for one subject | this folder | `formats/template.changes.md` | `kind`, `subject`, `updated` | all three |

`.conventions.md` has topic-scoped variants: `*.naming.conventions.md`,
`*.comments.conventions.md`, and the plain `.conventions.md` for topic `all`. The family glob
`*.conventions.md` matches all three. `*.coding.conventions.md` is reserved and unbuilt.

## Defined outside this plugin

- `.tutorial.md` (a ticket or PR taught one lesson per turn) belongs to the `#tutorial` hash
  command and is indexed in the aio workspace's own `templates/README.md`.
- A `.prompt.md` written as a `#mind` work order uses the same envelope; `#mind` is an aio hash
  command, defined there.

## Adding a format

Add a row here first. If a skill owns the format, its syntax lives in that skill's SKILL.md and
this table points at it. If nothing owns it, write `template.<kind>.md` in this folder, carrying
the three common keys.
