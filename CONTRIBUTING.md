# Contributing

Use the setup and test commands in the README. Keep changes focused and describe the behavior they change, how it was tested, and any launcher or desktop assumptions.

The package has four main components:

- `capture.py` discovers current-user RuneLite processes and credential files.
- `core.py` owns private metadata, Secret Service calls, session checks and launching.
- `service.py` serializes operations and manages the launch queue.
- `gui.py` displays metadata and submits work to one background worker.

Keep secrets out of GUI snapshots, error messages, test fixtures, logs and command-line arguments. Use synthetic data and temporary homes for tests. Do not share screenshots containing real account names without redaction. Bug reports should include your distribution, Python version, launcher type, package version and reproduction steps, but never tokens, credential files or browser authentication databases.

New launcher discovery paths need evidence from the launcher distribution or its upstream source and a regression fixture. Make file and wallet operations retryable. Do not add plugin development controls or a second authentication system to this project.

Before submitting a change, run the complete unittest suite and build both artifacts. Check that only intended files enter the artifacts. The CI matrix covers Python 3.10, 3.12 and 3.14 on Linux; authenticated game launches still require a manual check on the target setup.
