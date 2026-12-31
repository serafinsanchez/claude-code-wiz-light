"""Helper for the WiZ hook scripts and installers. Standard library only.

  wiz.py sign '<json command>'       print the command signed with $WIZ_SIGNING_KEY
  wiz.py test <ip>                   check that the bulb answers and accepts commands
  wiz.py hooks install|remove <settings.json> [claude version]
"""

import base64
import hashlib
import hmac
import json
import os
import re
import socket
import sys
import tempfile
import time

PORT = 38899
HOOK_DIR = "~/.claude/hooks/wiz"

# test exit codes, used by install.sh
NO_RESPONSE, NEEDS_KEY, BAD_KEY, REJECTED = 3, 4, 5, 6

# Other notification types, such as auth_success, don't need your input.
WAITING_FOR_YOU = (
    "permission_prompt|idle_prompt|elicitation_dialog|elicitation_url_dialog|agent_needs_input"
)

# event -> (script, matcher, extra handler fields)
HOOKS = {
    "UserPromptSubmit": ("wiz-on.sh", None, {}),
    "PostToolBatch": ("wiz-resume.sh", None, {}),
    "Stop": ("wiz-off.sh", None, {}),
    "StopFailure": ("wiz-off.sh", None, {}),
    "Interrupt": ("wiz-off.sh", None, {}),
    "SessionEnd": ("wiz-off.sh", None, {}),
    "Notification": ("wiz-notify.sh", WAITING_FOR_YOU, {}),
    # Sleeps during the flash, so it can't hold up Claude.
    "TaskCompleted": ("wiz-complete.sh", None, {"async": True}),
}
# Stop doesn't run when you press Esc or the API fails, so those need their own
# events. Older versions don't know all of these.
NEW_EVENTS = {"PostToolBatch", "StopFailure", "Interrupt"}
NEW_EVENTS_SINCE = (2, 1, 335)


def sign(message, key_hex, timestamp=None):
    params = dict(message.get("params", {}))
    params["sigTs"] = int(time.time()) if timestamp is None else timestamp
    payload = json.dumps(params, separators=(",", ":")).encode()
    digest = hmac.new(bytes.fromhex(key_hex), payload, hashlib.sha256).digest()
    return {
        "method": message["method"],
        "env": "pro",
        "params": params,
        "hmac": base64.b64encode(digest).decode(),
    }


def request(ip, message):
    """Send a command and return the reply, or None if there isn't one."""
    data = json.dumps(message, separators=(",", ":")).encode()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(1)
        for _ in range(3):
            try:
                sock.sendto(data, (ip, PORT))
                return json.loads(sock.recv(4096))
            except (OSError, ValueError):
                continue
    return None


def test(ip):
    if request(ip, {"method": "getPilot", "params": {}}) is None:
        return NO_RESPONSE
    # Newer firmware answers reads but rejects unsigned writes, so try a write.
    message = {"method": "setPilot", "params": {"state": True, "temp": 2700, "dimming": 80}}
    key = os.environ.get("WIZ_SIGNING_KEY")
    reply = request(ip, sign(message, key) if key else message)
    if reply is None:
        return NO_RESPONSE
    code = reply.get("error", {}).get("code")
    if code is None:
        return 0
    if code == -32605:
        return BAD_KEY
    return NEEDS_KEY if code == -32602 and not key else REJECTED


def without_wiz(groups):
    """Drop our handlers, keeping any others that share a matcher group."""
    ours = re.compile(r"/\.claude/hooks/wiz/wiz-[a-z]+\.sh")
    kept = []
    for group in groups:
        handlers = group.get("hooks", [])
        rest = [h for h in handlers if not ours.search(str(h.get("command", "")))]
        if len(rest) == len(handlers):
            kept.append(group)
        elif rest:
            kept.append({**group, "hooks": rest})
    return kept


def update_settings(settings, install, version=None):
    hooks = settings.setdefault("hooks", {})
    for event in list(hooks):
        remaining = without_wiz(hooks[event])
        if remaining:
            hooks[event] = remaining
        elif hooks[event]:
            del hooks[event]
    if install:
        for event, (script, matcher, extra) in HOOKS.items():
            if event in NEW_EVENTS and (version is None or version < NEW_EVENTS_SINCE):
                continue
            handler = {"type": "command", "command": f"{HOOK_DIR}/{script}", "timeout": 5, **extra}
            group = {"matcher": matcher} if matcher else {}
            hooks.setdefault(event, []).append({**group, "hooks": [handler]})
    if not hooks:
        del settings["hooks"]
    return settings


def write_hooks(action, path, version_text=""):
    path = os.path.realpath(path)  # settings.json may be a symlink into dotfiles
    settings = {}
    mode = 0o600
    if os.path.exists(path):
        mode = os.stat(path).st_mode & 0o777
        with open(path, encoding="utf-8") as f:
            content = f.read()
        try:
            settings = json.loads(content) if content.strip() else {}
        except ValueError as err:
            sys.exit(f"{path} is not valid JSON ({err}). Fix it and run this again.")
    elif action == "remove":
        return
    match = re.search(r"(\d+)\.(\d+)\.(\d+)", version_text)
    version = tuple(map(int, match.groups())) if match else None
    update_settings(settings, action == "install", version)

    # Write a new file and swap it in, so a crash can't truncate the settings.
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".settings-")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.chmod(tmp, mode)
    os.replace(tmp, path)
    if action == "install" and (version is None or version < NEW_EVENTS_SINCE):
        needed = ".".join(map(str, NEW_EVENTS_SINCE))
        print("Note: the bulb will stay on when you interrupt Claude or the API fails,")
        print("and stay blue after you answer Claude.")
        print(f"Update Claude Code to {needed} or later and run install.sh again to fix that.")


def main(args):
    if args[:1] == ["sign"] and len(args) == 2:
        print(json.dumps(sign(json.loads(args[1]), os.environ["WIZ_SIGNING_KEY"]), separators=(",", ":")), end="")
    elif args[:1] == ["test"] and len(args) == 2:
        return test(args[1])
    elif args[:1] == ["hooks"] and len(args) in (3, 4) and args[1] in ("install", "remove"):
        write_hooks(*args[1:])
    else:
        sys.exit(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
