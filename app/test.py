#!/usr/bin/python3
"""Self-check for hook.py and install.py. Runs in temp folders only."""
import json, os, subprocess, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
tmp = os.path.realpath(tempfile.mkdtemp())
# Not under /tmp/claude-*, which the hook exempts.
home, project = os.path.join(tmp, "corgi"), os.path.join(tmp, "proj")
os.makedirs(os.path.join(project, "src/api"))
env = dict(os.environ, CORGI_HOME=home, CLAUDE_PROJECT_DIR=project)


def hook(name, path=None, raw=None):
    event = {"hook_event_name": name, "session_id": "s1", "cwd": project}
    if path:
        event.update(tool_name="Write", tool_input={"file_path": path, "content": "SECRET"})
    run = subprocess.run(["/usr/bin/python3", os.path.join(HERE, "hook.py")], env=env, capture_output=True,
                         text=True, input=raw if raw is not None else json.dumps(event))
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout) if run.stdout else None


def denied(reply):
    return bool(reply) and reply["hookSpecificOutput"]["permissionDecision"] == "deny"


assert hook("PreToolUse", "anywhere.txt") is None, "no fence means record only"
with open(os.path.join(home, "fences.json"), "w") as f:
    json.dump({project: ["src/api"]}, f)
assert hook("PreToolUse", "src/api/a.ts") is None
assert hook("PreToolUse", "SRC/API/a.ts") is None
assert denied(hook("PreToolUse", "src/api-old/a.ts")), "sibling folder with the same prefix"
assert denied(hook("PreToolUse", "src/api/../auth.ts"))
os.symlink(tmp, os.path.join(project, "src/api/link"))
assert denied(hook("PreToolUse", "src/api/link/x")), "symlink out of the fence"
assert denied(hook("PreToolUse", os.path.join(home, "fences.json"))), "guard files"
assert denied(hook("PreToolUse", ".claude/settings.local.json")), "settings that load the hook"
assert hook("PreToolUse", "/private/tmp/claude-501/x/scratch.txt") is None

open(os.path.join(home, "stop", "s1"), "w").close()
for _ in range(2):  # Stop holds until the next prompt
    reply = hook("PreToolUse", "src/api/a.ts")
    assert denied(reply) and reply["continue"] is False
assert hook("UserPromptSubmit") is None
assert hook("PreToolUse", "src/api/a.ts") is None

# the block survives other hooks running at the same time
note = os.path.join(home, "blocked", "s1")
for _ in range(10):
    event = {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": project, "tool_name": "Write"}
    runs = [subprocess.Popen(["/usr/bin/python3", os.path.join(HERE, "hook.py")], env=env, text=True,
                             stdin=subprocess.PIPE, stdout=subprocess.DEVNULL) for _ in range(5)]
    for run, path in zip(runs, ["outside"] + ["src/api/a.ts"] * 4):
        run.stdin.write(json.dumps(dict(event, tool_input={"file_path": path})))
        run.stdin.close()
    for run in runs:
        run.wait()
    with open(note) as f:
        assert json.load(f) == {"path": os.path.join(project, "outside"), "guard": False}
    os.remove(note)
assert denied(hook("PreToolUse", os.path.join(home, "x")))
with open(note) as f:
    assert json.load(f)["guard"] is True, "the app must not offer to fence in a guard file"

assert hook("PreToolUse", raw="not json") is None
with open(os.path.join(home, "events.jsonl")) as f:
    assert "SECRET" not in f.read(), "file content must never be logged"
hook("SessionEnd")
assert not os.listdir(os.path.join(home, "sessions")) and not os.path.exists(note)
os.remove(os.path.join(home, "events.jsonl"))
os.mkdir(os.path.join(home, "events.jsonl"))  # logging now fails
assert denied(hook("PreToolUse", "outside")), "a failed write must not lose the block"

settings = os.path.join(tmp, "settings.json")
mine = {"model": "x", "hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "other"}]}]}}
with open(settings, "w") as f:
    json.dump(mine, f)
os.chmod(settings, 0o600)
install = ["/usr/bin/python3", os.path.join(HERE, "install.py"), settings]
for args in (install, install):  # twice: must not add duplicates
    subprocess.run(args, check=True, capture_output=True, env=env)
assert os.path.exists(os.path.join(home, "hook.py"))
with open(settings) as f:
    assert len(json.load(f)["hooks"]["SessionStart"]) == 2
subprocess.run(install + ["--uninstall"], check=True, capture_output=True, env=env)
with open(settings) as f:
    assert json.load(f) == mine
assert os.stat(settings).st_mode & 0o777 == 0o600, "private settings stay private"
print("all checks passed")
