# Copy a CapCut draft folder to a new name (or to a backup folder), then compare hashes. Read-only on the source.
# Run in the user's REAL terminal (not a sandboxed shell): new folders under %LOCALAPPDATA% made from a sandbox may be invisible to CapCut.
#   powershell -NoProfile -ExecutionPolicy Bypass -File copy_draft.ps1 -Source "Old" -Dest "New"
#   powershell -NoProfile -ExecutionPolicy Bypass -File copy_draft.ps1 -Source "Old" -DestPath "D:\Backups\Old_20260101"
param([Parameter(Mandatory=$true)][string]$Source, [string]$Dest, [string]$DestPath)
$root = Join-Path $env:LOCALAPPDATA 'CapCut\User Data\Projects\com.lveditor.draft'
$src = Join-Path $root $Source
if ($DestPath) { $dst = $DestPath } elseif ($Dest) { $dst = Join-Path $root $Dest } else { Write-Host 'ABORT: give -Dest or -DestPath'; exit 1 }
if (Get-Process | Where-Object { $_.ProcessName -match 'capcut' }) { Write-Host 'ABORT: CapCut is running'; exit 1 }
if (-not (Test-Path -LiteralPath $src)) { Write-Host "ABORT: source draft '$Source' missing"; exit 1 }
if (Test-Path -LiteralPath $dst) { Write-Host "ABORT: $dst already exists"; exit 1 }
Copy-Item -LiteralPath $src -Destination $dst -Recurse
$lock = Join-Path $dst '.locked'; if (Test-Path -LiteralPath $lock) { Remove-Item -LiteralPath $lock }
$a = Get-ChildItem -LiteralPath $src -Recurse -File | Where-Object { $_.Name -ne '.locked' } | ForEach-Object { $_.FullName.Substring($src.Length) + '|' + (Get-FileHash $_.FullName).Hash }
$b = Get-ChildItem -LiteralPath $dst -Recurse -File | ForEach-Object { $_.FullName.Substring($dst.Length) + '|' + (Get-FileHash $_.FullName).Hash }
if (Compare-Object $a $b) { Write-Host 'MISMATCH after copy'; exit 1 }
Write-Host ("COPY OK: {0} files -> {1}" -f $b.Count, $dst)
