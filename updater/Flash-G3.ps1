$ErrorActionPreference='Stop'
try {
$Host.UI.RawUI.WindowTitle='G3 2.8.3 firmware-only updater'
Set-Location -LiteralPath $PSScriptRoot
Write-Host 'Stock B&Q G3 MCU firmware 2.8.3.65961e2 (22 dBm chip cap) — no reference-device identity or settings are copied.'
Write-Host 'Connect one MCU at a time, mounted on its powered G3 with RF board and antenna attached.'
Write-Host 'Close other USB applications for this board.'
$taskPython=Join-Path (Split-Path -Parent $PSScriptRoot) 'g3-esp-power-lab-2026-10-11\.platformio\penv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $taskPython)) {
    $taskPython=Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $taskPython)) {
        & py -3 -m venv (Join-Path $PSScriptRoot '.venv')
        if ($LASTEXITCODE -ne 0) { throw 'Install Python 3.12 or newer, then run this again.' }
        & $taskPython -m pip install -r (Join-Path $PSScriptRoot 'requirements.txt')
        if ($LASTEXITCODE -ne 0) { throw 'Updater dependency installation failed.' }
    }
}
Write-Host 'Available ports:'
& $taskPython -m serial.tools.list_ports
$taskPort=(Read-Host 'USB COM port for the MCU you want to update, such as COM5').Trim().ToUpper()
if ($taskPort -notmatch '^COM[0-9]+$') { throw 'Enter a COM port such as COM5.' }
$taskFull=(Read-Host 'Also save a full-device backup? Optional, about 18 minutes; default N').Trim()
$taskArgs=@('-X','utf8','-u','-B',(Join-Path $PSScriptRoot 'flash_g3.py'),'--port',$taskPort,'--apply')
if ($taskFull -match '^[Yy]') { $taskArgs+='--full-backup' }
& $taskPython @taskArgs
if ($LASTEXITCODE -ne 0) { Write-Host 'Update did not pass all checks. Read the error above.' }
} catch {
    Write-Host ('Updater stopped: '+$_.Exception.Message)
}
Read-Host 'Press Enter to close'
