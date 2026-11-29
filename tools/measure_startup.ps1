# Measure Pipevoice start-up time and install size on this Windows PC.
#
#   powershell -ExecutionPolicy Bypass -File measure_startup.ps1            # ~1 minute
#   powershell -ExecutionPolicy Bypass -File measure_startup.ps1 -Imports   # + slowest imports, ~10 min, needs Python 3.11 (py launcher)
#
# Regression check before a release: exits 1 when the median start-up is over -MaxMs (default 1000).
# Baseline 2026-11-29, v2.52.0 on a Snapdragon X laptop: median 517 ms.
#
# Stops the running Pipevoice, launches it -Runs times, then starts it again as normal.
# "Ready" = the single-instance port 127.0.0.1:49517 is listening. App.run() opens it right
# after all module imports and App() set-up, just before the overlay/tray/hotkey threads start.
# Results go to pipevoice-measure.txt on the Desktop and to the clipboard.
param(
    [int]$Runs = 5,
    [switch]$Imports,
    [string]$Exe = "$env:LOCALAPPDATA\Programs\Pipevoice\Pipevoice.exe",
    [string]$Tag = "v2.52.0",
    [int]$MaxMs = 1000
)
$ErrorActionPreference = "Stop"
$out = New-Object System.Collections.Generic.List[string]
function Say($s) { Write-Host $s; $out.Add($s) }

if (-not (Test-Path $Exe)) { throw "Pipevoice.exe not found at $Exe (pass -Exe <path>)" }
$dir = Split-Path $Exe
Say "Pipevoice measure  $(Get-Date -Format 'yyyy-MM-dd HH:mm')  exe built $((Get-Item $Exe).LastWriteTime.ToString('yyyy-MM-dd HH:mm'))"
Say "PC: $((Get-CimInstance Win32_Processor).Name.Trim()), $([math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory/1GB)) GB RAM, $((Get-CimInstance Win32_OperatingSystem).Caption)"

# ---- install size --------------------------------------------------------------
function SizeOf($p) { (Get-ChildItem $p -Recurse -File -Force -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum }
$files = (Get-ChildItem $dir -Recurse -File -Force).Count
Say ""
Say ("Install size: {0:N1} MB in {1} files ({2})" -f ((SizeOf $dir)/1MB), $files, $dir)
$internal = Join-Path $dir "_internal"
if (Test-Path $internal) {
    Say "Biggest items in _internal:"
    Get-ChildItem $internal -Force | ForEach-Object {
        [pscustomobject]@{ Name = $_.Name; Bytes = $(if ($_.PSIsContainer) { SizeOf $_.FullName } else { $_.Length }) }
    } | Sort-Object Bytes -Descending | Select-Object -First 12 | ForEach-Object {
        Say ("  {0,8:N1} MB  {1}" -f ($_.Bytes/1MB), $_.Name)
    }
}

# ---- cold start ----------------------------------------------------------------
function PortUp {
    $c = New-Object System.Net.Sockets.TcpClient
    try { $c.Connect("127.0.0.1", 49517); return $true } catch { return $false } finally { $c.Close() }
}
function StopPv {
    Get-Process Pipevoice -ErrorAction SilentlyContinue | Stop-Process -Force
    $t = [Diagnostics.Stopwatch]::StartNew()
    while ((PortUp) -and $t.Elapsed.TotalSeconds -lt 10) { Start-Sleep -Milliseconds 200 }
    Start-Sleep -Milliseconds 800
}
Say ""
Say "Start-up (click to port 49517 listening), $Runs runs:"
StopPv
$ms = @(); $run1 = $null
for ($i = 1; $i -le $Runs; $i++) {
    $sw = [Diagnostics.Stopwatch]::StartNew()
    Start-Process $Exe -WorkingDirectory $dir
    while (-not (PortUp)) {
        if ($sw.Elapsed.TotalSeconds -gt 60) { Say "  run $i : no ready signal after 60 s"; break }
        Start-Sleep -Milliseconds 20
    }
    $sw.Stop()
    if ($sw.Elapsed.TotalSeconds -le 60) {
        $ms += [int]$sw.ElapsedMilliseconds; Say "  run $i : $([int]$sw.ElapsedMilliseconds) ms"
        if ($i -eq 1) { $run1 = [int]$sw.ElapsedMilliseconds }
    }
    StopPv
}
if ($ms.Count) {
    $sorted = $ms | Sort-Object
    $median = $sorted[[int][math]::Floor(($sorted.Count-1)/2)]
    $first = $(if ($run1) { "$run1 ms" } else { "timed out" })
    Say ("  first run {0} (closest to a cold start; a true cold start needs a reboot), median {1} ms, fastest {2} ms" -f $first, $median, $sorted[0])
    $verdict = $(if ($median -le $MaxMs) { "PASS" } else { "FAIL" })
    Say "  start-up check: $verdict (median $median ms, limit $MaxMs ms)"
} else { $verdict = "FAIL"; Say "  start-up check: FAIL (no run reached ready)" }
Start-Process $Exe -WorkingDirectory $dir   # leave Pipevoice running as before

# ---- slowest imports (optional, from source) ------------------------------------
if ($Imports) {
    Say ""
    $ErrorActionPreference = "Continue"   # PS 5.1 turns native stderr into terminating errors under Stop
    if (-not (Get-Command py -ErrorAction SilentlyContinue)) { throw "-Imports needs Python 3.11 with the py launcher" }
    $work = Join-Path $env:TEMP "pv-measure"
    Remove-Item $work -Recurse -Force -ErrorAction SilentlyContinue
    New-Item $work -ItemType Directory | Out-Null
    Invoke-WebRequest "https://github.com/SignalEngine/PipeVoice/archive/refs/tags/$Tag.zip" -OutFile "$work\src.zip"
    Expand-Archive "$work\src.zip" $work
    $src = (Get-ChildItem $work -Directory | Select-Object -First 1).FullName
    py -3.11 -m venv "$work\venv"
    $py = "$work\venv\Scripts\python.exe"
    & $py -m pip install -q -r "$src\requirements.txt" -c "$src\constraints.txt" 2>&1 | Out-Null
    Push-Location $src
    & $py -c "import wisprlite.app" 2>$null   # first run writes .pyc files; time the second
    $lines = & $py -X importtime -c "import wisprlite.app" 2>&1 | ForEach-Object { "$_" }
    Pop-Location
    $rows = $lines | Where-Object { $_ -match '^import time:\s+\d+ \|\s+(\d+) \| (\s*)(\S+)' } | ForEach-Object {
        $null = $_ -match '^import time:\s+\d+ \|\s+(\d+) \| (\s*)(\S+)'
        [pscustomobject]@{ Us = [int]$matches[1]; Depth = $matches[2].Length; Name = $matches[3] }
    }
    $total = ($rows | Where-Object Name -eq "wisprlite.app" | Select-Object -First 1).Us
    if (-not $total) { Say "import timing failed (pip install or import error). Last lines:"; $lines | Select-Object -Last 5 | ForEach-Object { Say "  $_" } }
    else {
        Say ("import wisprlite.app (from source, warm .pyc): {0:N0} ms" -f ($total/1000))
        Say "Slowest third-party packages (cumulative, includes what they import):"
        $stdlib = & $py -c "import sys;print('\n'.join(sys.stdlib_module_names))"
        $rows | Where-Object { $_.Name -notmatch '\.' -and $_.Name -ne "wisprlite" -and $stdlib -notcontains $_.Name.TrimStart('_') -and $stdlib -notcontains $_.Name } | Sort-Object Us -Descending |
            Select-Object -First 8 | ForEach-Object { Say ("  {0,7:N0} ms  {1}" -f ($_.Us/1000), $_.Name) }
        Say "Slowest Pipevoice modules imported by app.py:"
        $rows | Where-Object { $_.Name -like "wisprlite.*" -and $_.Name -ne "wisprlite.app" -and $_.Depth -le 2 } | Sort-Object Us -Descending |
            Select-Object -First 5 | ForEach-Object { Say ("  {0,7:N0} ms  {1}" -f ($_.Us/1000), $_.Name) }
    }
}

$report = Join-Path ([Environment]::GetFolderPath("Desktop")) "pipevoice-measure.txt"
$out | Set-Content $report -Encoding UTF8
$out -join "`r`n" | Set-Clipboard
Write-Host "`nSaved to $report and copied to the clipboard. Paste it back to Claude."
if ($verdict -eq "FAIL") { exit 1 }
