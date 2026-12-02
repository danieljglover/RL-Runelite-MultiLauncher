# RuneLite Multi

Launch RuneLite characters from multiple Jagex accounts in one Linux desktop window.

Capture each account once through **Jagex Launcher or Bolt**, then select the saved characters you want to play. You do not need to keep switching launcher accounts for each launch while their saved sessions remain valid. Bolt is optional.

This is an independent community tool. It is not developed or endorsed by Jagex or RuneLite. It starts your installed RuneLite client and does not bundle a game client.

## Requirements

- Linux desktop, Python 3.10 or newer, and a working RuneLite executable or AppImage.
- The official native [Jagex Launcher for Linux](https://osrs.runescape.com/download), or [Bolt](https://codeberg.org/Adamcake/Bolt), for authentication.
- `secret-tool` and an unlocked Secret Service wallet, such as GNOME Keyring or a KWallet installation providing Secret Service.
- PySide6, installed automatically with this package.

On Debian/Ubuntu, the usual prerequisites are:

```sh
sudo apt install python3-venv libsecret-tools libegl1 libopengl0
```

Other distributions package `secret-tool` under libsecret or libsecret tools. If your desktop does not provide a wallet service, configure one before capturing characters. AppImage support is a requirement of your RuneLite installation; verify RuneLite starts normally first.

## Install from source

Download and extract the source, or clone this repository, then open a terminal in its directory:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/runelite-multi --install-desktop
.venv/bin/runelite-multi
```

The application-menu entry uses this virtual environment. Keep the directory in place, or reinstall the entry after moving it. Installation does not require root, apart from installing system prerequisites.

A locally built wheel can also be installed with `pip install /path/to/rl_runelite_multilauncher-0.1.0-py3-none-any.whl` inside a virtual environment. No package-registry publication is assumed.

## Save your characters

1. Open RuneLite Multi. In **Settings**, check the RuneLite executable. The app detects the native Jagex Launcher's managed RuneLite AppImage when present. You can choose another RuneLite installation.
2. Leave **Capture enabled** checked. Sign into an account in Jagex Launcher or Bolt and press Play to launch RuneLite. Leave the client open until its character appears in RuneLite Multi.
3. Use **Check sessions** to find other characters available to the captured session.
4. Switch to your next Jagex account in your launcher and repeat the capture. Account switching is needed for enrollment, not for each later launch.
5. Tick the characters you want and click **Launch selected**, or double-click one row. **Launch all** queues every saved character. Launches are spaced four seconds apart.

**Cancel queued** stops pending launches. Closing RuneLite Multi discards pending launches and leaves running clients open. **Remove** deletes selected saved characters and their community wallet entries; their running clients are unaffected.

Session expiry or launcher logout can make a saved session unusable. Press Play again in the appropriate launcher to capture a fresh session. The app does not automate login, request your password, or refresh expired sessions itself.

## Capture sources

The preferred method reads the `JX_*` session handoff from your running RuneLite processes. It works with the native Jagex Launcher and Bolt and does not require writing credentials to disk.

The app also watches these files when they exist:

| Installation | Credential file |
| --- | --- |
| Native Jagex Launcher / normal RuneLite | `~/.runelite/credentials.properties` |
| Native Bolt | `$XDG_DATA_HOME/bolt-launcher/.runelite/credentials.properties` |
| Flatpak Bolt | `~/.var/app/com.adamcake.Bolt/data/bolt-launcher/.runelite/credentials.properties` |

`XDG_DATA_HOME` defaults to `~/.local/share`. A running RuneLite client's explicit Java `user.home` is also checked. Add other absolute credential-file paths in Settings for custom installations. These files are optional and are not necessarily created by a normal launch. RuneLite Multi does not enable plaintext credential writing or alter launcher configuration.

The official native launcher normally uses RuneLite's standard home rather than a separate launcher credential file. Its browser authentication database is not read. The Wine-based Jagex Launcher is outside the verified layouts for this release; custom file paths may work, but native support is the intended path.

[Discovery evidence and compatibility limits](docs/launcher-discovery.md) describe what was checked against Jagex Launcher 0.1.8.

## Privacy and stored data

Session tokens stay in your desktop Secret Service wallet under the application attribute `runelite-multi-community`. They are passed to RuneLite through its environment, never command-line arguments. Like other applications running as your user, this tool cannot protect sessions from malicious software with access to your user account.

The app writes metadata and settings to `$XDG_DATA_HOME/runelite-multi-community/accounts.json`. That file contains character names and IDs, timestamps, source paths, capture fingerprints and settings, but no session tokens. The directory is private to your user. Do not attach this file to a public bug report without removing personal details.

No telemetry is sent. **Check sessions** contacts Jagex's account service using the saved session. Child stdout/stderr is discarded to avoid collecting credential-bearing output; RuneLite can still write its own normal logs.

The community app uses a separate storage namespace from earlier private versions. It does not import their accounts automatically. Capture your accounts again in this app.

## Troubleshooting

Run `.venv/bin/runelite-multi --doctor` to check dependencies and default paths without reading account credentials.

- **No character appears:** keep RuneLite open, verify Capture enabled, and check that the client runs as your current Linux user. Restricted `/proc` mounts or sandboxing can block capture. Use an existing credential file through Settings if needed. Do not run this application as root.
- **Wallet error:** install `secret-tool`, start your desktop Secret Service provider, and unlock the wallet. Click Reload wallet after fixing access. Temporary capture failures are retried.
- **No saved session:** capture the character again after restoring wallet access.
- **Expired session:** launch the character again from Jagex Launcher or Bolt, then use Check sessions.
- **RuneLite exits immediately:** run the chosen RuneLite executable normally and check its permissions, architecture and AppImage dependencies. The UI reports early process exits; a successful process start does not prove game login succeeded.
- **Cannot read saved data:** back up `accounts.json` before repairing or moving it aside. The app refuses to overwrite invalid metadata.
- **A removed character returns:** removing it suppresses process capture until the app restarts. A still-running authenticated client or a configured credential file can enroll it again in a later capture session.
- **Already running:** close the other instance using the same data directory. Stale lock files are harmless; the lock is held by the process, not by file existence.

## Uninstall

Remove characters through the app first if you also want to delete their wallet entries. Then:

```sh
.venv/bin/runelite-multi --uninstall-desktop
.venv/bin/python -m pip uninstall rl-runelite-multilauncher
```

Uninstall keeps saved data unless you remove it yourself. After closing the app, you may remove only the `runelite-multi-community` data directory if no longer needed. Existing RuneLite profiles and launcher installations are separate.

## Development and verification

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e . build
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -v
.venv/bin/python -m build
```

Tests use synthetic sessions, temporary directories and a fake wallet. They do not access real accounts. Source and wheel artifacts are written to `dist/`. The GitHub workflow runs tests and builds artifacts when this repository is pushed; it does not publish them.

See [release verification](docs/verification.md) for tested behavior and remaining manual checks, and [CONTRIBUTING.md](CONTRIBUTING.md) for contribution guidance. Project code and the original project icon are available under the [MIT license](LICENSE). PySide6/Qt and other dependencies retain their own licenses.
