# Release verification

Verified locally on 2 December 2026 with Python 3.14.10 and PySide6 6.12.1.

- All 33 unittest cases passed against the source checkout.
- The same 33 tests passed against the built wheel in a separate virtual environment, with the working directory outside the repository.
- Source archive and wheel built successfully. A second wheel was built from the source archive.
- Installed CLI help/version commands worked. Desktop-entry installation and removal were exercised in a temporary XDG data directory, and `desktop-file-validate` accepted the entry.
- An offscreen three-character GUI rendered and was visually inspected. Qt tests cover first-run loading, selection and settings persistence.
- Two real subprocesses received different synthetic character/session environments with inherited JX values removed.
- Release contents were inspected for private account data, credentials, caches, virtual environments and machine-specific paths. No such files were included.

A fresh reviewer identified five material issues in the initial implementation. Regression tests reproduced them before fixes: old-process replay after restart, expired sibling sessions after reauthentication, removed-character rediscovery, a blocking FIFO credential path, and recovery from a malformed wallet entry. All now pass, along with a related cross-account wallet-recovery regression.

Process capture receipts are associated with individual characters and include a boot-qualified process identity in their fingerprint. Receipt fingerprints use only the relevant JX fields, not unrelated process environment values. Missing wallet entries reset only the affected characters' receipts. Session checks prefer the most recently captured working session and respect characters removed during the current app session.

## Remaining manual checks

A real authenticated Jagex login/game launch and actual Secret Service wallet interaction were not exercised. No real account credentials were used. The official launcher's handoff and executable path were verified by static inspection of its distribution; details are in `launcher-discovery.md`.

The CI configuration includes Python 3.10, 3.12 and 3.14, but only Python 3.14 was run locally. A remote CI run requires publishing the repository and was not performed. The release remains alpha pending live-account verification on the intended desktops.
