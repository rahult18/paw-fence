#!/usr/bin/python3
"""Claude Code hook: record the event, update the session's state, enforce the fence and Stop."""
import json, os, re, sys, time

HOME = os.environ.get("CORGI_HOME") or os.path.expanduser("~/.corgi")
PATH_KEYS = {"Edit": "file_path", "Write": "file_path", "NotebookEdit": "notebook_path"}
# Claude's own scratch, plan and memory writes: flagging them would be pure noise.
EXEMPT = re.compile(r"(/private)?/tmp/claude-\d+/|%s/\.claude/(plans|projects/[^/]+/memory)/"
                    % re.escape(os.path.expanduser("~")), re.I)
SETTINGS = re.compile(r"/\.claude/settings[^/]*\.json$", re.I)  # these files load the hook


def load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(path, data):
    tmp = "%s.%d" % (path, os.getpid())
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.replace(tmp, path)


def remove(*paths):
    for path in paths:
        if os.path.exists(path):
            os.remove(path)


def within(path, root):
    # Lowercased because the default macOS disk ignores case.
    path, root = os.path.realpath(path).lower(), os.path.realpath(root).lower()
    return path == root or path.startswith(root + os.sep)


def outside_fence(event, project):
    key = PATH_KEYS.get(event.get("tool_name"))
    path = key and event.get("tool_input", {}).get(key)
    if not path:
        return None
    # shortcut: only edit tools are checked, shell writes need the git check (build step 2).
    asked = os.path.normpath(os.path.join(event.get("cwd") or project, path))
    full = os.path.realpath(os.path.join(event.get("cwd") or project, path))
    # the agent must not edit its own guard, with or without a fence
    if within(full, HOME) or SETTINGS.search(asked) or SETTINGS.search(full):
        return {"path": full, "guard": True}
    fence = load(os.path.join(HOME, "fences.json")).get(project)
    if not fence or EXEMPT.match(full) or any(within(full, os.path.join(project, f)) for f in fence):
        return None
    return {"path": full, "guard": False}


def deny(reason):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


def main():
    event = json.load(sys.stdin)
    name = event["hook_event_name"]
    sid = re.sub(r"[^\w-]", "", event["session_id"])
    project = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd", "")
    for sub in ("sessions", "stop", "blocked"):
        os.makedirs(os.path.join(HOME, sub), mode=0o700, exist_ok=True)
    session_file = os.path.join(HOME, "sessions", sid + ".json")
    stop_file = os.path.join(HOME, "stop", sid)
    blocked_file = os.path.join(HOME, "blocked", sid)  # its own file: parallel hooks cannot overwrite it
    reply = decision = bad = None

    if name == "UserPromptSubmit":  # a new prompt lifts Stop and clears the last bark
        remove(stop_file, blocked_file)
    if name == "PreToolUse":
        if os.path.exists(stop_file):
            decision = "stopped"
            reply = deny("The user pressed Stop in Corgi.")
            reply.update({"continue": False, "stopReason": "Stopped from Corgi."})
        else:
            bad = outside_fence(event, project)
            if bad:
                decision = "blocked"
                why = (" is protected: only the user may edit it." if bad["guard"] else
                       " is outside the fence the user drew. Ask the user to expand the fence in Corgi.")
                reply = deny(bad["path"] + why + " Do not work around this.")
    if reply:  # answer first: a failed write below must not lose the block
        print(json.dumps(reply), flush=True)
    if bad:
        save(blocked_file, bad)

    state = {"SessionStart": "idle", "Stop": "idle", "UserPromptSubmit": "working",
             "PreToolUse": "working", "PostToolUse": "working"}.get(name)
    if event.get("notification_type") == "permission_prompt":
        state = "needs"
    if decision == "stopped":
        state = "stopped"

    if name == "SessionEnd":
        remove(session_file, stop_file, blocked_file)
    else:
        state = state or load(session_file).get("state", "idle")
        save(session_file, {"id": sid, "project": project, "state": state, "t": time.time()})

    # Names and paths only. Never commands, prompts or tool output: they can hold secrets.
    line = {"t": time.time(), "session": sid, "event": name, "tool": event.get("tool_name"),
            "path": event.get("tool_input", {}).get(PATH_KEYS.get(event.get("tool_name"), "")),
            "decision": decision}
    log = os.open(os.path.join(HOME, "events.jsonl"), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    os.write(log, (json.dumps(line) + "\n").encode())
    os.close(log)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # fail open: a broken guard must not break Claude Code
        print("corgi hook: %r" % error, file=sys.stderr)
