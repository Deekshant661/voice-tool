# Removes the Start menu and desktop shortcuts made by install-shortcut.ps1.
param([string[]]$Dirs = @([Environment]::GetFolderPath("Programs"),
                          [Environment]::GetFolderPath("Desktop")))
foreach ($dir in $Dirs) {
    $lnk = Join-Path $dir "Voice Tool.lnk"
    if (Test-Path $lnk) { Remove-Item $lnk }
}
Write-Host "Voice Tool shortcuts removed."
