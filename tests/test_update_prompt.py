#!/usr/bin/env python3
"""Cases for update-prompt: when it asks, what it shows, what each answer does.

Run: python3 tests/test_update_prompt.py
A fake `run` stands in for checkupdates, yay, pgrep, hyprland-dialog and the update terminal; nothing real runs.
"""

import datetime
import importlib.machinery
import importlib.util
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "update-prompt")
FAILED = []
TODAY = datetime.date(2026, 11, 24)


def check(name, expected, got):
    ok = expected == got
    print("%s %s (expected %r, got %r)" % ("ok   " if ok else "FAIL ", name, expected, got))
    if not ok:
        FAILED.append(name)


def load(state):
    os.environ["UPDATE_PROMPT_STATE"] = state
    loader = importlib.machinery.SourceFileLoader("up", SCRIPT)
    spec = importlib.util.spec_from_loader("up", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class Fake:
    def __init__(self, repo=(0, "chrome 1 -> 2\nlinux 1 -> 2\n"), aur=(0, ""), locked=False, updating=False,
                 answer="Not now"):
        self.repo, self.aur, self.locked, self.updating, self.answer = repo, aur, locked, updating, answer
        self.calls = []

    def __call__(self, cmd, timeout=300):
        self.calls.append(cmd[0])
        if cmd[0] == "checkupdates":
            return self.repo
        if cmd[0] == "yay":
            return self.aur
        if cmd[0] == "pgrep":
            hit = (cmd[-1] == "hyprlock" and self.locked) or ("omarchy-update" in cmd[-1] and self.updating)
            return (0 if hit else 1), ""
        if cmd[0] == "hyprland-dialog":
            self.dialog_text = cmd[cmd.index("--text") + 1]
            self.buttons = cmd[cmd.index("--buttons") + 1]
            return 0, self.answer + "\n"
        if cmd[0] == "hyprctl":
            opened = getattr(self, "launched", None) is not None and not getattr(self, "never_appears", False)
            return 0, ('[{"class": "org.omarchy.terminal"}]' if opened else '[{"class": "foot"}]')
        return 1, ""

    def launch(self, cmd):
        self.calls.append(cmd[0])
        self.launched = cmd[1:]
        return True


def up_main(up, argv, today, fake):
    """Run update-prompt's main with the fake standing in for both run and the detached launcher."""
    real_install = up.install
    up.install = lambda run: real_install(run, launch=fake.launch, wait=1.0, sleep=lambda s: None)
    try:
        return up.main(argv, today, fake)
    finally:
        up.install = real_install


def main():
    with tempfile.TemporaryDirectory() as state:
        up = load(state)

        f = Fake(answer="Install now")
        check("updates pending, yes: exit 0", 0, up_main(up, ["x"], TODAY, f))
        check("  dialog shown", True, "hyprland-dialog" in f.calls)
        check("  buttons are install / later", "Install now;Not now", f.buttons)
        check("  dialog lists the packages", True, "chrome 1 -> 2" in f.dialog_text and "2 updates" in f.dialog_text)
        check("  yes runs omarchy-update in the floating terminal", ["omarchy-update"], f.launched)

        f = Fake()
        check("asked once today: no second dialog", 0, up_main(up, ["x"], TODAY, f))
        check("  nothing checked again today", [], f.calls)

        f = Fake(answer="Not now")
        up_main(up, ["x", "--now"], TODAY, f)
        check("--now asks again the same day", True, "hyprland-dialog" in f.calls)
        check("  'Not now' installs nothing", False, "omarchy-launch-floating-terminal-with-presentation" in f.calls)

        f = Fake(answer="")
        up_main(up, ["x"], TODAY + datetime.timedelta(days=1), f)
        check("next day: asks again", True, "hyprland-dialog" in f.calls)
        check("  dialog closed without a choice installs nothing", False,
              "omarchy-launch-floating-terminal-with-presentation" in f.calls)

    with tempfile.TemporaryDirectory() as state:
        up = load(state)
        f = Fake(repo=(2, ""))
        check("nothing pending: exit 0", 0, up_main(up, ["x"], TODAY, f))
        check("  no dialog", False, "hyprland-dialog" in f.calls)
        check("  today's check counts as done (once a day)", True, up.asked_today(TODAY))
        f = Fake()
        up_main(up, ["x"], TODAY, f)
        check("  no second check later that day", [], f.calls)

    with tempfile.TemporaryDirectory() as state:
        up = load(state)
        f = Fake(repo=(1, ""))
        check("check failed: exit 1, retried next hour", 1, up_main(up, ["x"], TODAY, f))
        check("  not marked as asked", False, up.asked_today(TODAY))

        f = Fake(locked=True)
        up_main(up, ["x"], TODAY, f)
        check("screen locked: no check, no dialog", ["pgrep"], f.calls)
        check("  not marked as asked", False, up.asked_today(TODAY))

        f = Fake(updating=True)
        up_main(up, ["x"], TODAY, f)
        check("update already running: no dialog", False, "hyprland-dialog" in f.calls)

        f = Fake(repo=(2, ""), aur=(0, "aws-session-manager-plugin 1 -> 2\n"), answer="Not now")
        up_main(up, ["x"], TODAY, f)
        check("AUR-only update is offered too", True, "(AUR)" in f.dialog_text)

    with tempfile.TemporaryDirectory() as state:
        up = load(state)
        many = "\n".join("pkg%d 1 -> 2" % i for i in range(40))
        text = up.message(many.splitlines())
        check("long list is cut after 15", True, "pkg14" in text and "pkg15" not in text)
        check("  with the rest counted", True, "and 25 more" in text)
        check("one update: singular", True, up.message(["a 1 -> 2"]).startswith("1 update waiting"))

        f = Fake()
        check("--check prints and asks nothing", 0, up_main(up, ["x", "--check"], TODAY, f))
        check("  no dialog for --check", False, "hyprland-dialog" in f.calls)

        # a second prompt while one is open
        import fcntl
        os.makedirs(state, exist_ok=True)
        held = open(os.path.join(state, "lock"), "w")
        fcntl.flock(held, fcntl.LOCK_EX)
        f = Fake()
        check("another prompt open: exit 0", 0, up_main(up, ["x", "--now"], TODAY, f))
        check("  no second dialog", False, "hyprland-dialog" in f.calls)
        held.close()

    import re
    pattern = r"bin/omarchy-update( |$)"
    check("busy pattern matches omarchy-update", True,
          bool(re.search(pattern, "bash /usr/share/omarchy/bin/omarchy-update -y")))
    check("busy pattern ignores the bar's omarchy-update-available", False,
          bool(re.search(pattern, "bash /usr/share/omarchy/bin/omarchy-update-available")))

    with tempfile.TemporaryDirectory() as state:
        up = load(state)
        f = Fake(answer="Install now")
        up_main(up, ["x", "--test-dialog"], TODAY, f)
        check("--test-dialog shows the dialog", True, "hyprland-dialog" in f.calls)
        check("  and never installs", False, "omarchy-launch-floating-terminal-with-presentation" in f.calls)
        check("  and does not count as today's check", False, up.asked_today(TODAY))
        check("  counts only its sample packages, not its note", True,
              f.dialog_text.startswith("6 updates waiting"))
        check("  still says nothing will be installed", True, "nothing will be installed" in f.dialog_text)

    with tempfile.TemporaryDirectory() as state:
        up = load(state)
        text = up.message(["linux-omarchy-headers 7.2.15-1 -> 7.2.15-4", "chrome 1 -> 2"])
        check("no dialog line wider than 60 characters", 0, sum(len(l) > 60 for l in text.split("\n")))
        check("  the full closing sentence is there", True,
              "nothing is installed without it." in text.replace("\n", " "))
        check("  package lines are kept whole", True, "linux-omarchy-headers 7.2.15-1 -> 7.2.15-4" in text.split("\n"))

    with tempfile.TemporaryDirectory() as state:
        up = load(state)
        f = Fake(answer="Install now")
        check("--test-install, yes: exit 0", 0, up_main(up, ["x", "--test-install"], TODAY, f))
        check("  opens omarchy-update in the floating terminal", ["omarchy-update"], getattr(f, "launched", None))
        f = Fake(answer="Not now")
        up_main(up, ["x", "--test-install"], TODAY, f)
        check("--test-install, not now: nothing opened", False,
              "omarchy-launch-floating-terminal-with-presentation" in f.calls)
        check("  not counted as today's check", False, up.asked_today(TODAY))

    with tempfile.TemporaryDirectory() as state:
        up = load(state)
        f = Fake(answer="Install now")
        f.never_appears = True
        check("terminal never appears: reported as failure", 1, up_main(up, ["x", "--test-install"], TODAY, f))
        f = Fake(answer="Install now")
        check("launcher is never waited for (terminal stays open): success", 0,
              up_main(up, ["x", "--test-install"], TODAY, f))

    print("%d failed" % len(FAILED))
    return 1 if FAILED else 0


def real_commands():
    """run(), launch_detached() and the script's own entry point with real (harmless) processes:
    true, false, sleep, a missing program, and fake checkupdates and yay on PATH. Never the real
    package tools, the dialog or the update terminal."""
    import contextlib
    import io
    import subprocess
    with tempfile.TemporaryDirectory() as state:
        up = load(state)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            check("run: a command's exit code and output", (0, "hi\n"), up.run(["sh", "-c", "echo hi"]))
            check("run: exit 1 of another command is not reported", (1, ""), up.run(["false"]))
            check("run: a missing program gives (None, '')", (None, ""), up.run(["/nonexistent/update-prompt-x"]))
            check("run: a hung command gives (None, '')", (None, ""), up.run(["sleep", "5"], timeout=0.2))
            check("run: an unusual exit code passes on", (3, ""), up.run(["sh", "-c", "echo bad >&2; exit 3"]))
        text = err.getvalue()
        check("  the missing program and the timeout are reported", True,
              "/nonexistent/update-prompt-x:" in text and "sleep:" in text)
        check("  exit 3 is reported with its stderr", True, "sh exit 3: bad" in text)
        check("  exit 1 of false is not", False, "false exit" in text)

        bindir = os.path.join(state, "bin")
        os.makedirs(bindir)
        for name, body in (("checkupdates", 'echo "boom" >&2; exit 1'),):
            path = os.path.join(bindir, name)
            with open(path, "w") as handle:
                handle.write("#!/bin/sh\n%s\n" % body)
            os.chmod(path, 0o755)
        old_path = os.environ["PATH"]
        os.environ["PATH"] = bindir + ":" + old_path
        try:
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                check("run: checkupdates exit 1 (failed) is returned", 1, up.run(["checkupdates", "--nocolor"])[0])
            check("  and reported", True, "checkupdates exit 1: boom" in err.getvalue())
        finally:
            os.environ["PATH"] = old_path

        f = Fake(repo=(0, "chrome 1 -> 2\n"), aur=(1, ""))
        check("pending: a failing yay leaves the official updates", ["chrome 1 -> 2"], up.pending(f))

        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            check("launch_detached: starts a program without waiting", True, up.launch_detached(["true"]))
            check("launch_detached: a missing program gives False", False,
                  up.launch_detached(["/nonexistent/update-prompt-terminal"]))
        check("  and says why", True, "/nonexistent/update-prompt-terminal:" in err.getvalue())

        check("terminal_open: hyprctl output that is not JSON counts as closed", False,
              up.terminal_open(lambda cmd, timeout=5: (0, "not json")))
        check("terminal_open: hyprctl failing counts as closed", False,
              up.terminal_open(lambda cmd, timeout=5: (1, "")))
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            check("install: a launcher that does not start is a failure", False,
                  up.install(Fake(), launch=lambda cmd: False, wait=1.0, sleep=lambda s: None))
            check("install: a terminal that never shows is a failure", False,
                  up.install(lambda cmd, timeout=5: (0, "[]"), launch=lambda cmd: True, wait=0.5, sleep=lambda s: None))
        check("  that one is reported", True, "did not appear within" in err.getvalue())

        # The script itself, as the timer starts it, with --check: fake checkupdates and yay on PATH.
        for name, body in (("checkupdates", "echo 'linux 1 -> 2'; exit 0"), ("yay", "echo 'aur-pkg 1 -> 2'; exit 0")):
            path = os.path.join(bindir, name)
            with open(path, "w") as handle:
                handle.write("#!/bin/sh\n%s\n" % body)
            os.chmod(path, 0o755)
        env = dict(os.environ, PATH=bindir + ":" + old_path, UPDATE_PROMPT_STATE=state, HOME=state)
        out = subprocess.run([sys.executable, SCRIPT, "--check"], env=env, capture_output=True, text=True, timeout=30)
        check("script --check: exit 0", 0, out.returncode)
        check("  lists official and AUR updates", "linux 1 -> 2\naur-pkg 1 -> 2 (AUR)\n", out.stdout)
        for name, code in (("checkupdates", 2), ("yay", 1)):    # 2: none pending; yay -Qua: 1 with none
            with open(os.path.join(bindir, name), "w") as handle:
                handle.write("#!/bin/sh\nexit %d\n" % code)
        out = subprocess.run([sys.executable, SCRIPT, "--check"], env=env, capture_output=True, text=True, timeout=30)
        check("script --check, nothing pending: says so", "no updates\n", out.stdout)
        with open(os.path.join(bindir, "checkupdates"), "w") as handle:
            handle.write("#!/bin/sh\nexit 1\n")
        out = subprocess.run([sys.executable, SCRIPT, "--check"], env=env, capture_output=True, text=True, timeout=30)
        check("script --check, check failed: exit 1", (1, "check failed\n"), (out.returncode, out.stdout))


if __name__ == "__main__":
    real_commands()
    sys.exit(main())
