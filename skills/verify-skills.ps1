[CmdletBinding()]
param(
    [string]$TargetRoot = (Join-Path $HOME '.codex\skills'),
    [string[]]$SkillNames,
    [string[]]$PackageNames
)

$ErrorActionPreference = 'Stop'
$scriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$manifest = Get-Content -LiteralPath (Join-Path $scriptRoot 'skill-manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$failed = @()
$entries = @($manifest.skills)
if ($PackageNames -and $PackageNames.Count -gt 0) { $entries = @($manifest.skills | Where-Object { $_.package -in $PackageNames }) }
if ($SkillNames -and $SkillNames.Count -gt 0) { $entries = @($manifest.skills | Where-Object { $_.name -in $SkillNames }) }
foreach ($entry in $entries) {
    $path = Join-Path $TargetRoot $entry.name
    $skillFile = Join-Path $path 'SKILL.md'
    if (-not (Test-Path -LiteralPath $skillFile)) { $failed += "$($entry.name)：缺少 SKILL.md"; continue }
    $files = @(Get-ChildItem -LiteralPath $path -Recurse -File | Where-Object { $_.FullName -notmatch '\\(__pycache__|\.venv|\.nuoyan)\\' })
    if ($files.Count -lt $entry.included_files) { $failed += "$($entry.name)：文件数低于清单，清单 $($entry.included_files)，实际 $($files.Count)" }
}
if ($failed.Count -gt 0) { $failed | ForEach-Object { Write-Error $_ }; exit 1 }
Write-Host ("校验通过，共检查 {0} 个 Skill。" -f $entries.Count)