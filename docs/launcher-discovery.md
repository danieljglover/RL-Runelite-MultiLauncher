# Launcher discovery evidence

Checked on 2 December 2026 against the official Linux x86_64 AppImage linked from the [OSRS download page](https://osrs.runescape.com/download).

- Distribution version: **Jagex Launcher 0.1.8**, from its packaged `package.json`.
- Artifact SHA-256: `f3a6527c823022f0c7ac1448ad90a5a5f5122816ac4b78cc0e3a3ff67391984b`.
- Download: https://rs-launcher-updates.runescape.com/production/linux/x64/latest/jagex-launcher-beta-linux-x86_64.AppImage
- Method: extract the AppImage and inspect its packaged `resources/app.asar`; no user login or launcher configuration changes.

The packaged game service passes `JX_SESSION_ID`, `JX_CHARACTER_ID` and `JX_DISPLAY_NAME` in the RuneLite child's environment. This is the capture contract used by RuneLite Multi. The application's name is `Jagex Launcher`, and the Linux game-path helper builds the managed executable path as `$XDG_DATA_HOME/Jagex Launcher/games/runelite/RuneLite.AppImage`, falling back to `~/.local/share` when XDG_DATA_HOME is unset.

The native launcher does not define its own RuneLite `credentials.properties` path in that launch implementation and does not set a different Java home by default. [RuneLite's source](https://github.com/runelite/runelite/blob/master/runelite-client/src/main/java/net/runelite/client/RuneLite.java) defines its data directory as `.runelite` beneath Java's `user.home`. Therefore the default file candidate for native launches is `~/.runelite/credentials.properties`; it is a RuneLite file, not the launcher's authentication store. Process capture is preferred because that file may not exist.

The existing private tool supplied the Flatpak Bolt path. The community version also checks Bolt's native XDG data location and discovers explicit `-Duser.home` values on running RuneLite commands. Users can add credential files for other layouts. Fixture tests exercise those layouts and synthetic native-launcher handoffs.

## Verification limits

Static distribution inspection establishes the launch handoff and managed executable location. It does not establish successful game authentication on every desktop, architecture or sandbox configuration. Automated tests verify capture, persistence and child environments with synthetic credentials, including real subprocess launches. No real Jagex credentials were read or used during implementation.

Before announcing a stable release, manually capture and launch characters from two Jagex accounts using the native launcher on a supported desktop, then repeat with Bolt if both are installed. Test expiry and recapture. Never commit the resulting account metadata, wallet contents or credentials. Version 0.1.0 is marked alpha until this live-account check is completed.
