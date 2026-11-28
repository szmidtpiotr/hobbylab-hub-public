# HobbyLab Bench - installer for Windows (ADR-031, step 9.4).
#
# Run as the person who will use it (no administrator needed), in PowerShell:
#   powershell -ExecutionPolicy Bypass -File install-windows.ps1
#
# What it does:
#   1. Python 3.13 for this user (from python.org), unless a usable one is there.
#   2. A private Python environment with the packages the program needs.
#   3. The program in %LOCALAPPDATA%\HobbyLabBench\app.
#   4. "HobbyLab Bench" in the Start menu, and start at sign-in.
#   5. Starts it: the tray icon appears and the window asks for the code from the hub.
#   Claude Code is checked, not installed: the window shows how to get it.
#
# ASCII only: Windows PowerShell 5.1 reads a script without BOM as ANSI.

param(
    [switch]$NoLaunch,        # install only (used in tests over SSH)
    [switch]$NoAutostart
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # Invoke-WebRequest is slow with the progress bar

$Root = Join-Path $env:LOCALAPPDATA "HobbyLabBench"
$App = Join-Path $Root "app"
$Venv = Join-Path $Root "venv"
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$PyVersion = "3.13.9"

function Say($text) { Write-Host "==> $text" -ForegroundColor Cyan }

function Find-Python {
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Python\Python313\python.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"),
        "C:\Program Files\Python313\python.exe",
        "C:\Program Files\Python312\python.exe"
    )
    foreach ($c in $candidates) { if (Test-Path $c) { return $c } }
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) {
        $exe = & py -3 -c "import sys; print(sys.executable)" 2>$null
        if ($LASTEXITCODE -eq 0 -and $exe -and ($exe -notmatch "WindowsApps")) { return $exe.Trim() }
    }
    return $null   # the WindowsApps python.exe is only a Store shortcut, not Python
}

# 1. Python
$Python = Find-Python
if (-not $Python) {
    Say "Installing Python $PyVersion for this user (python.org)"
    $setup = Join-Path $env:TEMP "python-$PyVersion-amd64.exe"
    Invoke-WebRequest "https://www.python.org/ftp/python/$PyVersion/python-$PyVersion-amd64.exe" -OutFile $setup
    $p = Start-Process $setup -ArgumentList "/quiet InstallAllUsers=0 PrependPath=0 Include_test=0 Include_launcher=0 Shortcuts=0" -Wait -PassThru
    if ($p.ExitCode -ne 0) { throw "Python installer failed with code $($p.ExitCode)" }
    $Python = Find-Python
    if (-not $Python) { throw "Python was installed but not found" }
}
Say "Python: $Python"

# 2. Private environment and packages
if (-not (Test-Path (Join-Path $Venv "Scripts\python.exe"))) {
    Say "Creating the program's Python environment"
    & $Python -m venv $Venv
    if ($LASTEXITCODE -ne 0) { throw "venv failed" }
}
$VPy = Join-Path $Venv "Scripts\python.exe"
$VPyw = Join-Path $Venv "Scripts\pythonw.exe"
Say "Installing packages (websockets, httpx, fastapi, uvicorn, pystray, pillow)"
& $VPy -m pip install --quiet --disable-pip-version-check --upgrade websockets httpx fastapi uvicorn pystray pillow
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

# 3. The program (a running copy is stopped first, so files are not locked)
$running = Get-CimInstance Win32_Process -Filter "Name = 'pythonw.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -like "*hobbylab-bench.pyw*" }
foreach ($proc in $running) { Stop-Process -Id $proc.ProcessId -Force -ErrorAction SilentlyContinue }
Say "Copying the program to $App"
New-Item -ItemType Directory -Force -Path $App | Out-Null
if (Test-Path (Join-Path $App "hobbylab_bench")) { Remove-Item -Recurse -Force (Join-Path $App "hobbylab_bench") }
Copy-Item -Recurse -Force (Join-Path $Here "hobbylab_bench") $App
Copy-Item -Force (Join-Path $Here "hobbylab-bench.pyw") $App
Get-ChildItem -Recurse -Directory -Filter "__pycache__" $App | Remove-Item -Recurse -Force
$Launcher = Join-Path $App "hobbylab-bench.pyw"

# 4. Start menu shortcut (with the program's icon) and start at sign-in
& $VPy -c "import sys; sys.path.insert(0, r'$App'); from hobbylab_bench.tray import install_menu_entry; install_menu_entry()"
$Ico = Join-Path $Root "data\hobbylab-bench.ico"
$Programs = [Environment]::GetFolderPath("Programs")
$Lnk = Join-Path $Programs "HobbyLab Bench.lnk"
$shell = New-Object -ComObject WScript.Shell
$s = $shell.CreateShortcut($Lnk)
$s.TargetPath = $VPyw
$s.Arguments = "`"$Launcher`""
$s.WorkingDirectory = $App
$s.Description = "HobbyLab Hub: bench and assistant"
if (Test-Path $Ico) { $s.IconLocation = $Ico }
$s.Save()
Say "Start menu: $Lnk"
if (-not $NoAutostart) {
    Set-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name "HobbyLabBench" -Value "`"$VPyw`" `"$Launcher`""
    Say "Starts at sign-in (switch off in the program window)"
}

# 5. Claude Code - the assistant runs on the person's own Claude subscription
$ClaudeBin = Join-Path $HOME ".local\bin"
$ClaudeExe = Join-Path $ClaudeBin "claude.exe"
if (-not (Get-Command claude -ErrorAction SilentlyContinue) -and -not (Test-Path $ClaudeExe)) {
    Write-Host ""
    $answer = Read-Host "Claude Code is not installed. The assistant needs it. Install it now? [Y/n]"
    if ($answer -notmatch "^[nN]") {
        Say "Installing Claude Code (claude.ai/install.ps1)"
        Invoke-RestMethod https://claude.ai/install.ps1 | Invoke-Expression
    }
}
# Its installer does not always put ~\.local\bin on PATH ("claude" not recognised) - fix it for this user.
if (Test-Path $ClaudeExe) {
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    if (($userPath -split ";") -notcontains $ClaudeBin) {
        [Environment]::SetEnvironmentVariable("Path", (($userPath.TrimEnd(";"), $ClaudeBin) -join ";").TrimStart(";"), "User")
        Say "Added $ClaudeBin to your PATH (new terminals see 'claude')"
    }
    Say "Claude Code: $ClaudeExe"
    if (-not (Test-Path (Join-Path $HOME ".claude\.credentials.json"))) {
        Write-Host ""
        Write-Host "Sign in to Claude Code once: a new window opens - type /login there if it does not ask by itself." -ForegroundColor Yellow
        Start-Process powershell -ArgumentList "-NoExit", "-Command", "& '$ClaudeExe'"
    }
} else {
    Write-Host "Claude Code skipped. Later: irm https://claude.ai/install.ps1 | iex" -ForegroundColor Yellow
}

if (-not $NoLaunch) {
    Say "Starting HobbyLab Bench - the icon appears in the tray, the window asks for the code from the hub"
    Start-Process $VPyw -ArgumentList "`"$Launcher`"" -WorkingDirectory $App
}
Say "Done."
