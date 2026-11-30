# update-prompt: a daily update check for Omarchy

Once a day, `update-prompt` checks whether system updates are waiting on your [Omarchy](https://omarchy.org)
machine. If there are, it asks in a small dialog whether you'd like to install them:

- **Install now** opens Omarchy's own updater (`omarchy-update`) in a floating terminal, where you type your
  password. Nothing is installed without it.
- **Not now** (or closing the dialog) means it asks again tomorrow.

![The dialog update-prompt shows when updates are waiting (here its test version, with sample packages)](docs/dialog.png)

Security fixes only protect you once they're installed; this makes sure you're asked, without having to remember.

## How it works

A systemd user timer starts `update-prompt` ten minutes after you log in, and then every hour. The program itself
checks only once a day and asks at most once a day; the hourly runs just catch the first moment the machine is on
and unlocked. It looks at the official repositories with `checkupdates` (which uses a temporary database and never
touches your system's) and at AUR packages with `yay -Qua`. It stays quiet while the screen is locked, while an
update is already running, and when the check fails (for example when you're offline); the next hourly run then
tries again.

It runs as you, not as root, and systemd keeps a log of every run:

```bash
journalctl --user -u update-prompt
```

## Requirements

Omarchy (it uses `hyprland-dialog`, `checkupdates` from `pacman-contrib`, `yay` and Omarchy's update terminal, all
part of a standard Omarchy install) and Python 3.

## Install

```bash
git clone https://github.com/onno-schuit/omarchy-update-prompt.git
cd omarchy-update-prompt
mkdir -p ~/.local/bin ~/.config/systemd/user
install -m 755 update-prompt ~/.local/bin/update-prompt
cp update-prompt.service update-prompt.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now update-prompt.timer
```

## Check

```bash
update-prompt --check                                        # list waiting updates, install nothing
systemctl --user list-timers --no-pager update-prompt.timer  # when it runs next (the NEXT column)
update-prompt --test-dialog                                  # show the dialog with sample entries, install nothing
update-prompt --now                                          # ask right away, if updates are waiting
```

`update-prompt --test-install` shows the same dialog, but there "Install now" really opens `omarchy-update`
(which asks "Continue?" before it does anything).

The date of the last check is kept in `~/.local/state/update-prompt/last-asked`; delete it to be asked again today.

## Remove

```bash
systemctl --user disable --now update-prompt.timer
rm ~/.local/bin/update-prompt ~/.config/systemd/user/update-prompt.service ~/.config/systemd/user/update-prompt.timer
systemctl --user daemon-reload
rm -rf ~/.local/state/update-prompt
```

## Tests

```bash
python3 tests/test_update_prompt.py
```

The tests replace `checkupdates`, `yay`, the dialog and the update terminal with stand-ins, so nothing real runs.
They cover every line of `update-prompt`.

## About this repository

This is the code that goes with a short video on setting up a daily update check for Omarchy. It's published as is,
for you to use and adapt; issues and pull requests are welcome, but there's no promise of support.

## License

MIT, see [LICENSE](LICENSE).
