# OpenRepair

A small, local-first Windows diagnostic tool for repair technicians and PC owners. It gathers basic inventory and flags potential problems without changing system settings or uploading reports.

**Status:** v0.1.0 development preview. Live Windows collector testing is still needed. Do not rely on it as the sole basis for repair or replacement decisions.

## Requirements and usage

- Windows 10 or 11 with Windows PowerShell 5.1 and Python 3.10 or later.
- No third-party Python packages. Some Windows providers may be unavailable without elevated privileges.

Run from PowerShell in this folder:

```powershell
py -3 openrepair.py
py -3 openrepair.py --json report.json
```

Run tests with `python -m unittest discover -s tests -v`.

## Checks

- Operating system, CPU, GPU and memory inventory.
- Fixed-volume free space and Windows-reported physical disk health (not raw SMART).
- Battery capacity relative to design when matching firmware readings are available.
- Device Manager configuration error codes.

Warnings are screening heuristics, not manufacturer-specific failure criteria. Missing data or no warnings do not prove a system healthy. No stress testing, thermal monitoring or automated repairs are implemented.

## Privacy

Queries are read-only and local. JSON export is optional and never overwrites existing files. Serial numbers, usernames, computer names and product keys are deliberately omitted; review hardware details before sharing. Obtain permission before collecting customer data.

## Roadmap

1. Validate on real Windows desktops and laptops.
2. Improve storage reliability reporting.
3. Add a graphical interface after collector validation.

See CONTRIBUTING.md for contribution guidance. Licensed under MIT.
