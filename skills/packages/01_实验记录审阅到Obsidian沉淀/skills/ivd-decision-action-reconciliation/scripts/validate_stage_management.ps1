param(
    [Parameter(Mandatory = $true)]
    [string]$ProjectRoot
)

$ErrorActionPreference = 'Stop'
function Get-YamlValue([string]$Content, [string]$Field) {
    $match = [regex]::Match($Content, '(?m)^' + [regex]::Escape($Field) + ':\s*["'']?([^\r\n"'']+)["'']?\s*$')
    if ($match.Success) { return $match.Groups[1].Value.Trim() }
    return ''
}
function Test-ReadableName([System.IO.FileInfo]$File, [string]$Prefix, [string]$StableId) {
    if ([string]::IsNullOrWhiteSpace($StableId)) { return $false }
    return $File.Name -match ('^' + [regex]::Escape($Prefix) + '_.+__' + [regex]::Escape($StableId) + '(?:_v?[0-9]+(?:\.[0-9]+)*|__[^.\r\n]+(?:\.[0-9]+)*)?\.md$')
}
$requiredDirectories = @(
    '05_阶段管理/阶段汇报',
    '05_阶段管理/决策记录',
    '05_阶段管理/决策后实验行动',
    '05_阶段管理/联合审阅',
    '05_阶段管理/阶段路线图',
    '06_索引与日志/阶段管理',
    '08_模板_templates/阶段管理'
)
$requiredIndexes = @(
    '06_索引与日志/阶段管理/阶段汇报索引.md',
    '06_索引与日志/阶段管理/决策索引.md',
    '06_索引与日志/阶段管理/实验行动索引.md',
    '06_索引与日志/阶段管理/联合审阅索引.md',
    '06_索引与日志/阶段管理/路线状态索引.md',
    '06_索引与日志/阶段管理/状态变更日志.md'
)

$issues = [System.Collections.Generic.List[string]]::new()
foreach ($relativePath in $requiredDirectories) {
    if (-not (Test-Path -LiteralPath (Join-Path $ProjectRoot $relativePath) -PathType Container)) {
        $issues.Add("缺少目录: $relativePath")
    }
}
foreach ($relativePath in $requiredIndexes) {
    if (-not (Test-Path -LiteralPath (Join-Path $ProjectRoot $relativePath) -PathType Leaf)) {
        $issues.Add("缺少索引: $relativePath")
    }
}

$stageRoot = Join-Path $ProjectRoot '05_阶段管理'
$stageReports = Get-ChildItem -LiteralPath (Join-Path $stageRoot '阶段汇报') -Filter '*.md' -File -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -ne 'README.md' }
foreach ($report in $stageReports) {
    $content = Get-Content -LiteralPath $report.FullName -Raw
    if ($content -notmatch 'type:\s*stage-report') { $issues.Add("阶段汇报登记缺少 type: stage-report: $($report.Name)") }
    if ($content -notmatch 'ppt_sha256:\s*[A-F0-9]{64}') { $issues.Add("阶段汇报登记缺少 PPT SHA-256: $($report.Name)") }
    $id = Get-YamlValue $content 'report_id'
    if (-not (Test-ReadableName $report 'STG' $id)) { $issues.Add("阶段汇报文件名不符合 STG_中文标题__稳定ID: $($report.Name)") }
}

$decisions = Get-ChildItem -LiteralPath (Join-Path $stageRoot '决策记录') -Filter '*.md' -File -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -ne 'README.md' }
foreach ($decision in $decisions) {
    $content = Get-Content -LiteralPath $decision.FullName -Raw
    if ($content -notmatch 'type:\s*decision-record') { $issues.Add("决策记录缺少 type: decision-record: $($decision.Name)") }
    if ($content -notmatch 'decision_source_url:') { $issues.Add("决策记录缺少来源 URL: $($decision.Name)") }
    if ($content -match 'decision_status:\s*effective' -and $content -notmatch 'approved_by:') { $issues.Add("生效决策缺少批准人: $($decision.Name)") }
    $id = Get-YamlValue $content 'decision_id'
    if (-not (Test-ReadableName $decision 'DEC' $id)) { $issues.Add("决策记录文件名不符合 DEC_中文标题__稳定ID: $($decision.Name)") }
}

$actions = Get-ChildItem -LiteralPath (Join-Path $stageRoot '决策后实验行动') -Filter '*.md' -File -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -ne 'README.md' }
foreach ($action in $actions) {
    $content = Get-Content -LiteralPath $action.FullName -Raw
    foreach ($field in @('action_id:', 'related_decisions:', 'execution_status:', 'evidence_status:', 'acceptance_criteria:')) {
        if ($content -notmatch [regex]::Escape($field)) { $issues.Add("行动记录缺少 $field $($action.Name)") }
    }
    if ($content -match 'evidence_status:\s*fully_resolved' -and $content -notmatch 'last_human_confirmation:') {
        $issues.Add("完全解决行动缺少人工确认: $($action.Name)")
    }
    $id = Get-YamlValue $content 'action_id'
    if (-not (Test-ReadableName $action 'ACT' $id)) { $issues.Add("行动记录文件名不符合 ACT_中文标题__稳定ID: $($action.Name)") }
}

$roadmaps = Get-ChildItem -LiteralPath (Join-Path $stageRoot '阶段路线图') -Filter '*.md' -File -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -ne 'README.md' }
$jointReviews = Get-ChildItem -LiteralPath (Join-Path $stageRoot '联合审阅') -Filter '*.md' -File -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -ne 'README.md' }
$changesDirectory = Join-Path $stageRoot '项目输入变更'
$changes = if (Test-Path -LiteralPath $changesDirectory) { @(Get-ChildItem -LiteralPath $changesDirectory -Filter '*.md' -File | Where-Object { $_.Name -ne 'README.md' }) } else { @() }
foreach ($item in $roadmaps) {
    $content=Get-Content -Raw -LiteralPath $item.FullName; $id=Get-YamlValue $content 'roadmap_id'
    if ($item.Name -ne 'current-roadmap.md' -and -not (Test-ReadableName $item 'RM' $id)) { $issues.Add("路线图文件名不符合 RM_中文标题__稳定ID: $($item.Name)") }
}
foreach ($item in $changes) {
    $content=Get-Content -Raw -LiteralPath $item.FullName; $id=Get-YamlValue $content 'change_id'
    if (-not (Test-ReadableName $item 'CHG' $id)) { $issues.Add("变更记录文件名不符合 CHG_中文标题__稳定ID: $($item.Name)") }
}
foreach ($item in $jointReviews) {
    $content=Get-Content -Raw -LiteralPath $item.FullName
    $id=Get-YamlValue $content 'review_id'
    if ([string]::IsNullOrWhiteSpace($id)) { $id=Get-YamlValue $content 'joint_review_id' }
    if (-not (Test-ReadableName $item 'JR' $id)) { $issues.Add("联合审阅文件名不符合 JR_中文标题__稳定ID: $($item.Name)") }
}

$indexAssignments = @(
    @{ Files=$stageReports; Index='06_索引与日志/阶段管理/阶段汇报索引.md'; Id='report_id'; Prefix='STG'; Label='阶段汇报' },
    @{ Files=$decisions; Index='06_索引与日志/阶段管理/决策索引.md'; Id='decision_id'; Prefix='DEC'; Label='决策记录' },
    @{ Files=$actions; Index='06_索引与日志/阶段管理/实验行动索引.md'; Id='action_id'; Prefix='ACT'; Label='决策后实验行动' },
    @{ Files=$jointReviews; Index='06_索引与日志/阶段管理/联合审阅索引.md'; Id='review_id'; AlternateId='joint_review_id'; Prefix='JR'; Label='联合审阅' },
    @{ Files=$roadmaps; Index='06_索引与日志/阶段管理/路线状态索引.md'; Id='roadmap_id'; Prefix='RM'; Label='阶段路线图' }
)
foreach ($assignment in $indexAssignments) {
    $indexPath=Join-Path $ProjectRoot $assignment.Index
    if (-not (Test-Path -LiteralPath $indexPath)) { continue }
    $indexText=Get-Content -Raw -LiteralPath $indexPath
    foreach ($file in @($assignment.Files)) {
        $content=Get-Content -Raw -LiteralPath $file.FullName
        $id=Get-YamlValue $content $assignment.Id
        if (-not $id -and $assignment.AlternateId) { $id=Get-YamlValue $content $assignment.AlternateId }
        if ($id -and $indexText -notmatch [regex]::Escape($id)) { $issues.Add("索引未收录 $id：$($assignment.Index)") }
        $normalizedIndex = $indexText.Replace('\|','|')
        $linkPattern = '\[\[[^\]\r\n]*' + [regex]::Escape($file.BaseName) + '\|' + [regex]::Escape($assignment.Prefix + '｜' + $assignment.Label + '：') + '[^\]\r\n]+\]\]'
        if ($id -and $normalizedIndex -notmatch $linkPattern) { $issues.Add("索引缺少人机双层链接 $id：$($assignment.Index)") }
    }
}

$skillsRoot = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$publisherCheck = Join-Path $skillsRoot 'ivd-obsidian-publisher/scripts/obsidian_publish_check.ps1'
if (-not (Test-Path -LiteralPath $publisherCheck)) {
    $issues.Add("缺少共享发布校验器: $publisherCheck")
} else {
    try {
        $readabilityOutput = @(& $publisherCheck -VaultPath (Split-Path $ProjectRoot -Parent) -ProjectDirectory $ProjectRoot 2>&1)
        if ($readabilityOutput -contains 'MARKDOWN_FORMAT: incomplete') { $issues.Add('05/06 或关联资产存在中文链接、目标、aliases 或规范文件名问题；详见发布校验输出') }
        if ($readabilityOutput -contains 'STATUS_CONSISTENCY: incomplete') { $issues.Add('阶段管理关联资产存在机器状态与中文显示不一致') }
    } catch {
        $issues.Add("共享发布校验器运行失败: $($_.Exception.Message)")
    }
}

if ($issues.Count -gt 0) {
    $issues | ForEach-Object { Write-Error $_ }
    exit 1
}

Write-Output '阶段管理结构校验通过。'
Write-Output "阶段汇报登记: $($stageReports.Count)"
Write-Output "决策记录: $($decisions.Count)"
Write-Output "正式行动记录: $($actions.Count)"
Write-Output "路线图记录: $($roadmaps.Count)"
Write-Output "联合审阅记录: $($jointReviews.Count)"
Write-Output "变更记录: $($changes.Count)"
