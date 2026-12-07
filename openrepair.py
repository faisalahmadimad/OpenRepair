#!/usr/bin/env python3
"""Local read-only Windows diagnostic report."""
import argparse
import json
import math
import os
import platform
import subprocess
import sys
from pathlib import Path

VERSION = "0.1.0"
POWERSHELL = r'''
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$ProgressPreference = 'SilentlyContinue'
function Read-Section([scriptblock]$Query) {
    try { return @{ ok = $true; items = @(& $Query) } }
    catch { return @{ ok = $false; items = @(); error = $_.Exception.GetType().Name } }
}
$report = [ordered]@{
    os = (Read-Section { Get-CimInstance Win32_OperatingSystem | Select-Object Caption, Version, BuildNumber, TotalVisibleMemorySize, FreePhysicalMemory })
    cpu = (Read-Section { Get-CimInstance Win32_Processor | Select-Object Name, NumberOfCores, NumberOfLogicalProcessors })
    gpu = (Read-Section { Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion })
    memory = (Read-Section { Get-CimInstance Win32_PhysicalMemory | Select-Object Capacity, Speed, ConfiguredClockSpeed })
    volumes = (Read-Section { Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' | Select-Object DeviceID, Size, FreeSpace })
    disks = (Read-Section { Get-PhysicalDisk | Select-Object FriendlyName, MediaType, BusType, Size, @{Name='HealthStatus';Expression={[string]$_.HealthStatus}}, @{Name='OperationalStatus';Expression={($_.OperationalStatus -join ', ')}} })
    battery = (Read-Section { Get-CimInstance Win32_Battery | Select-Object EstimatedChargeRemaining, BatteryStatus })
    design_capacity = (Read-Section { Get-CimInstance -Namespace root/WMI -ClassName BatteryStaticData | Select-Object InstanceName, DesignedCapacity })
    full_capacity = (Read-Section { Get-CimInstance -Namespace root/WMI -ClassName BatteryFullChargedCapacity | Select-Object InstanceName, FullChargedCapacity })
    devices = (Read-Section { Get-CimInstance Win32_PnPEntity | Where-Object { $null -ne $_.ConfigManagerErrorCode -and $_.ConfigManagerErrorCode -ne 0 } | Select-Object PNPClass, ConfigManagerErrorCode })
}
$capacity = @()
if ($report.design_capacity.ok -and $report.full_capacity.ok) {
    foreach ($b in $report.design_capacity.items) {
        $f = @($report.full_capacity.items | Where-Object { $_.InstanceName -eq $b.InstanceName })
        if ($f.Count -eq 1) {
            $capacity += [PSCustomObject]@{ DesignedCapacity = $b.DesignedCapacity; FullChargedCapacity = $f[0].FullChargedCapacity }
        }
    }
}
$report['battery_capacity'] = @{ ok = ($report.design_capacity.ok -and $report.full_capacity.ok); items = $capacity }
$report.Remove('design_capacity')
$report.Remove('full_capacity')
$report | ConvertTo-Json -Depth 6 -Compress
'''
SECTIONS = ("os", "cpu", "gpu", "memory", "volumes", "disks", "battery", "battery_capacity", "devices")


def collect():
    if platform.system() != "Windows":
        raise RuntimeError("Live diagnostics require Windows 10 or 11.")
    root = os.environ.get("SystemRoot", r"C:\Windows")
    exe = str(Path(root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe")
    try:
        result = subprocess.run([exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", POWERSHELL],
                                capture_output=True, encoding="utf-8", errors="replace", timeout=90, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError("PowerShell could not complete diagnostics.") from exc
    if result.returncode:
        raise RuntimeError("PowerShell exited unsuccessfully.")
    try:
        data = json.loads(result.stdout.lstrip("\ufeff"))
    except json.JSONDecodeError as exc:
        raise RuntimeError("Invalid diagnostic report.") from exc
    if not isinstance(data, dict):
        raise RuntimeError("Unexpected report format.")
    return data


def items(data, section):
    value = data.get(section, {})
    if not isinstance(value, dict) or value.get("ok") is not True:
        return []
    rows = value.get("items", [])
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) and value >= 0 else None


def percentage(part, whole):
    a, b = number(part), number(whole)
    return round(a / b * 100, 1) if a is not None and b else None


def findings(data):
    alerts = []
    def add(level, message):
        alerts.append({"level": level, "message": message})
    for row in items(data, "volumes"):
        free = percentage(row.get("FreeSpace"), row.get("Size"))
        if free is not None and free < 10:
            add("warning", f"Volume {row.get('DeviceID', '?')} has {free:.1f}% free space (below 10%).")
    for row in items(data, "disks"):
        status = str(row.get("HealthStatus") or "Unknown")
        if status.casefold() in {"warning", "unhealthy"}:
            add("warning", f"Disk {row.get('FriendlyName', 'unknown')}: Windows reports {status}. Back up important files and verify with vendor diagnostics.")
        elif status.casefold() != "healthy":
            add("info", f"Disk {row.get('FriendlyName', 'unknown')}: health status is {status}; condition not established.")
    for row in items(data, "battery_capacity"):
        health = percentage(row.get("FullChargedCapacity"), row.get("DesignedCapacity"))
        if health is not None and health < 80:
            add("warning", f"Battery full-charge capacity is {health:.1f}% of design capacity (below 80%).")
        elif health is not None and health > 110:
            add("info", "Reported battery capacity exceeds design capacity by over 10%; verify firmware readings.")
    for row in items(data, "devices"):
        add("warning", f"Device class {row.get('PNPClass') or 'Unknown'}: Configuration Manager error code {row.get('ConfigManagerErrorCode', '?')}.")
    for key in SECTIONS:
        value = data.get(key)
        if not isinstance(value, dict) or value.get("ok") is not True:
            add("info", f"{key.replace('_', ' ').capitalize()} data unavailable; not assessed.")
    return alerts


def format_report(data, alerts):
    lines = [f"OpenRepair {VERSION} | Local Windows diagnostic report"]
    for key in SECTIONS:
        lines.extend(["", key.replace("_", " ").capitalize() + ":"])
        rows = items(data, key)
        if not rows:
            value = data.get(key, {})
            lines.append("  No entries returned." if isinstance(value, dict) and value.get("ok") is True else "  Unavailable (not assessed).")
        for row in rows:
            fields = []
            for k, v in row.items():
                if k in {"Size", "FreeSpace", "Capacity"} and number(v) is not None:
                    v = f"{float(v)/1024**3:.1f} GiB"
                elif k in {"TotalVisibleMemorySize", "FreePhysicalMemory"} and number(v) is not None:
                    v = f"{float(v)/1024**2:.1f} GiB"
                fields.append(f"{k}: {v if v is not None else 'Unknown'}")
            lines.append("  " + " | ".join(fields))
            if key == "battery_capacity":
                p = percentage(row.get("FullChargedCapacity"), row.get("DesignedCapacity"))
                if p is not None:
                    lines.append(f"  Estimated capacity relative to design: {p:.1f}%")
    lines.extend(["", "Findings:"])
    lines.extend(f"  [{a['level'].upper()}] {a['message']}" for a in alerts)
    if not alerts:
        lines.append("  No warnings generated by available checks.")
    lines.append("Not a complete hardware test. Missing data or no warnings do not prove a system is healthy. Review reports before sharing.")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", type=Path, metavar="FILE", help="Create a local JSON report without overwriting.")
    parser.add_argument("--version", action="version", version=VERSION)
    args = parser.parse_args(argv)
    try:
        data = collect()
        alerts = findings(data)
        if args.json:
            with args.json.open("x", encoding="utf-8") as file:
                json.dump({"version": VERSION, "diagnostics": data, "findings": alerts}, file, indent=2, ensure_ascii=False)
        print(format_report(data, alerts))
    except (RuntimeError, OSError) as exc:
        print(f"OpenRepair: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
