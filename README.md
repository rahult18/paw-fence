# Paw Fence

A corgi in your Mac menu bar that keeps Claude Code inside the folders you allow.

## What it does

- **Fence:** pick the folders and files the agent may change, one fence per project. Edits outside it are blocked and the dog barks. With no fence, it only records.
- **Stop:** denies the agent's next tool call and ends the turn.
- **Self-protection:** edits to `~/.corgi/` and Claude settings files are blocked, with or without a fence.
- **Mood:** the dog shows whether sessions are quiet, working, waiting for you or blocked.

## Run it

Needs macOS, the Xcode command line tools (`swiftc`) and `/usr/bin/python3`.

```sh
python3 app/install.py   # add the hooks to ~/.claude/settings.json (backs it up first)
app/run.sh               # build and start the menu bar app
```

Then start a new Claude Code session and click the dog.

To remove the hooks: `python3 app/install.py --uninstall`. Run the tests with `python3 app/test.py`.

## Limits

This is a guard rail, not a sandbox.

- Only the `Edit`, `Write` and `NotebookEdit` tools are checked. Shell commands can still write anywhere.
- Stop takes effect at the next tool call. A running command continues.
- If the hook itself fails, Claude Code carries on unguarded.
- Claude's own scratch, plan and memory files are exempt from the fence.

The event log (`~/.corgi/events.jsonl`) holds tool names and file paths, never commands, prompts or file content.

[DESIGN.md](DESIGN.md) has the wider plan, most of which is not built yet.
