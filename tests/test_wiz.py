"""Run with: python3 -m unittest discover tests

Installs into a temporary HOME and talks to a simulated bulb on
127.0.0.1:38899, so it needs no hardware and leaves your settings alone.
"""

import json
import os
import pathlib
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))
import wiz  # noqa: E402

KEY = "00112233445566778899aabbccddeeff"


class FakeBulb:
    def __init__(self, signed=False):
        self.signed = signed
        self.writes = []
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 38899))
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        while True:
            data, addr = self.sock.recvfrom(4096)
            if data == b"quit":
                return
            message = json.loads(data)
            params = message["params"]
            body = {"result": {"success": True}}
            if message["method"] == "setPilot":
                if self.signed and "sigTs" not in params:
                    body = {"error": {"code": -32602, "message": "Invalid params"}}
                elif self.signed and wiz.sign(message, KEY, params["sigTs"])["hmac"] != message["hmac"]:
                    body = {"error": {"code": -32605, "message": "Security error"}}
                else:
                    self.record({k: v for k, v in params.items() if k != "sigTs"})
            self.sock.sendto(json.dumps({"method": message["method"], **body}).encode(), addr)

    def record(self, write):
        if not self.writes or self.writes[-1] != write:  # commands are sent twice
            self.writes.append(write)

    def close(self):
        self.sock.sendto(b"quit", ("127.0.0.1", 38899))
        self.thread.join()
        self.sock.close()


ON = {"state": True, "temp": 2700, "dimming": 80}
OFF = {"state": False}
BLUE = {"state": True, "r": 0, "g": 100, "b": 255, "dimming": 100}
GREEN = {"state": True, "r": 0, "g": 255, "b": 0, "dimming": 100}


class WizTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="wiz home ")
        self.addCleanup(tmp.cleanup)
        self.home = pathlib.Path(tmp.name)
        self.hooks = self.home / ".claude/hooks/wiz"
        self.settings = self.home / ".claude/settings.json"
        bin_dir = self.home / "bin"
        bin_dir.mkdir()
        self.claude = bin_dir / "claude"
        self.set_claude_version("2.1.358")
        self.env = {"HOME": str(self.home), "PATH": f"{bin_dir}:{os.environ['PATH']}"}

    def set_claude_version(self, version):
        self.claude.write_text(f"#!/bin/sh\necho '{version} (Claude Code)'\n")
        self.claude.chmod(0o755)

    def bulb(self, **kwargs):
        bulb = FakeBulb(**kwargs)
        self.addCleanup(bulb.close)
        return bulb

    def run_script(self, path, stdin="", check=True):
        result = subprocess.run([str(path)], input=stdin, env=self.env, text=True, capture_output=True)
        if check:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def install(self, stdin="127.0.0.1\n", **kwargs):
        return self.run_script(ROOT / "install.sh", stdin, **kwargs)

    def hook(self, name, **event):
        event = {"session_id": "abc", "hook_event_name": "Test", **event}
        if "agent_id" in event:  # Claude Code puts this before the event name
            event["hook_event_name"] = event.pop("hook_event_name")
        result = self.run_script(self.hooks / f"{name}.sh", json.dumps(event))
        self.assertEqual((result.stdout, result.stderr), ("", ""), "hooks must be silent")

    def read_settings(self):
        return json.loads(self.settings.read_text())


class InstallTest(WizTest):
    def test_install_and_uninstall_leave_other_hooks_alone(self):
        self.bulb()
        mine = {"type": "command", "command": "~/bin/wizard.sh"}
        old_wiz = {"type": "command", "command": "~/.claude/hooks/wiz/wiz-off.sh", "timeout": 5}
        original = {"model": "opus", "hooks": {"Stop": [{"hooks": [mine]}]}}
        self.settings.parent.mkdir()
        session_start = {"matcher": "startup", "hooks": [{**old_wiz, "command": "~/.claude/hooks/wiz/wiz-on.sh"}]}
        self.settings.write_text(
            json.dumps(
                {
                    "model": "opus",
                    "hooks": {"SessionStart": [session_start], "Stop": [{"hooks": [mine, old_wiz]}]},
                }
            )
        )
        self.install()
        self.install("\n")  # keeps the configured IP, and doesn't duplicate hooks

        installed = self.read_settings()["hooks"]
        self.assertEqual(set(installed), set(wiz.HOOKS))
        self.assertEqual(installed["Stop"], [{"hooks": [mine]}, {"hooks": [old_wiz]}])
        for event in set(wiz.HOOKS) - {"Stop"}:
            self.assertEqual(len(installed[event]), 1, event)
        self.assertNotIn("matcher", installed["UserPromptSubmit"][0])

        self.run_script(ROOT / "uninstall.sh")
        self.assertEqual(self.read_settings(), original)
        self.assertFalse(self.hooks.exists())

    def test_skips_events_older_versions_do_not_know(self):
        self.bulb()
        self.set_claude_version("2.1.300")
        self.assertIn("Update Claude Code", self.install().stdout)
        self.assertFalse(wiz.NEW_EVENTS & set(self.read_settings()["hooks"]))

    def test_upgrade_keeps_ip_and_backs_up_customized_scripts(self):
        self.bulb()
        self.hooks.mkdir(parents=True)
        (self.hooks / "wiz-send.sh").write_text('#!/bin/bash\nWIZ_IP="${WIZ_BULB_IP:-127.0.0.1}"\n')
        (self.hooks / "wiz-on.sh").write_text("# purple\n")
        self.install("\n")
        self.assertIn("127.0.0.1", (self.hooks / "wiz.conf").read_text())
        self.assertEqual((self.hooks / "wiz-on.sh.bak").read_text(), "# purple\n")

    def test_invalid_input_changes_nothing(self):
        self.assertNotEqual(self.install("1.2.3.4; rm -rf /\n", check=False).returncode, 0)
        self.assertFalse(self.hooks.exists())

    def test_invalid_settings_are_not_overwritten(self):
        self.bulb()
        self.settings.parent.mkdir()
        self.settings.write_text("{oops")
        result = self.install(check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not valid JSON", result.stderr)
        self.assertEqual(self.settings.read_text(), "{oops")

    def test_signed_firmware(self):
        bulb = self.bulb(signed=True)
        output = self.install(f"127.0.0.1\n{'ff' * 16}\n{KEY}\n").stdout
        self.assertIn("only accepts signed commands", output)
        self.assertIn("rejected the signing key", output)
        self.assertEqual(stat.S_IMODE((self.hooks / "wiz.conf").stat().st_mode), 0o600)
        bulb.writes.clear()
        self.hook("wiz-on")
        time.sleep(0.2)
        self.assertEqual(bulb.writes, [ON])


class HookTest(WizTest):
    def setUp(self):
        super().setUp()
        self.fake = self.bulb()
        self.install()
        time.sleep(0.1)
        self.fake.writes.clear()

    def flash(self, before, during=None):
        self.hook(before)
        flash = subprocess.Popen([str(self.hooks / "wiz-complete.sh")], env=self.env)
        time.sleep(0.5)
        if during:
            self.hook(during)
        flash.wait()
        time.sleep(0.1)
        return self.fake.writes

    def test_hooks_do_not_wait_for_the_bulb(self):
        start = time.monotonic()
        self.hook("wiz-on")
        self.assertLess(time.monotonic() - start, 0.5)

    def test_resumes_only_when_the_waiting_session_continues(self):
        big = [{"tool_name": "Bash", "tool_response": '"agent_id" "session_id": "x"' * 50000}]
        self.hook("wiz-resume", tool_calls=big)  # not blue, so nothing to do
        self.hook("wiz-notify")
        self.hook("wiz-resume", session_id="other", tool_calls=big)
        self.hook("wiz-resume", agent_id="sub", tool_calls=big)
        time.sleep(0.1)
        self.assertEqual(self.fake.writes, [BLUE])
        self.hook("wiz-resume", tool_calls=big)
        time.sleep(0.1)
        self.assertEqual(self.fake.writes, [BLUE, ON])

    def test_resumes_after_a_flash(self):
        self.flash("wiz-notify")
        self.hook("wiz-resume")
        time.sleep(0.1)
        self.assertEqual(self.fake.writes, [BLUE, GREEN, BLUE, ON])

    def test_flash_returns_to_working(self):
        self.assertEqual(self.flash("wiz-on"), [ON, GREEN, ON])

    def test_flash_returns_to_waiting(self):
        self.assertEqual(self.flash("wiz-notify"), [BLUE, GREEN, BLUE])

    def test_flash_does_not_turn_the_light_back_on_after_stop(self):
        self.assertEqual(self.flash("wiz-on", during="wiz-off"), [ON, GREEN, OFF])


class SignTest(unittest.TestCase):
    def test_known_answer(self):
        # From pywizlight's test_signing.py.
        signed = wiz.sign({"method": "setPilot", "params": {"state": True}}, KEY, 1790441723)
        self.assertEqual(signed["hmac"], "vARMv4JpVsxYabcBovABd25ISBzYT8+71v0CUtpU1sg=")


if __name__ == "__main__":
    unittest.main()
