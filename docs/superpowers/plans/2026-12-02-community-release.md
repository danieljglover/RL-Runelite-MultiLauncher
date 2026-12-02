# Community release implementation plan

> **For agentic workers:** Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Deliver the approved Linux community launcher locally.

**Architecture:** Separate session discovery, private persistence, launching and Qt UI. Keep the existing workflow with a normal RuneLite executable and no developer runtime.

**Tech Stack:** Python 3.10+, PySide6, Linux Secret Service, unittest, setuptools.

**Spec:** ../specs/2026-12-02-community-release-design.md

## Global constraints

- Linux only; official native Jagex Launcher and Bolt are supported sources.
- No real credentials in tests or repository; do not modify the original installation.
- ASCII dash punctuation; no developer launch integration.
- Private XDG storage and separate community namespace.

## Review focus

- Failed wallet writes must be retried rather than losing captures (task 2).
- Process reuse and custom Java home must not hide sessions (task 1).
- Removed or queued characters must not be launched unexpectedly (task 3).
- Corrupt metadata must not be overwritten during startup (task 2).
- Built artifacts must install outside the source tree (task 4).

## Task 1: Discover launcher sessions

Files: src/runelite_multi/capture.py, tests/test_capture.py, docs/launcher-discovery.md.
Interface: credential_paths(home, environ, extra), parse_properties(text), CaptureScanner.scan() returning source-tagged JX mappings; accept/reject captures only after persistence.

- [ ] Write fixture tests for both launcher layouts, custom homes, partial files, process ownership and process identity reuse.
- [ ] Run unittest and observe missing behavior.
- [ ] Inspect official distribution and implement discovery using verified paths plus explicit overrides.
- [ ] Run discovery tests and record distribution evidence.

## Task 2: Store and launch characters

Files: src/runelite_multi/core.py, tests/test_core.py.
Interfaces: Paths.current(), SecretStore.get/put/delete, Store.load/capture/remove/check_sessions/save, launch(account, executable), instance_lock(paths).

- [ ] Write tests for wallet failure/retry, malformed metadata, secret-free metadata, expiration, separate child environments and lock contention.
- [ ] Run the tests before implementation.
- [ ] Implement private atomic persistence and safe child launch, serializing all store operations in one worker.
- [ ] Run the complete suite.

## Task 3: Desktop app

Files: src/runelite_multi/gui.py, src/runelite_multi/__main__.py, tests/test_gui.py.
Interface: MainWindow(store, scanner), queued worker jobs, settings for executable/capture files and capture toggle.

- [ ] Write offscreen interaction tests for queue deduplication/removal and first-run settings.
- [ ] Run the tests before implementing the controls.
- [ ] Implement character list, capture, launch queue, session checks and settings with a single background worker.
- [ ] Run isolated Qt tests without scanning host processes or connecting to the real wallet.

## Task 4: Shareable distribution

Files: pyproject.toml, README.md, LICENSE, CONTRIBUTING.md, .github/workflows/tests.yml, scripts/install-desktop.py, tests/test_distribution.py.

- [ ] Add packaging, installation and uninstall instructions, MIT license and original icon.
- [ ] Test desktop installation into temporary XDG directories, including paths with spaces.
- [ ] Build wheel/source archives and install into a fresh virtual environment.
- [ ] Run all tests, inspect artifact contents and check authored punctuation and private-data exclusions.
- [ ] Obtain a fresh whole-project review, fix material findings and rerun affected checks.

## Execution record

Ruling: use the requested new directory as the isolated workspace and implement inline under the approved design. No additional approval for routine execution choices is needed. Keep local commits on a community-release branch, with no remote publishing.
