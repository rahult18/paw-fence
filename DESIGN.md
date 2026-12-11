# Paw Fence: design and critique

**Pitch:** Declare the scope. Watch it. Prove what happened.

A fun side project, not a product. Mockups: `mockups.html`.

**Status:** this is the plan, not a feature list. Built so far (in `app/`): the hook, the event log, the animated dog, the fence for edit tools and Stop. Not built: Hold, the git check, the report card, the judge, the secret guard and the settings auditor.

## The idea

You draw a **fence** (folders and files the agent may change). A Corgi in the menu bar watches your Claude Code sessions against it. After the session you get a **report card**: what you allowed, what the agent did, and what the Corgi could not see.

## 1. Critique

| # | Weakness | What the design does about it |
|---|---|---|
| 1 | **Nine features is too many for weekends.** | Build order in section 7. Steps 1 to 4 stand alone. The rest is optional. |
| 2 | **Claude Code already does part of this.** Auto mode blocks actions beyond your request. Edits are auto-approved only inside the working folder. It can export audit events. | Compete on a fence *you* write, a stated rule for each alert, a disk check and a readable report. Not on "we block bad things". |
| 3 | **Secret scanning is crowded** (Claudoscope, ggshield AI hooks, agent-guard). | Supporting feature, not the pitch. |
| 4 | **"Catches secrets by any route" is false.** | The claim is gone. Gaps are listed in section 3 and in the report. |
| 5 | **Nobody wants to draw a fence for every session.** This is the biggest usage risk. | Save one fence per project. Suggest it from the first prompt. With no saved fence, record only and never nag. |
| 6 | **The agent could edit its own guard** (fence file, log, hooks). | Keep them in `~/.corgi/`, outside the project. Add edit deny rules for that folder and the Claude settings. Alert on any settings change. With the sandbox off, a script can still do it. |
| 7 | **Hooks fail open.** A crashed script silently removes protection. | Planned split: secret paths use Claude Code deny rules and the sandbox, plus a separate small path hook with `onFailure: "block"`. Everything else fails open. Closing the app does not stop the checks, only pop-ups and Hold. "Guard offline" means the app is open but the hooks are removed or failing. |
| 8 | **To-do drift does not work.** To-do tools are off by default on newer models. | Signals come from paths, dependency files, diff size and git. |
| 9 | **Edit-tool watching misses shell writes** (`sed`, generators, scripts). | Compare git state at the end of each turn. Unmatched changes are "source unknown", which also covers your own edits. Non-git folders get no disk check, and the report says so. |
| 10 | **"55% locked down" and letter grades look precise but are not.** | Show the passing checks and the grade rule next to the number. The weights are choices, not measurements. |
| 11 | **Pause is not a freeze.** | The popover button says "Stop at next step". A running command continues. |
| 12 | **Fishbowl numbers are estimates** from a transcript format that is not a stable interface. | Label them. If parsing fails, show only the context percentage. |
| 13 | **Dollar cost means little on Pro/Max.** | Limit percentages lead. Dollars are marked "est.". |
| 14 | **Seven poses in 18 px may not be readable.** | Each pose has its own outline (ears and jaw), not only a different face. Compare them in the pixel view in tab 1 of `mockups.html`. The dot carries urgency. If poses still blur, cut to relaxed, bark and sleepy. |
| 15 | **A cute dog that barks wrongly gets muted.** | One alert budget, and a "That was fine" button on drift alerts. |
| 16 | **An unvalidated judge is not evidence.** | Advisory only, fully logged, and tested on labeled cases (section 4). |

## 2. Alert fatigue

**One state in the menu bar,** the worst across all sessions:

1. Secret reached context (growl, red)
2. Outside the fence (bark, red)
3. Guard offline (dashed, gray)
4. Possible drift (tilt, yellow)
5. Limit near, or an edit waits for you (ears up, yellow)
6. Context nearly full (sleepy, no dot)
7. On track (relaxed, no dot)

**One alert budget:**

- At most 1 pop-up per session in 10 minutes.
- A secret that reached context always pops up.
- Yellow never pops up. It changes the icon only.
- The same rule on the same folder alerts once per session.
- A held edit shows the ears-up icon even when the budget is spent. With no answer in 60 s, it is denied with a reason the agent can read.
- Blocked and redacted events go to the report, not to your screen.

Measure it: count alerts per session and the share marked "That was fine". If that share is high, the rule is wrong.

## 3. Secret detection

### Layers

| Layer | When | Action |
|---|---|---|
| Claude Code deny rules and sandbox | Read of `.env`, `~/.ssh`, `~/.aws` | Blocked by Claude Code itself |
| `PreToolUse` hook | Tool input names a secret path | Deny |
| `UserPromptSubmit` hook | You paste a key | Block the prompt and say why |
| `PostToolUse` hook | Output of a successful tool | Replace the key using `updatedToolOutput` |
| `PostToolUseFailure` hook | Output of a failed tool | Cannot rewrite. Alert and show rotate steps |

### Rules

- **Known formats alert:** AWS access key IDs, GitHub tokens, Anthropic, OpenAI, Google API keys, Stripe, Slack, private key headers, URLs with a password. Start from the gitleaks rule set rather than writing patterns from memory.
- **Random strings only log.** A long, high-entropy string alerts only if you turn that on. A name such as `token` or `password` beside it raises it in the report. Hashes, UUIDs and lockfile checksums are skipped.
- The log stores the rule name and the last 4 characters. Never the value.

### Known gaps

- `@file` mentions are inserted without a tool call. Onboarding sets `CLAUDE_CODE_DISABLE_FILE_MENTIONS=1`.
- Failed commands cannot be redacted.
- `updatedToolOutput` must match the tool's output shape. If it does not, Claude can get the original. Each tool needs its own test, and "Test my guard" runs it.
- Redaction happens after the tool ran. Telemetry still has the original.
- **Not verified:** whether the session transcript keeps the original. Test this in step 5 before showing "redacted" as safe.
- Files loaded at session start (CLAUDE.md, memory), some skill-injected commands and images are not covered by these hooks.
- Encoded, split or custom-format secrets and short passwords will be missed.
- A script that sends a secret over the network without printing it never touches the context. Only the sandbox helps there.

## 4. Drift detection

### Rules first (free, local)

| Rule | Signal | Level |
|---|---|---|
| R1 | Write outside the fence | Red |
| R2 | New dependency (manifest diff or install command) | Yellow |
| R3 | Diff much larger than usual (start at 400 lines, then tune) | Yellow |
| R4 | Git shows a change with no matching tool call | Yellow, "source unknown" |
| R5 | Auto mode denied an action | Logged |

Reading outside the fence is normal and never alerts.

**Two modes outside the fence.** *Hold:* the hook waits up to 60 s for your click, then denies. *Only alert:* the edit runs and you are told. If the app is not running, the hook never waits.

### Judge second (only when R2, R3 or R4 trips)

- Providers: Anthropic, OpenAI, Gemini, or Ollama. Off by default. Keys in the macOS Keychain.
- Per project: task and paths only, or also redacted diffs.
- Redaction runs before every request.
- At most 5 calls per session. The same signal on the same folder uses the cached answer.
- Output is fixed: `in_scope`, `possible_drift` or `clear_drift`, plus one short reason.
- It can raise yellow to a bark. It cannot block, allow or hide a rule alert.
- The input holds text the agent wrote, so treat it as a prompt injection target. This is one more reason it cannot allow anything.
- Log provider, model, prompt version, input and answer.

### Testing the judge

Label real cases (the "That was fine" button collects them). Report false alarms and misses separately, for each provider. About 30 cases is a start, but the error bars at that size are wide. Say so.

## 5. Improvements, ranked by impact and effort

| Rank | Improvement | Impact | Effort |
|---|---|---|---|
| 1 | **"Test my guard":** push a fake key, a blocked read and a fence break through the real hooks | High | Low |
| 2 | **"That was fine" button** that builds the judge test set | High | Low |
| 3 | **Demo mode:** replay a recorded session, for interviews | High | Low |
| 4 | Replay new rules on old logs to count alerts before turning them on | High | Medium |
| 5 | Import past transcripts for a first report on day one | Medium | Medium |
| 6 | Hash-chained log, so edits to history show | Medium | Low |
| 7 | Handoff note written from the event log | Medium | Low |
| 8 | Fence file you can commit to a repo (read-only to the agent) | Medium | Low |
| 9 | Weekly summary of alerts and false alarms | Low | Low |
| 10 | Dog accessories earned by clean sessions | Low | Low |

**Add to v1: 1, 2 and 3.**

## 6. Tech choice

| | SwiftUI (native) | Tauri | Electron |
|---|---|---|---|
| Menu bar app | Native | Tray support | Tray support |
| Memory on an 8 GB Mac | Lightest | Light | Heaviest |
| Languages | Swift | Rust and web | JavaScript |
| Reuse these HTML mockups | No | Yes | Yes |
| Keychain, notifications | Direct | Plugin or Rust | Module |

**Menu bar icon:** an AppKit template image may hold only black and clear. The colored dot is therefore a separate view over the button, with the icon left uncolored.

**Built with:** Swift (AppKit) for the menu bar, with the popover in a web view. This stays native and Mac only, and keeps the HTML and CSS dog.

### How it connects to Claude Code

```
Claude Code ──hooks──> hook.py ──write──> ~/.corgi/{sessions, blocked, events.jsonl} ──poll──> menu bar app
            <─decision─        <──read──  ~/.corgi/{fences.json, stop}               <──write──
```

One Python script, standard library only. No server, no database. The script makes the decisions, so checks continue when the app is closed.

The table lists the planned sources. `app/install.py` has the hooks in use today.

| Source | Used for |
|---|---|
| Hooks: `SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `PostToolUseFailure`, `PermissionDenied`, `Stop`, `SessionEnd` | Fence, secrets, event log, stop (`continue: false`). Keep `SessionEnd` work tiny (short timeout). |
| `statusLine` JSON | Context percentage, estimated cost, 5-hour and weekly limits. Wrap an existing status line, never replace it. |
| Transcript JSONL in `~/.claude/projects/` | Fishbowl item sizes only. Estimates. |
| `settings.json` files | Auditor. Back up, show the diff, then write. |

Codex and Cursor adapters later: each one only has to write the same event lines.

## 7. Build order

The first order was: auditor and secrets, then cost and fishbowl, then report card, then fence. It was changed because it built the main idea last and shipped the crowded part first.

| Step | What you get | Estimate |
|---|---|---|
| 1 | Hook script, log, dog that changes pose. Test the hook behavior on a Mac. | 1 weekend |
| 2 | Fence, bark, Hold, Stop button, git check | 1 to 2 weekends |
| 3 | Report card, replay, JSON export | 1 weekend |
| 4 | Judge and its tests | 1 weekend |
| 5 | Secret guard and settings auditor | 1 weekend |
| 6 | Food bowl, fishbowl, flock, PDF, Codex and Cursor | If still fun |

Until step 5, add the `.env`, `~/.ssh` and `~/.aws` deny rules by hand.

## 8. Name

**Paw Fence.** Not checked for trademarks or existing apps.
