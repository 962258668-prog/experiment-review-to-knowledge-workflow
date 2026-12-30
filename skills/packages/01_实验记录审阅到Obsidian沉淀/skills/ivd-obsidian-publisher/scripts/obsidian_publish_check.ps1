param(
  [Parameter(Mandatory=$true)][string]$VaultPath,
  [Parameter(Mandatory=$true)][string]$ProjectDirectory,
  [string]$HandoffFile,
  [string[]]$CardFiles = @(),
  [switch]$ConfirmHistoricalVault,
  [string]$BatchId = '',
  [string]$WriteScope = ''
)
$ErrorActionPreference = 'Stop'
$historicalMarkers = @('vault_final','archive','readability_migration','snapshot','迁移','快照')
$terminologyValidator = Join-Path $PSScriptRoot 'validate_terminology_metadata.py'
$skillTerminologyLibrary = Join-Path (Split-Path -Parent $PSScriptRoot) 'references\terminology-governance-library.json'

function Read-Utf8Text([string]$Path) {
  return [IO.File]::ReadAllText($Path, (New-Object System.Text.UTF8Encoding($false)))
}

$typeLabels = @{
  RAW='原始实验记录'; SRC='外部知识来源'; HND='实验交付包'; OBS='现象卡'; ISS='开放问题卡';
  FND='证据结论卡'; RULE='经验规则卡'; REF='外部知识卡'; DEC='决策记录';
  ACT='决策后实验行动'; RM='阶段路线图'; STG='阶段汇报'; CHG='变更记录'; JR='联合审阅'; DIR='设计输入基线'
}

function Get-Frontmatter([string]$Text) {
  $match = [regex]::Match($Text, '(?s)^\uFEFF?---\s*\r?\n(.*?)\r?\n---')
  if($match.Success){ return $match.Groups[1].Value }
  return ''
}
function Get-MarkdownBody([string]$Text) {
  $body = $Text
  $match = [regex]::Match($body, '(?s)^\uFEFF?---\s*\r?\n.*?\r?\n---\s*\r?\n(.*)$')
  if($match.Success){ $body = $match.Groups[1].Value }
  $body = [regex]::Replace($body, '(?ms)^```.*?^```\s*$', '')
  return [regex]::Replace($body, '`[^`\r\n]*`', '')
}
function Get-YamlScalar([string]$Text, [string]$Field) {
  $frontmatter = Get-Frontmatter $Text
  $match = [regex]::Match($frontmatter, '(?m)^' + [regex]::Escape($Field) + ':[ \t]*["'']?([^\r\n"'']+)["'']?[ \t]*\r?$')
  if($match.Success){ return $match.Groups[1].Value.Trim() }
  return ''
}
function Get-DocumentMeta([string]$Text, [string]$RelativePath = '') {
  $normalizedRelative = $RelativePath.Replace('\','/')
  $isKnowledgeChangeSet = $normalizedRelative -match '^04_知识资产/变更集(?:/|$)'
  $isKnowledgeReviewDraft = $isKnowledgeChangeSet -and $normalizedRelative -match '知识卡审阅草案'
  $type = Get-YamlScalar $Text 'type'
  $cardType = (Get-YamlScalar $Text 'card_type').ToUpperInvariant()
  $packageId = Get-YamlScalar $Text 'package_id'
  if([string]::IsNullOrWhiteSpace($packageId)){ $packageId = Get-YamlScalar $Text '包编号' }
  $cardId = Get-YamlScalar $Text 'card_id'
  $archivedCardId = Get-YamlScalar $Text 'archived_card_id'
  $changeId = Get-YamlScalar $Text 'change_id'
  $changeSetId = Get-YamlScalar $Text 'change_set_id'
  $resolvedCardType = $cardType
  if($resolvedCardType -notmatch '^(OBS|ISS|FND|RULE|REF)$' -and $type.ToUpperInvariant() -match '^(OBS|ISS|FND|RULE|REF)$'){
    $resolvedCardType = $Matches[1]
  }
  if($resolvedCardType -notmatch '^(OBS|ISS|FND|RULE|REF)$' -and $archivedCardId -match '^(OBS|ISS|FND|RULE|REF)-'){
    $resolvedCardType = $Matches[1]
  }
  if($resolvedCardType -notmatch '^(OBS|ISS|FND|RULE|REF)$' -and $cardId -and $normalizedRelative -match '^04_知识资产/[^/]*_(OBS|ISS|FND|RULE|REF)/'){
    $resolvedCardType = $Matches[1]
  }
  $prefix = ''; $label = ''; $id = ''
  if($resolvedCardType -match '^(OBS|ISS|FND|RULE|REF)$'){
    $prefix=$resolvedCardType; $label=$typeLabels[$prefix]; $id=$cardId
    if([string]::IsNullOrWhiteSpace($id)){ $id=$archivedCardId }
  } elseif($type -eq 'raw-source'){
    $prefix='RAW'; $label=$typeLabels.RAW; $id=Get-YamlScalar $Text 'source_id'
  } elseif($type -eq 'knowledge-source'){
    $prefix='SRC'; $label=$typeLabels.SRC; $id=Get-YamlScalar $Text 'source_id'
  } elseif($type -eq 'handoff'){
    $prefix='HND'; $label=$typeLabels.HND; $id=$packageId
  } elseif($type -eq 'decision-record'){
    $prefix='DEC'; $label=$typeLabels.DEC; $id=Get-YamlScalar $Text 'decision_id'
  } elseif($type -eq 'decision-action'){
    $prefix='ACT'; $label=$typeLabels.ACT; $id=Get-YamlScalar $Text 'action_id'
  } elseif($type -eq 'roadmap'){
    $prefix='RM'; $label=$typeLabels.RM; $id=Get-YamlScalar $Text 'roadmap_id'
  } elseif($type -eq 'stage-report'){
    $prefix='STG'; $label=$typeLabels.STG; $id=Get-YamlScalar $Text 'report_id'
  } elseif($type -in @('project-input-change','change-record') -or $type -match '(?:^|-)change-set$' -or $changeId -or $changeSetId -or ($isKnowledgeChangeSet -and -not $isKnowledgeReviewDraft -and $type -ne 'knowledge-card-version-snapshot')){
    $prefix='CHG'; $label=$typeLabels.CHG; $id=$changeId
    if([string]::IsNullOrWhiteSpace($id)){ $id=$changeSetId }
  } elseif($type -eq 'joint-review'){
    $prefix='JR'; $label=$typeLabels.JR; $id=Get-YamlScalar $Text 'review_id'
    if([string]::IsNullOrWhiteSpace($id)){ $id=Get-YamlScalar $Text 'joint_review_id' }
  } elseif($type -eq 'design-input-baseline'){
    $prefix='DIR'; $label=$typeLabels.DIR; $id=Get-YamlScalar $Text 'design_input_id'
  } elseif($packageId -and ([string]::IsNullOrWhiteSpace($type) -or $normalizedRelative -match '^03_交付包_handoff/')){
    $prefix='HND'; $label=$typeLabels.HND; $id=$packageId
  }
  return [pscustomobject]@{ Type=$type; Prefix=$prefix; Label=$label; Id=$id; CardType=$resolvedCardType }
}
function Has-Heading([string]$Text, [string[]]$Candidates) {
  foreach($candidate in $Candidates){
    if($Text -match '(?m)^##\s+' + [regex]::Escape($candidate) + '\s*$'){ return $true }
  }
  return $false
}
function Add-WikilinkIssue([string]$Text, [string]$Target, [string]$Context, [System.Collections.IList]$Issues) {
  $normalized = $Text.Replace('\|','|')
  if($normalized -notmatch ('\[\[' + [regex]::Escape($Target) + '(?:\||\]\])')) {
    [void]$Issues.Add("$Context 缺少 Obsidian Wikilink: $Target")
  }
}
function Add-StateConsistencyIssue([string]$Text, [string]$Context, [System.Collections.IList]$Issues) {
  $isFormal = $Text -match '(?m)^status:\s*(?:approved|published)\s*$'
  if(-not $isFormal){ return }
  # A published handoff or approved change set may legitimately describe
  # related cards that are still awaiting their separate approval gate.  Only
  # inspect this document's frontmatter status labels; scanning the whole body
  # confuses related-asset states with the owning document's state.
  $statusScope = Get-Frontmatter $Text
  foreach($pattern in @('pending_user_approval','等待用户审核确认','等待审核确认','未写入\s*Obsidian','不写入\s*Obsidian')){
    if($statusScope -match $pattern){ [void]$Issues.Add("$Context 状态不一致：正式状态仍包含待审核或未发布表述（$($Matches[0])）") }
  }
}
function Get-AliasValues([string]$Text) {
  $frontmatter = Get-Frontmatter $Text
  # Keep horizontal whitespace on the key line separate from the following
  # indented YAML sequence. `\s*` can consume the newline and make the first
  # `- alias` item look like an inline scalar.
  $match = [regex]::Match($frontmatter, '(?m)^aliases:[ \t]*(?<inline>[^\r\n]*)(?<block>(?:\r?\n[ \t]+.*)*)')
  $values = [System.Collections.Generic.List[string]]::new()
  if($match.Success){
    $inline=$match.Groups['inline'].Value.Trim().Trim('[',']')
    if($inline){ foreach($item in $inline.Split(',')){ [void]$values.Add($item.Trim().Trim('"',"'")) } }
    foreach($line in ($match.Groups['block'].Value -split '\r?\n')){
      if($line -match '^\s*-\s*(.+?)\s*$'){ [void]$values.Add($Matches[1].Trim().Trim('"',"'")) }
    }
  }
  return @($values | Where-Object { -not [string]::IsNullOrWhiteSpace($_) } | Select-Object -Unique)
}
function Get-RelativePath([string]$BasePath, [string]$ChildPath) {
  # Windows PowerShell 5 lacks [IO.Path]::GetRelativePath; both paths are
  # inside the project tree, so a normalized prefix removal is sufficient.
  $base = (Resolve-Path -LiteralPath $BasePath).Path.TrimEnd('\') + '\'
  $child = (Resolve-Path -LiteralPath $ChildPath).Path
  if($child.StartsWith($base, [System.StringComparison]::OrdinalIgnoreCase)) {
    return $child.Substring($base.Length)
  }
  return $child
}
function Add-AliasIssue([string]$Text, [string]$Expected, [string]$Context, [System.Collections.IList]$Issues) {
  $values = @(Get-AliasValues $Text)
  if(-not $values.Count){
    [void]$Issues.Add("$Context 缺少 aliases，无法保留稳定 ID/旧名称")
  }
}
function Convert-ToProjectRelative([string]$Path) {
  $candidate = $Path.Trim().Replace('\','/')
  if([string]::IsNullOrWhiteSpace($candidate)){ return '' }
  $projectName = (Split-Path -Leaf $ProjectDirectory).Replace('\','/')
  if($candidate.StartsWith("$projectName/", [System.StringComparison]::OrdinalIgnoreCase)){
    $candidate = $candidate.Substring($projectName.Length + 1)
  }
  try {
    $root = (Resolve-Path -LiteralPath $ProjectDirectory).Path.TrimEnd('\')
    $full = if([IO.Path]::IsPathRooted($candidate)) {
      [IO.Path]::GetFullPath($candidate)
    } else {
      [IO.Path]::GetFullPath((Join-Path $root ($candidate.Replace('/','\'))))
    }
    $prefix = $root + '\'
    if(-not $full.StartsWith($prefix, [System.StringComparison]::OrdinalIgnoreCase)){ return '' }
    return $full.Substring($prefix.Length).Replace('\','/')
  } catch {
    return ''
  }
}
function Resolve-LinkTarget([string]$Target, [string]$SourceRelative = '') {
  $target = [Uri]::UnescapeDataString((($Target -split '[#^]', 2)[0]).Trim().Replace('\','/'))
  if([string]::IsNullOrWhiteSpace($target)){ return @() }
  $projectName = (Split-Path -Leaf $ProjectDirectory).Replace('\','/')
  if($target.StartsWith("$projectName/", [System.StringComparison]::OrdinalIgnoreCase)){
    $target = $target.Substring($projectName.Length + 1)
  }
  $candidates = [System.Collections.Generic.List[string]]::new()
  $source = $SourceRelative.Replace('\','/')
  if([IO.Path]::IsPathRooted($source)){
    $source = (Get-RelativePath $ProjectDirectory $source).Replace('\','/')
  }
  if($target -match '^(?:\.\.?/)+'){
    $sourceDir = Split-Path -Parent $source
    if([string]::IsNullOrWhiteSpace($sourceDir)){ $sourceDir = '.' }
    $relativeCandidate = Convert-ToProjectRelative (Join-Path $sourceDir ($target.Replace('/','\')))
    if($relativeCandidate){ [void]$candidates.Add($relativeCandidate) }
  }
  $directCandidate = Convert-ToProjectRelative $target
  if($directCandidate -and $candidates -notcontains $directCandidate){ [void]$candidates.Add($directCandidate) }
  foreach($candidate in $candidates){
    if($script:filesByRelative.ContainsKey($candidate)){ return @($script:filesByRelative[$candidate]) }
    if(-not [IO.Path]::GetExtension($candidate) -and $script:notesByRelative.ContainsKey($candidate)){
      return @($script:notesByRelative[$candidate])
    }
    if(-not [IO.Path]::GetExtension($candidate) -and $script:filesByRelative.ContainsKey("$candidate.md")){
      return @($script:filesByRelative["$candidate.md"])
    }
  }
  $stem = Split-Path -Leaf $target
  if($stem.EndsWith('.md')){ $stem = $stem.Substring(0, $stem.Length - 3) }
  if($script:notesByStem.ContainsKey($stem)){ return @($script:notesByStem[$stem]) }
  $name = Split-Path -Leaf $target
  if($script:filesByName.ContainsKey($name)){ return @($script:filesByName[$name]) }
  return @()
}
function Add-ReadableLinkIssues([string]$Text, [string]$Context, [System.Collections.IList]$Issues) {
  $body = Get-MarkdownBody $Text
  foreach($match in [regex]::Matches($body, '\[\[([^\]]+)\]\]')){
    if($match.Index -gt 0 -and $body[$match.Index-1] -eq '!'){ continue }
    $inner = $match.Groups[1].Value.Replace('\|','|')
    $parts = $inner.Split('|',2)
    $target = $parts[0].Trim()
    if($target.StartsWith('#')){
      $heading = $target.Substring(1).Trim()
      if([string]::IsNullOrWhiteSpace($heading) -or $body -notmatch ('(?m)^#{1,6}\s+' + [regex]::Escape($heading) + '(?:\s+#+)?\s*$')){
        [void]$Issues.Add("$Context 的本页标题链接不存在: $target")
      }
      continue
    }
    $resolved = @(Resolve-LinkTarget $target $Context)
    if($resolved.Count -eq 0){
      [void]$Issues.Add("$Context 的 Wikilink 目标不存在: $target")
      continue
    }
    if($resolved.Count -gt 1 -and $target -notmatch '[\\/]'){
      [void]$Issues.Add("$Context 的 Wikilink 目标不唯一，应使用规范相对路径: $target")
      continue
    }
    # Local non-Markdown assets (PPTX, YAML, JSON, images) are valid targets;
    # this checker only applies managed alias rules to Markdown notes.
    if([IO.Path]::GetExtension($resolved[0].FullName).ToLowerInvariant() -ne '.md'){ continue }
    $targetText = Read-Utf8Text $resolved[0].FullName
    $targetRelative = (Get-RelativePath $ProjectDirectory $resolved[0].FullName).Replace('\','/')
    $targetMeta = Get-DocumentMeta $targetText $targetRelative
    if([string]::IsNullOrWhiteSpace($targetMeta.Prefix)){ continue }
    if($parts.Count -ne 2){
      [void]$Issues.Add("$Context 存在裸 Wikilink: [[$inner]]")
      continue
    }
    $alias = $parts[1].Trim()
    $aliasMatch = [regex]::Match($alias, '^([A-Z]+)｜([^：\r\n]+)：(.+)$')
    if(-not $aliasMatch.Success -or [string]::IsNullOrWhiteSpace($aliasMatch.Groups[3].Value)){
      [void]$Issues.Add("$Context 的 Wikilink 别名格式错误: [[$inner]]")
      continue
    }
    $snapshotAlias = ($targetMeta.Type -eq 'knowledge-card-version-snapshot' -and
      $aliasMatch.Groups[1].Value -eq $targetMeta.Prefix -and
      $aliasMatch.Groups[2].Value -eq ($targetMeta.Label + '版本快照'))
    if((-not $snapshotAlias) -and
       ($aliasMatch.Groups[1].Value -ne $targetMeta.Prefix -or $aliasMatch.Groups[2].Value -ne $targetMeta.Label)){
      [void]$Issues.Add("$Context 的 Wikilink 类型与目标不一致: [[$inner]]，目标应为 $($targetMeta.Prefix)｜$($targetMeta.Label)")
    }
  }
}

if(-not (Test-Path -LiteralPath $VaultPath)){ throw "Vault 不存在: $VaultPath" }
if(-not (Test-Path -LiteralPath $ProjectDirectory)){ throw "项目目录不存在: $ProjectDirectory" }
$VaultPath = (Resolve-Path -LiteralPath $VaultPath).Path
$ProjectDirectory = (Resolve-Path -LiteralPath $ProjectDirectory).Path
$normalizedVault = $VaultPath.Replace('\','/').ToLowerInvariant()
if((-not $ConfirmHistoricalVault) -and @($historicalMarkers | Where-Object {$normalizedVault.Contains($_)}).Count){
  throw "VaultPath 包含历史/迁移特征；如确需使用，请显式传入 -ConfirmHistoricalVault: $VaultPath"
}
$vaultPrefix = $VaultPath.TrimEnd('\') + '\'
if(($ProjectDirectory -ne $VaultPath) -and (-not $ProjectDirectory.StartsWith($vaultPrefix, [System.StringComparison]::OrdinalIgnoreCase))){
  throw "ProjectDirectory 必须位于 VaultPath 内: $ProjectDirectory"
}
if([string]::IsNullOrWhiteSpace($BatchId)){ $BatchId = 'UNSPECIFIED-CHECK' }
if([string]::IsNullOrWhiteSpace($WriteScope)){ $WriteScope = 'read_only_validation' }
Write-Output "VAULT_PATH: $VaultPath"
Write-Output "PROJECT_DIRECTORY: $ProjectDirectory"
Write-Output "WRITE_SCOPE: $WriteScope"
Write-Output "BATCH_ID: $BatchId"
$vaultTerminologyLibrary = Join-Path $VaultPath '06_索引与日志\术语治理库\terminology-governance-library.json'
if(-not (Test-Path -LiteralPath $terminologyValidator)){ throw "缺少术语元数据校验器: $terminologyValidator" }
& python $terminologyValidator --library $skillTerminologyLibrary --vault-library $vaultTerminologyLibrary --project-directory $ProjectDirectory
if($LASTEXITCODE -ne 0){ throw '术语元数据校验失败：存在缺失字段、非规范词、未批准词、类型不适用词或治理库不同步' }
$required = @(
  '02_原始资料_raw\实验记录','03_交付包_handoff\已确认发布',
  '04_知识资产\现象卡_OBS','04_知识资产\开放问题_ISS','04_知识资产\证据结论_FND',
  '04_知识资产\经验规则_RULE','04_知识资产\外部知识_REF','04_知识资产\变更集',
  '05_阶段管理','06_索引与日志'
)
$missing = @($required | Where-Object { -not (Test-Path -LiteralPath (Join-Path $ProjectDirectory $_)) })
if($missing.Count){ Write-Output "MISSING_DIRECTORIES: $($missing -join ', ')" } else { Write-Output 'MISSING_DIRECTORIES: none' }

$all = @(Get-ChildItem -LiteralPath $ProjectDirectory -Recurse -File -Filter '*.md')
$script:notesByRelative = @{}
$script:notesByStem = @{}
$script:filesByRelative = @{}
$script:filesByName = @{}
$allFiles = @(Get-ChildItem -LiteralPath $ProjectDirectory -Recurse -File)
foreach($file in $allFiles){
  $relative = (Get-RelativePath $ProjectDirectory $file.FullName).Replace('\','/')
  $script:filesByRelative[$relative] = $file
  if(-not $script:filesByName.ContainsKey($file.Name)){ $script:filesByName[$file.Name]=@() }
  $script:filesByName[$file.Name] = @($script:filesByName[$file.Name]) + $file
}
foreach($file in $all){
  $relative = (Get-RelativePath $ProjectDirectory $file.FullName).Replace('\','/')
  $relativeTarget = [IO.Path]::ChangeExtension($relative,$null).TrimEnd('.')
  $script:notesByRelative[$relativeTarget] = $file
  if(-not $script:notesByStem.ContainsKey($file.BaseName)){ $script:notesByStem[$file.BaseName]=@() }
  $script:notesByStem[$file.BaseName] = @($script:notesByStem[$file.BaseName]) + $file
}

$metadataIssues = [System.Collections.Generic.List[string]]::new()
$formatIssues = [System.Collections.Generic.List[string]]::new()
$stateIssues = [System.Collections.Generic.List[string]]::new()
$stableInstances = @{}
$handoffPackages = [System.Collections.Generic.List[object]]::new()
$knowledgeCards = [System.Collections.Generic.List[object]]::new()
$rawRecords = [System.Collections.Generic.List[object]]::new()

foreach($file in $all){
  $relative = (Get-RelativePath $ProjectDirectory $file.FullName).Replace('\','/')
  if($relative -notmatch '^(02_原始资料_raw|03_交付包_handoff|04_知识资产|05_阶段管理|06_索引与日志)/'){ continue }
  $text = Read-Utf8Text $file.FullName
  $meta = Get-DocumentMeta $text $relative
  $isKnowledgeChangeSet = $relative -match '^04_知识资产/变更集(?:/|$)'
  $statusValue = (Get-YamlScalar $text 'status').ToLowerInvariant()
  $isKnowledgeSnapshot = $isKnowledgeChangeSet -and (Get-YamlScalar $text 'type').ToLowerInvariant() -eq 'knowledge-card-version-snapshot'
  $isKnowledgeReviewDraft = $isKnowledgeChangeSet -and (
    $relative -match '知识卡审阅草案' -or
    $statusValue -in @('pending_user_approval','draft','review_draft','candidate','proposed')
  )
  Add-ReadableLinkIssues $text $relative $formatIssues
  Add-StateConsistencyIssue $text $relative $stateIssues
  if($isKnowledgeChangeSet){
    $displayName = Get-YamlScalar $text 'display_name'
    $expectedDisplayPattern = if($isKnowledgeReviewDraft){
      '^(?:CHG｜)?知识卡审阅草案：.+$'
    } elseif($isKnowledgeSnapshot -and $meta.Prefix){
      '^'+[regex]::Escape("$($meta.Prefix)｜$($meta.Label)版本快照：")+'(?=.*[\u3400-\u9fff]).+$'
    } elseif($meta.Prefix){
      '^'+[regex]::Escape("$($meta.Prefix)｜$($meta.Label)：")+'(?=.*[\u3400-\u9fff]).+$'
    } else {
      '^(?=.*[\u3400-\u9fff]).+$'
    }
    if([string]::IsNullOrWhiteSpace($displayName) -or $displayName -notmatch $expectedDisplayPattern){
      [void]$formatIssues.Add("$relative 缺少与文档语义一致的中文 display_name")
    } elseif($text -notmatch ('(?m)^#\s+'+[regex]::Escape($displayName)+'\s*$')){
      [void]$formatIssues.Add("$relative 的 H1 与 display_name 不一致")
    }
    Add-AliasIssue $text $file.BaseName $relative $formatIssues
  }
  if($meta.Id){
    $key="$($meta.Prefix)|$($meta.Id)"
    $aliasValues = @(Get-AliasValues $text)
    Add-AliasIssue $text $meta.Id $relative $formatIssues
    $bareAlias = -not [string]::IsNullOrWhiteSpace($meta.Id) -and ($aliasValues -contains $meta.Id)
    if(-not $stableInstances.ContainsKey($key)){ $stableInstances[$key]=@() }
    $stableInstances[$key]=@($stableInstances[$key]) + [pscustomobject]@{Path=$relative;Status=(Get-YamlScalar $text 'status');Version=(Get-YamlScalar $text 'review_version');Aliases=$aliasValues;BareAlias=$bareAlias}
  }
  if($isKnowledgeChangeSet -and -not $meta.Id -and -not @(Get-AliasValues $text).Count){
    [void]$formatIssues.Add("$relative 缺少当前或历史 basename aliases")
  }
  switch($meta.Prefix){
    'RAW' {
      [void]$rawRecords.Add($file)
      foreach($heading in @('权威来源','读取与完整性','关联产出','使用边界')){
        if($text -notmatch "(?m)^##\s+$([regex]::Escape($heading))\s*$"){ [void]$formatIssues.Add("$relative 缺少原始记录章节 $heading") }
      }
      foreach($field in @('source_id','url','file_id','experiment_date')){
        if($text -notmatch "(?m)^${field}:\s*\S"){ [void]$formatIssues.Add("$relative 原始记录缺少 $field") }
      }
      $date=Get-YamlScalar $text 'experiment_date'
      if($date -notmatch '^\d{4}-\d{2}-\d{2}$'){ [void]$formatIssues.Add("$relative 缺少可用于命名的实际实验日期") }
      elseif($file.Name -notmatch ('^'+[regex]::Escape($date)+'_RAW_.+\.md$') -or $file.Name -notmatch '[\u3400-\u9fff]'){ [void]$formatIssues.Add("$relative 文件名不符合 YYYY-MM-DD_RAW_中文试验记录名称") }
    }
    'HND' {
      [void]$handoffPackages.Add($file)
      $legacyChineseHandoff = ($text -match '(?m)^包编号:') -or ($text -match '(?m)^状态:')
      $draftHandoff = $text -match '(?m)^status:\s*(?:review_draft|pending_user_approval|candidate|proposed)\s*$'
      if(-not $legacyChineseHandoff -and -not $draftHandoff){
        foreach($field in @('tags','keywords')){
          if($text -notmatch "(?m)^${field}:\s*\[(?!\s*\])[^\r\n]+\]\s*$"){ [void]$metadataIssues.Add("$relative 缺少非空 $field") }
        }
        foreach($heading in @('实验目的与设计','实验原理与文献','实验结果','分层结论','开放风险','下一步实验')){
          if($text -notmatch "(?m)^##\s+$([regex]::Escape($heading))\s*$"){ [void]$formatIssues.Add("$relative 缺少交付包章节 $heading") }
        }
        if($text -notmatch '(?m)^##\s+(?:来源|来源与关联)\s*$'){
          [void]$formatIssues.Add("$relative 缺少交付包章节 来源与关联")
        }
      }
      if([string]::IsNullOrWhiteSpace($meta.Id)){ [void]$metadataIssues.Add("$relative 交付包缺少 package_id") }
      else {
        $id=[regex]::Escape($meta.Id)
        if($file.Name -notmatch ('^\d{4}-\d{2}-\d{2}(?:至\d{4}-\d{2}-\d{2})?_HND_.+__'+$id+'(?:_v?[0-9]+(?:\.[0-9]+)*|__[^.\r\n]+(?:\.[0-9]+)*)?\.md$') -or $file.Name -notmatch '[\u3400-\u9fff]'){ [void]$formatIssues.Add("$relative 文件名不符合 实验日期_HND_中文标题__原package_id") }
      }
    }
    'SRC' {
      if([string]::IsNullOrWhiteSpace($meta.Id)){ [void]$metadataIssues.Add("$relative 外部知识来源缺少 source_id") }
      else {
        $id=[regex]::Escape($meta.Id)
        if($file.Name -notmatch ('^SRC_.+__'+$id+'(?:_v?[0-9]+(?:\.[0-9]+)*)?\.md$') -or $file.Name -notmatch '[\u3400-\u9fff]'){ [void]$formatIssues.Add("$relative 文件名不符合 SRC_中文标题__稳定source_id") }
      }
    }
    {$_ -match '^(OBS|ISS|FND|RULE|REF)$'} {
      if(-not $isKnowledgeChangeSet){
        [void]$knowledgeCards.Add($file)
        foreach($field in @('tags','keywords')){
          if($text -notmatch "(?m)^${field}:\s*\[(?!\s*\])[^\r\n]+\]\s*$"){ [void]$metadataIssues.Add("$relative 缺少非空 $field") }
        }
        $headingCandidates=@{
          OBS=@('观察与边界','观察','现象')
          ISS=@('问题与下一步','问题','开放问题','问题与判别')
          FND=@('结论与证据边界','结论','证据边界')
          RULE=@('适用条件与行动规则','适用条件','行动规则')
          REF=@('外部知识与适用边界','外部知识','适用边界')
        }[$meta.Prefix]
        if($text -notmatch '(?m)^#\s+\S'){ [void]$formatIssues.Add("$relative 缺少一级标题") }
        if(-not (Has-Heading $text $headingCandidates)){ [void]$formatIssues.Add("$relative 缺少卡型章节 $($headingCandidates[0])") }
        if($text -notmatch '(?m)^##\s+来源与关联\s*$'){ [void]$formatIssues.Add("$relative 缺少来源与关联章节") }
        if([string]::IsNullOrWhiteSpace($meta.Id)){ [void]$metadataIssues.Add("$relative 知识卡缺少 card_id") }
        else {
          $id=[regex]::Escape($meta.Id)
          if($file.Name -notmatch ('^'+$meta.Prefix+'_.+__'+$id+'(?:_v?[0-9]+(?:\.[0-9]+)*|__[^.\r\n]+(?:\.[0-9]+)*)?\.md$') -or $file.Name -notmatch '[\u3400-\u9fff]'){ [void]$formatIssues.Add("$relative 文件名不符合 TYPE_中文标题__稳定ID") }
        }
      }
    }
    {$_ -match '^(DEC|ACT|RM|STG|CHG|JR|DIR)$'} {
      if(-not $isKnowledgeChangeSet){
        $id=[regex]::Escape($meta.Id)
        if([string]::IsNullOrWhiteSpace($meta.Id)){ [void]$metadataIssues.Add("$relative 缺少阶段管理稳定 ID") }
        elseif($meta.Prefix -eq 'RM' -and $file.Name -eq 'current-roadmap.md'){ }
        elseif($file.Name -notmatch ('^'+$meta.Prefix+'_.+__'+$id+'(?:_v?[0-9]+(?:\.[0-9]+)*|__[^.\r\n]+(?:\.[0-9]+)*)?\.md$') -or $file.Name -notmatch '[\u3400-\u9fff]'){ [void]$formatIssues.Add("$relative 文件名不符合 TYPE_中文标题__稳定ID") }
      }
    }
  }
  if($text -match '```json' -or $text -match '(?s)```\s*\n\s*[\[{]'){ [void]$formatIssues.Add("$relative 正文禁止 JSON 代码块") }
}

$multiInstances = @($stableInstances.GetEnumerator() | Where-Object { @($_.Value).Count -gt 1 } | Sort-Object Name)
if($multiInstances.Count){
  Write-Output 'MULTI_INSTANCE_STABLE_IDS:'
  foreach($entry in $multiInstances){
    Write-Output "- $($entry.Name)"
    foreach($item in @($entry.Value)){ Write-Output "  - $($item.Path) | status=$($item.Status) | version=$($item.Version)" }
  }
} else { Write-Output 'MULTI_INSTANCE_STABLE_IDS: none' }

$aliasIssues = [System.Collections.Generic.List[string]]::new()
foreach($entry in $stableInstances.GetEnumerator()){
  $instances = @($entry.Value)
  $bare = @($instances | Where-Object { $_.BareAlias })
  if($bare.Count -ne 1){
    [void]$aliasIssues.Add("$($entry.Name) 的 canonical 裸稳定 ID alias 数量为 $($bare.Count)，要求恰好 1 个")
  }
}
if($aliasIssues.Count){
  Write-Output 'STABLE_ID_ALIAS_UNIQUENESS: incomplete'
  $aliasIssues | ForEach-Object { Write-Output "- $_" }
  $aliasIssues | ForEach-Object { [void]$formatIssues.Add($_) }
} else { Write-Output 'STABLE_ID_ALIAS_UNIQUENESS: complete' }

$outside = @($all | Where-Object { (Read-Utf8Text $_.FullName) -match '实验记录交付包[\\/]' })
if($outside.Count){ Write-Output 'EXTERNAL_HANDOFF_PATH_REFERENCES:'; $outside | ForEach-Object FullName } else { Write-Output 'EXTERNAL_HANDOFF_PATH_REFERENCES: none detected' }
if($metadataIssues.Count){ Write-Output 'SEARCH_METADATA: incomplete'; $metadataIssues | ForEach-Object {Write-Output "- $_"} } else { Write-Output 'SEARCH_METADATA: complete' }
if($formatIssues.Count){ Write-Output 'MARKDOWN_FORMAT: incomplete'; $formatIssues | ForEach-Object {Write-Output "- $_"} } else { Write-Output 'MARKDOWN_FORMAT: complete' }
if($stateIssues.Count){ Write-Output 'STATUS_CONSISTENCY: incomplete'; $stateIssues | ForEach-Object {Write-Output "- $_"} } else { Write-Output 'STATUS_CONSISTENCY: complete' }

if(-not [string]::IsNullOrWhiteSpace($HandoffFile)){
  if(-not (Test-Path -LiteralPath $HandoffFile)){ throw "交付包不存在: $HandoffFile" }
  $handoffText = Read-Utf8Text $HandoffFile
  $handoffStem = [IO.Path]::GetFileNameWithoutExtension($HandoffFile)
  $sourceDocIds = @([regex]::Matches($handoffText, 'https://docs\.qq\.com/sheet/([A-Za-z0-9_-]+)') | ForEach-Object {$_.Groups[1].Value} | Sort-Object -Unique)
  $traceIssues = [System.Collections.Generic.List[string]]::new()
  $matchedRawFiles = [System.Collections.Generic.List[object]]::new()
  Add-StateConsistencyIssue $handoffText $HandoffFile $traceIssues
  Add-ReadableLinkIssues $handoffText $HandoffFile $traceIssues
  if(-not $sourceDocIds.Count){ [void]$traceIssues.Add('交付包未包含可核对的腾讯文档来源 ID') }
  foreach($docId in $sourceDocIds){
    $matches = @($rawRecords | Where-Object { (Read-Utf8Text $_.FullName) -match [regex]::Escape("docs.qq.com/sheet/$docId") })
    if($matches.Count -ne 1){ [void]$traceIssues.Add("来源 $docId 对应的原始记录数量为 $($matches.Count)，要求恰好 1 条"); continue }
    $rawText=Read-Utf8Text $matches[0].FullName
    [void]$matchedRawFiles.Add($matches[0])
    $rawStem=$matches[0].BaseName
    Add-WikilinkIssue $rawText $handoffStem "原始记录 $rawStem" $traceIssues
    Add-WikilinkIssue $handoffText $rawStem "交付包 $handoffStem" $traceIssues
  }
  foreach($card in $CardFiles){
    if(-not (Test-Path -LiteralPath $card)){ [void]$traceIssues.Add("知识卡不存在: $card"); continue }
    $cardText=Read-Utf8Text $card
    Add-StateConsistencyIssue $cardText $card $traceIssues
    Add-ReadableLinkIssues $cardText $card $traceIssues
    Add-WikilinkIssue $cardText $handoffStem "知识卡 $card" $traceIssues
    foreach($raw in $matchedRawFiles){ Add-WikilinkIssue $cardText $raw.BaseName "知识卡 $card" $traceIssues }
  }
  if($traceIssues.Count){
    Write-Output 'TRACEABILITY_CHAIN: incomplete'
    $traceIssues | ForEach-Object {Write-Output "- $_"}
    throw '发布不完整：原始记录、交付包与知识卡的追溯链未闭合'
  }
  Write-Output "TRACEABILITY_CHAIN: complete ($($sourceDocIds.Count) source records, $($CardFiles.Count) cards)"
}

Write-Output "MARKDOWN_FILES: $($all.Count)"
Write-Output "RAW_RECORDS: $($rawRecords.Count)"
Write-Output "HANDOFF_PACKAGES: $($handoffPackages.Count)"
Write-Output "KNOWLEDGE_CARDS: $($knowledgeCards.Count)"
Write-Output "CHECK_ROOT: $ProjectDirectory"
