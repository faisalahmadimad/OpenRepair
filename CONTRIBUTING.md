# Contributing to OpenRepair

Open an issue describing a reproducible problem or a proposed improvement. Include the Windows build, relevant hardware model, expected behavior, actual behavior, and redacted diagnostic output if helpful. Never post serial numbers, credentials, customer information or unrelated logs.

For code changes, keep the collector read-only, minimize data collection, avoid new dependencies unless justified, and add tests for report logic. Run `python -m unittest discover -s tests -v` before submitting a pull request. Describe which tests ran on actual hardware and which were mocked. Avoid unverified health claims and automatic system changes.
