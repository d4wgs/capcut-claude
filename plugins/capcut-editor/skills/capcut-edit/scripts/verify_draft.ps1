# Confirm from the user's REAL terminal what is on disk: MD5 of the draft's timeline files, its meta name/path,
# and (optionally) that other drafts are unchanged.
#   powershell -NoProfile -ExecutionPolicy Bypass -File verify_draft.ps1 -Draft "MyDraft" -Expect 1a2b3c4d [-Untouched "A=hash8","B=hash8"]
param([Parameter(Mandatory=$true)][string]$Draft, [string]$Expect, [string[]]$Untouched = @())
$root = Join-Path $env:LOCALAPPDATA 'CapCut\User Data\Projects\com.lveditor.draft'
$d = Join-Path $root $Draft; $bad = 0
$files = @('draft_content.json', 'template-2.tmp') + (Get-ChildItem -LiteralPath (Join-Path $d 'Timelines') -Directory -ErrorAction SilentlyContinue | ForEach-Object { "Timelines\$($_.Name)\draft_content.json"; "Timelines\$($_.Name)\template-2.tmp" })
foreach ($f in $files) {
  $p = Join-Path $d $f; if (-not (Test-Path -LiteralPath $p)) { continue }
  $h = (Get-FileHash $p -Algorithm MD5).Hash.Substring(0,8).ToLower()
  $ok = if ($Expect -and $h -ne $Expect.ToLower()) { $bad++; 'MISMATCH' } else { 'ok' }
  Write-Host ("{0}  {1}  {2}" -f $h, $ok, $f)
}
foreach ($u in $Untouched) {
  $n, $e = $u.Split('='); $h = (Get-FileHash (Join-Path $root "$n\draft_content.json") -Algorithm MD5).Hash.Substring(0,8).ToLower()
  if ($h -ne $e.ToLower()) { $bad++ }; Write-Host ("UNTOUCHED? {0} {1} (expect {2})" -f $n, $h, $e)
}
$m = Get-Content (Join-Path $d 'draft_meta_info.json') -Raw | ConvertFrom-Json
Write-Host ('META name={0} path={1}' -f $m.draft_name, $m.draft_fold_path)
if ($bad) { Write-Host "VERIFY FAILED ($bad)"; exit 1 } else { Write-Host 'VERIFY OK' }
