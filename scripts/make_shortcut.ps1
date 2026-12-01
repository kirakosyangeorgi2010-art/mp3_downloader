# Creates the "MP3 Downloader" shortcut on the desktop. ASCII only: Windows PowerShell 5.1.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$pythonw = Join-Path $root '.venv\Scripts\pythonw.exe'
if (-not (Test-Path $pythonw)) { throw "Not found: $pythonw" }

$icon = Join-Path $root 'assets\app.ico'
Start-Process -FilePath $pythonw -ArgumentList '-m', 'mp3dl', '--write-icon', "`"$icon`"" -Wait

$desktop = [Environment]::GetFolderPath('Desktop')
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut((Join-Path $desktop 'MP3 Downloader.lnk'))
$link.TargetPath = $pythonw
$link.Arguments = '-m mp3dl'
$link.WorkingDirectory = $root
$link.IconLocation = "$icon,0"
$link.Save()
Write-Output "Shortcut created on: $desktop"
