# RuneLite Multi community release

Status: approved by the user on 2 December 2026.

## Purpose and scope

Build a Linux desktop tool for people with multiple Jagex accounts to save their character sessions and launch normal RuneLite instances from one window. Initial authentication and later reauthentication happen in either the official native Jagex Launcher or Bolt. Bolt is optional. Users switch accounts during initial enrollment, but do not need to switch launchers for each subsequent launch while saved sessions remain valid.

The source project is the original private `runelite_multi.py`. The independent community project belongs at this repository. Do not modify the original installation or copy private account data into the repository.

Windows support, embedded login, automatic credential refresh, plugin development, managed developer clients, hot updates, and the local plugin manager are outside this release.

## Approaches

Adapt the existing Python/PySide6 application. Its character model, Secret Service storage, session checks and queued launches already address the user's workflow. Remove the development integration rather than hiding it. This is the recommended implementation choice; the user has confirmed Linux-only scope and explicitly required both launcher sources.

A new application framework would require rebuilding working desktop behavior without a requested benefit. Building a replacement authentication launcher would add an unrelated login lifecycle. Neither is proposed.

## User experience

The main window lists characters, their Jagex account grouping, capture time, last launch and session status. Retain selection, double-click launch, launch selected, launch all, check sessions and remove. Add settings for the RuneLite executable and additional credential-file locations. Show whether capture is enabled and explain that it observes the current user's launched clients and configured credential files.

Example layout:

```text
RuneLite Multi                                      Settings
Capture characters by pressing Play in Jagex Launcher or Bolt.
[Capture enabled]

[x] Character       Jagex account   Last launched   Session
[ ] Example One     A               -               Saved
[ ] Example Two     B               -               Saved

Launch selected   Launch all   Check sessions   Remove
```

Missing RuneLite, a locked/unavailable wallet, unreadable capture sources and expired sessions must produce actionable messages. Empty stores are normal first-run behavior. Existing sessions are not guaranteed to remain valid indefinitely.

## Capture from either launcher

Use the shared RuneLite session handoff as the primary capture mechanism: detect current-user RuneLite processes and their `JX_*` environment values, regardless of whether Jagex Launcher or Bolt started them. Validate that a character ID and session ID are present. Do not depend only on the original hard-coded `java`, `bash`, and `sh` process-name list. Do not read other users' processes. Missing permissions and disappearing processes are expected conditions.

Also discover RuneLite `credentials.properties` files in supported launcher locations. Cover the normal RuneLite home, Bolt native/XDG and Flatpak locations, and the official native Jagex Launcher locations. Honor XDG paths. Provide a user-selected file override for custom installations. Where a running RuneLite client supplies a custom Java user home, use that information to discover its credential-file location. Read files only; do not enable plaintext credential writing automatically or modify launcher profiles.

The official Linux beta is confirmed by Jagex's support page, but that page does not document credential-file paths. Verify the native launcher's actual paths and handoff from its distribution or an isolated installation during implementation. Do not label guessed paths as verified support. If a distribution does not persist RuneLite credentials, process capture remains necessary; file detection must not imply that every launcher always writes a credential file.

Keep source discovery separate from parsing and storage so fixture tests can represent both launchers without real accounts. Record a file as successfully processed only after successful storage; retry after temporary file or wallet failures. Handle process lifetime/reuse and avoid immediately re-adding a character removed during the same capture session.

## Storage and launching

Store session secrets in the Linux Secret Service using `secret-tool`. Store only character metadata and settings in private XDG application directories. Use a separate community application namespace so development and community installations cannot silently overwrite each other's saved data. Do not automatically migrate the original user's wallet entries.

Serialize mutations and use atomic metadata writes. Wallet failures must not appear as successful captures or removals. Keep UI work responsive while session requests run and prevent overlapping operations from racing on the store. Use a user-private instance lock shared by GUI and any mutating CLI commands.

Launch the configured RuneLite executable directly, without shell interpolation. Remove inherited `JX_*` credentials before setting the selected character's values. Keep the existing launch spacing and let clients survive closing the launcher. Account tokens must not appear in command-line arguments or application diagnostics. Avoid persisting unfiltered child output that might contain secrets.

The executable picker supports a normal installed RuneLite executable or AppImage. Do not bundle RuneLite, a Jagex launcher, or developer runtimes. Confirm the executable before launch and show useful startup failure information.

## Distribution and maintenance

Provide an installable Python package, a desktop launcher installation path, clean uninstall instructions, README onboarding for both launchers, troubleshooting, contribution guidance, and an MIT license for this project's code. MIT is the proposed default, not a separately requested license choice. Keep dependency licenses intact. Avoid redistributing the existing icon until its provenance is known; a simple original text-based project icon is sufficient.

Include only source and release documentation in distributable artifacts. Exclude account stores, credentials, logs, caches, virtual environments and local machine paths. Provide automated checks and a source/wheel build. Publishing to a remote repository or a package registry is outside this local build request.

## Verification and acceptance

Use synthetic credentials and temporary homes. Test both launcher capture fixtures, nondefault paths, missing/partial inputs, wallet failures and retries, metadata excluding secrets, session expiration/network errors, separate credential environments for two launched characters, queue/removal behavior and atomic storage. Check package contents and that no plugin-manager/dev launch references remain in product code or UI.

Run an isolated GUI smoke test and verify package installation and CLI entry points. Native Jagex Launcher discovery must be checked against evidence from the actual distribution; distinguish this from a successful live authenticated launch. Do not use the user's live sessions for automated tests. Report any live-login verification still outstanding.

The implementation is complete when the local project can be installed and opened, both capture sources are implemented and tested, ordinary RuneLite instances can be launched with isolated synthetic session environments, and sharing the source does not include personal data or development-launch dependencies.

## Sources

- Existing local application, inspected 2 December 2026.
- Jagex Linux beta FAQ: https://support.runescape.com/hc/en-gb/articles/48552961415697-Jagex-Launcher-Linux-Beta-FAQs (checked 2 December 2026). Confirms the official Linux launcher and RuneLite support; does not specify credential storage paths.

## Decisions left to implementation

Choose module boundaries, dependency constraints, CI details and exact settings controls. Establish native launcher paths from evidence, document supported layouts, and retain custom path overrides. No further product scope decisions are required beyond approval of this design.
