#!/usr/bin/python3
"""Add (or --uninstall) the Corgi hooks in Claude Code settings. Keeps other hooks and saves a backup."""
import json, os, shlex, shutil, sys, time

HOME = os.environ.get("CORGI_HOME") or os.path.expanduser("~/.corgi")
COMMAND = "/usr/bin/python3 " + shlex.quote(os.path.join(HOME, "hook.py"))
EVENTS = ["SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "Notification", "Stop", "SessionEnd"]

remove = "--uninstall" in sys.argv
files = [a for a in sys.argv[1:] if not a.startswith("--")]
path = os.path.realpath(files[0] if files else os.path.expanduser("~/.claude/settings.json"))
settings = {}
if os.path.exists(path):
    with open(path) as f:
        settings = json.load(f)  # invalid JSON stops here, before anything is written
    shutil.copy2(path, "%s.corgi-bak-%d" % (path, time.time()))

if not remove:  # run this again after editing hook.py
    os.makedirs(HOME, mode=0o700, exist_ok=True)
    shutil.copy2(os.path.join(os.path.dirname(os.path.abspath(__file__)), "hook.py"), HOME)

hooks = settings.setdefault("hooks", {})
for event in EVENTS:
    groups = [g for g in hooks.get(event, []) if all(h.get("command") != COMMAND for h in g.get("hooks", []))]
    if not remove:
        groups.append({"hooks": [{"type": "command", "command": COMMAND, "timeout": 10}]})
    if groups:
        hooks[event] = groups
    else:
        hooks.pop(event, None)
if not hooks:
    del settings["hooks"]

# Born private, then given the original's permissions: settings can hold keys.
with os.fdopen(os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
    json.dump(settings, f, indent=2)
if os.path.exists(path):
    shutil.copymode(path, path + ".tmp")
os.replace(path + ".tmp", path)
print(("Removed Corgi hooks from " if remove else "Added Corgi hooks to ") + path)
