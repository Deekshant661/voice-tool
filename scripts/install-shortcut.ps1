# Puts a "Voice Tool" shortcut (Voice Tool logo, no console window) in the Start menu and on the
# desktop. Click it to start Voice Tool; pin it to the taskbar from the Start menu if you like.
param([string[]]$Dirs = @([Environment]::GetFolderPath("Programs"),
                          [Environment]::GetFolderPath("Desktop")))
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$appDir = Join-Path $env:USERPROFILE ".voice-tool"
$pythonw = Join-Path $appDir "venv\Scripts\pythonw.exe"
$python = Join-Path $appDir "venv\Scripts\python.exe"
$icon = Join-Path $appDir "VoiceTool.ico"

Push-Location $repo
try { & $python -c "from voicetool.config import load_config; from voicetool.win.icon import save_ico; save_ico(r'$icon', load_config().icon_theme)" }
finally { Pop-Location }

foreach ($dir in $Dirs) {
    $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $dir "Voice Tool.lnk"))
    $shortcut.TargetPath = $pythonw
    $shortcut.Arguments = "-m voicetool"
    $shortcut.WorkingDirectory = $repo
    $shortcut.IconLocation = $icon
    $shortcut.Description = "Voice Tool - hold Right Ctrl to dictate"
    $shortcut.Save()
}
Write-Host "Voice Tool shortcut added: Start menu and desktop."
