[CmdletBinding()]
param(
    [string]$TargetRoot = (Join-Path $HOME '.codex\skills'),
    [string[]]$SkillNames,
    [string[]]$PackageNames,
    [switch]$Clean,
    [switch]$InstallDependencies
)

$ErrorActionPreference = 'Stop'
$scriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$manifest = Get-Content -LiteralPath (Join-Path $scriptRoot 'skill-manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$available = @($manifest.skills | ForEach-Object { $_.name })
$availablePackages = @($manifest.packages | ForEach-Object { $_.name })

if ($PackageNames -and $PackageNames.Count -gt 0) {
    $unknownPackages = @($PackageNames | Where-Object { $_ -notin $availablePackages })
    if ($unknownPackages.Count -gt 0) { throw "未知工作流包：$($unknownPackages -join ', ')" }
    $selected = @($manifest.skills | Where-Object { $_.package -in $PackageNames } | ForEach-Object { $_.name })
} elseif (-not $SkillNames -or $SkillNames.Count -eq 0) {
    $selected = $available
} else {
    $unknown = @($SkillNames | Where-Object { $_ -notin $available })
    if ($unknown.Count -gt 0) { throw "未知 Skill：$($unknown -join ', ')" }
    $selected = $SkillNames
}

New-Item -ItemType Directory -Force -Path $TargetRoot | Out-Null
foreach ($name in $selected) {
    $entry = @($manifest.skills | Where-Object { $_.name -eq $name })[0]
    $relativeSource = $entry.path.Substring(7)
    $source = Join-Path $scriptRoot $relativeSource
    $destination = Join-Path $TargetRoot $name
    if (-not (Test-Path -LiteralPath (Join-Path $source 'SKILL.md'))) { throw "缺少 SKILL.md：$name" }
    if ($Clean -and (Test-Path -LiteralPath $destination)) { Remove-Item -LiteralPath $destination -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $destination | Out-Null
    Copy-Item -Path (Join-Path $source '*') -Destination $destination -Recurse -Force
    Write-Host ("已安装 {0} -> {1}" -f $name, $destination)
}

if ($InstallDependencies) {
    $python = Get-Command python -ErrorAction SilentlyContinue
    if (-not $python) {
        Write-Warning '未找到 Python，跳过 Python 依赖安装。'
    } else {
        foreach ($name in $selected) {
            $skillPath = Join-Path $TargetRoot $name
            $requirements = Join-Path $skillPath 'requirements.txt'
            $pyproject = Join-Path $skillPath 'pyproject.toml'
            if (Test-Path -LiteralPath $requirements) { & $python.Source -m pip install -r $requirements }
            if (Test-Path -LiteralPath $pyproject) { Write-Host ("检测到 {0}/pyproject.toml，请按需执行：python -m pip install -e {1}" -f $name, $skillPath) }
        }
    }
}
Write-Host ("安装完成，共 {0} 个 Skill。" -f $selected.Count)