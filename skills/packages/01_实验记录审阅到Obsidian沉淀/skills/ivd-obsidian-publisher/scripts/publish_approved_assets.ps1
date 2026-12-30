param(
  [Parameter(Mandatory=$true)][string]$VaultPath,
  [Parameter(Mandatory=$true)][string]$TargetDirectory,
  [Parameter(Mandatory=$true)][string]$PackageJson,
  [Parameter(Mandatory=$true)][string]$HandoffMarkdown,
  [Parameter(Mandatory=$true)][string[]]$RawSourceFiles,
  [string[]]$CardFiles = @(),
  [Parameter(Mandatory=$true)][string]$ApprovedBy,
  [Parameter(Mandatory=$true)][string]$ApprovalScope,
  [string]$BatchId = '',
  [string]$WriteScope = '',
  [string]$AttachmentManifest = '',
  [switch]$ConfirmHistoricalVault,
  [switch]$Commit
)
$ErrorActionPreference = 'Stop'
$historicalMarkers = @('vault_final','archive','readability_migration','snapshot','迁移','快照')
$normalizedVault = $VaultPath.Replace('\','/').ToLowerInvariant()
if((-not $ConfirmHistoricalVault) -and @($historicalMarkers | Where-Object {$normalizedVault.Contains($_)}).Count){
  throw "VaultPath 包含历史/迁移特征；如确需使用，请显式传入 -ConfirmHistoricalVault: $VaultPath"
}
if($Commit -and ([string]::IsNullOrWhiteSpace($BatchId) -or [string]::IsNullOrWhiteSpace($WriteScope))){
  throw '正式提交必须显式提供 -BatchId 和 -WriteScope；候选关系不由该脚本写回'
}
$terminologyValidator = Join-Path $PSScriptRoot 'validate_terminology_metadata.py'
$skillTerminologyLibrary = Join-Path (Split-Path -Parent $PSScriptRoot) 'references\terminology-governance-library.json'
$typeLabels = @{
  RAW='原始实验记录'; HND='实验交付包'; OBS='现象卡'; ISS='开放问题卡';
  FND='证据结论卡'; RULE='经验规则卡'; REF='外部知识卡'; DEC='决策记录';
  ACT='决策后实验行动'; RM='阶段路线图'; STG='阶段汇报'; CHG='变更记录';
  JR='联合审阅'
}
function Assert-Wikilink([string]$Text, [string]$Target, [string]$Context) {
  $normalized = $Text.Replace('\|','|')
  if($normalized -notmatch ('\[\[' + [regex]::Escape($Target) + '(?:\||\]\])')) {
    throw "$Context 缺少 Obsidian Wikilink: $Target"
  }
}
function Get-MarkdownBody([string]$Text) {
  $body = $Text
  if($body -match '(?s)^\uFEFF?---\s*\r?\n.*?\r?\n---\s*\r?\n(.*)$'){ $body = $Matches[1] }
  return [regex]::Replace($body, '(?ms)^```.*?^```\s*$', '')
}
function Assert-ReadableWikilinks([string]$Text, [string]$Context) {
  $body = Get-MarkdownBody $Text
  $allowed = 'RAW|HND|OBS|ISS|FND|RULE|REF|DEC|ACT|RM|STG|CHG|JR'
  foreach($match in [regex]::Matches($body, '\[\[([^\]]+)\]\]')){
    $inner = $match.Groups[1].Value.Replace('\|','|')
    $aliasMatch = [regex]::Match($inner, '^([^|]+)\|(' + $allowed + ')｜([^：\r\n]+)：(.+)$')
    if(-not $aliasMatch.Success -or -not $typeLabels.ContainsKey($aliasMatch.Groups[2].Value) -or $aliasMatch.Groups[3].Value -ne $typeLabels[$aliasMatch.Groups[2].Value] -or [string]::IsNullOrWhiteSpace($aliasMatch.Groups[4].Value)){
      throw "$Context 存在不符合人机双层格式的 Wikilink: [[$inner]]"
    }
  }
}
function Get-YamlScalar([string]$Text, [string]$Field) {
  $match = [regex]::Match($Text, '(?m)^' + [regex]::Escape($Field) + ':\s*["'']?([^\r\n"'']+)["'']?\s*$')
  if($match.Success){ return $match.Groups[1].Value.Trim() }
  return ''
}
function Assert-AliasContains([string]$Text, [string]$Expected, [string]$Context) {
  $frontmatter = if($Text -match '(?s)^\uFEFF?---\s*\r?\n(.*?)\r?\n---'){ $Matches[1] } else { '' }
  $match = [regex]::Match($frontmatter, '(?ms)^aliases:\s*(?<inline>[^\r\n]*)(?<block>(?:\r?\n[ \t]+.*)*)')
  $values = [System.Collections.Generic.List[string]]::new()
  if($match.Success){
    $inline=$match.Groups['inline'].Value.Trim().Trim('[',']')
    if($inline){ foreach($item in $inline.Split(',')){ [void]$values.Add($item.Trim().Trim('"',"'")) } }
    foreach($line in ($match.Groups['block'].Value -split '\r?\n')){
      if($line -match '^\s*-\s*(.+?)\s*$'){ [void]$values.Add($Matches[1].Trim().Trim('"',"'")) }
    }
  }
  if(-not $match.Success -or $values -notcontains $Expected){
    throw "$Context 的 aliases 未保留稳定 ID/旧名称: $Expected"
  }
}
function Assert-PublishedStateText([string]$Text, [string]$Context) {
  $statusScope = $Text
  if($Text -match '(?s)^\uFEFF?---\s*\r?\n(.*?)\r?\n---'){ $statusScope = $Matches[1] }
  $forbidden = @(
    'pending_user_approval',
    '等待用户审核确认',
    '等待审核确认',
    '未写入\s*Obsidian',
    '不写入\s*Obsidian'
  )
  foreach($pattern in $forbidden){
    if($statusScope -match $pattern){
      throw "$Context 状态不一致：正式发布内容仍包含待审核或未发布表述（$($Matches[0])）"
    }
  }
}
function Invoke-TerminologyValidation([string[]]$Arguments) {
  if(-not (Test-Path -LiteralPath $terminologyValidator)){ throw "缺少术语元数据校验器: $terminologyValidator" }
  & python $terminologyValidator --library $skillTerminologyLibrary @Arguments
  if($LASTEXITCODE -ne 0){ throw '术语元数据校验失败：只能发布适用于目标类型的 approved canonical；未知词须先进入 candidate 人工审核闸口' }
}
if(-not (Test-Path -LiteralPath $VaultPath)){ throw "Vault 不存在: $VaultPath" }
if(-not (Test-Path -LiteralPath $TargetDirectory)){ throw "目标目录不存在: $TargetDirectory" }
$vaultTerminologyLibrary = Join-Path $TargetDirectory '06_索引与日志\术语治理库\terminology-governance-library.json'
$pkg = Get-Content -Raw -LiteralPath $PackageJson | ConvertFrom-Json
if($pkg.status -ne 'published'){ throw "交付包必须是 published（已确认发布），当前为 $($pkg.status)" }
foreach($field in @('tags','keywords')){
  $values = @($pkg.$field)
  if(-not $values.Count -or @($values | Where-Object {[string]::IsNullOrWhiteSpace([string]$_)}).Count){ throw "交付包 $field（$(@{tags='标签';keywords='关键词'}[$field])）必须是非空数组" }
  if(@($values | Sort-Object -Unique).Count -ne $values.Count){ throw "交付包 $field 不得包含重复值" }
}
if(-not (Test-Path -LiteralPath $HandoffMarkdown)){ throw "交付包 Markdown 不存在: $HandoffMarkdown" }
if(-not $RawSourceFiles.Count){ throw '必须提供至少一条原始实验记录登记' }
if([string]::IsNullOrWhiteSpace($ApprovedBy) -or [string]::IsNullOrWhiteSpace($ApprovalScope)){ throw '必须提供批准人和批准范围' }
Invoke-TerminologyValidation @('--vault-library',$vaultTerminologyLibrary,'--json',$PackageJson,'--document-type','HND')
$markdownValidationArguments = [System.Collections.Generic.List[string]]::new()
foreach($argument in @('--vault-library',$vaultTerminologyLibrary,'--markdown',$HandoffMarkdown)){ [void]$markdownValidationArguments.Add($argument) }
foreach($raw in $RawSourceFiles){ [void]$markdownValidationArguments.Add('--markdown'); [void]$markdownValidationArguments.Add($raw) }
foreach($card in $CardFiles){ [void]$markdownValidationArguments.Add('--markdown'); [void]$markdownValidationArguments.Add($card) }
Invoke-TerminologyValidation $markdownValidationArguments.ToArray()
$handoffDir = Join-Path $TargetDirectory '03_交付包_handoff\已确认发布'
$rawDir = Join-Path $TargetDirectory '02_原始资料_raw\实验记录'
$knowledgeRoot = Join-Path $TargetDirectory '04_知识资产'
foreach($d in @($handoffDir,$rawDir,$knowledgeRoot)){ if(-not (Test-Path -LiteralPath $d)){ throw "缺少固定目录: $d" } }
$stage = Join-Path ([IO.Path]::GetTempPath()) ('ivd-publish-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $stage | Out-Null
try {
  $pkgName = [IO.Path]::GetFileName($PackageJson)
  Copy-Item -LiteralPath $PackageJson -Destination (Join-Path $stage $pkgName)
  $handoffName = [IO.Path]::GetFileName($HandoffMarkdown)
  $handoffStem = [IO.Path]::GetFileNameWithoutExtension($HandoffMarkdown)
  $handoffText = Get-Content -Raw -LiteralPath $HandoffMarkdown
  if($handoffText -notmatch '(?m)^status:\s*published\s*$'){ throw "交付包 Markdown 不是 published（已确认发布）: $HandoffMarkdown" }
  Assert-PublishedStateText $handoffText "交付包 $HandoffMarkdown"
  Assert-ReadableWikilinks $handoffText "交付包 $HandoffMarkdown"
  $packageId = [string]$pkg.package_id
  if([string]::IsNullOrWhiteSpace($packageId)){ throw '交付包 JSON 缺少 package_id' }
  if($handoffName -notmatch ('^\d{4}-\d{2}-\d{2}(?:至\d{4}-\d{2}-\d{2})?_HND_.+__' + [regex]::Escape($packageId) + '(?:_v?[0-9]+(?:\.[0-9]+)*|__[^.\r\n]+(?:\.[0-9]+)*)?\.md$') -or $handoffName -notmatch '[\u3400-\u9fff]'){
    throw "交付包文件名不符合 实验日期_HND_中文标题__原package_id: $handoffName"
  }
  Assert-AliasContains $handoffText $packageId "交付包 $HandoffMarkdown"
  foreach($field in @('tags','keywords')){
    if($handoffText -notmatch "(?m)^${field}:\s*\[(?!\s*\])[^\r\n]+\]\s*$"){ throw "交付包 Markdown 缺少非空 $field（$(@{tags='标签';keywords='关键词'}[$field])）: $HandoffMarkdown" }
  }
  Copy-Item -LiteralPath $HandoffMarkdown -Destination (Join-Path $stage $handoffName)
  $rawStage = Join-Path $stage 'raw'; New-Item -ItemType Directory -Path $rawStage | Out-Null
  foreach($raw in $RawSourceFiles){
    if(-not (Test-Path -LiteralPath $raw)){ throw "原始记录登记不存在: $raw" }
    $rawText = Get-Content -Raw -LiteralPath $raw
    foreach($requiredPattern in @('(?m)^type:\s*raw-source\s*$','(?m)^source_id:\s*\S+','(?m)^url:\s*https://docs\.qq\.com/','(?m)^file_id:\s*\S+','(?m)^sheet_ids?:\s*\S+')){
      if($rawText -notmatch $requiredPattern){ throw "原始记录登记缺少必填追溯字段（$requiredPattern）: $raw" }
    }
    Assert-ReadableWikilinks $rawText "原始记录 $raw"
    $rawDate = Get-YamlScalar $rawText 'experiment_date'
    $rawSourceId = Get-YamlScalar $rawText 'source_id'
    $rawName = [IO.Path]::GetFileName($raw)
    if($rawDate -notmatch '^\d{4}-\d{2}-\d{2}$' -or $rawName -notmatch ('^' + [regex]::Escape($rawDate) + '_RAW_.+\.md$') -or $rawName -notmatch '[\u3400-\u9fff]'){
      throw "原始记录文件名必须使用实际 experiment_date 和 RAW 中文标题: $rawName"
    }
    Assert-AliasContains $rawText $rawSourceId "原始记录 $raw"
    $rawStem = [IO.Path]::GetFileNameWithoutExtension($raw)
    if($rawText -notmatch [regex]::Escape($handoffStem)){ throw "原始记录未链接交付包 $handoffStem : $raw" }
    if($handoffText -notmatch [regex]::Escape($rawStem)){ throw "交付包未反向链接原始记录 $rawStem" }
    Assert-Wikilink $rawText $handoffStem "原始记录 $raw"
    Assert-Wikilink $handoffText $rawStem "交付包 $HandoffMarkdown"
    Copy-Item -LiteralPath $raw -Destination (Join-Path $rawStage ([IO.Path]::GetFileName($raw)))
  }
  $sourceDocIds = @($pkg.source_refs | ForEach-Object {
    $sourceUrl = if($_.url){ [string]$_.url } elseif($_.tencent_doc_url){ [string]$_.tencent_doc_url } else { '' }
    if($sourceUrl -match 'https://docs\.qq\.com/sheet/([A-Za-z0-9_-]+)'){ $Matches[1] }
  } | Sort-Object -Unique)
  foreach($docId in $sourceDocIds){
    $matches = @($RawSourceFiles | Where-Object { (Get-Content -Raw -LiteralPath $_) -match [regex]::Escape("docs.qq.com/sheet/$docId") })
    if($matches.Count -ne 1){ throw "来源 $docId 对应的原始记录数量为 $($matches.Count)，要求恰好 1 条" }
  }
  $cardsStage = Join-Path $stage 'cards'; New-Item -ItemType Directory -Path $cardsStage | Out-Null
  foreach($card in $CardFiles){
    if(-not (Test-Path -LiteralPath $card)){ throw "知识卡不存在: $card" }
    $text = Get-Content -Raw -LiteralPath $card
    if($text -notmatch '(?m)^status:\s*approved\s*$'){ throw "知识卡不是 approved（已批准）: $card" }
    if($text -notmatch '(?m)^approved_by:\s*\S+'){ throw "知识卡缺少 approved_by: $card" }
    Assert-PublishedStateText $text "知识卡 $card"
    Assert-ReadableWikilinks $text "知识卡 $card"
    foreach($field in @('tags','keywords')){
      if($text -notmatch "(?m)^${field}:\s*\[(?!\s*\])[^\r\n]+\]\s*$"){ throw "知识卡缺少非空 $field（$(@{tags='标签';keywords='关键词'}[$field])）: $card" }
    }
    Assert-Wikilink $text $handoffStem "知识卡 $card"
    foreach($raw in $RawSourceFiles){
      Assert-Wikilink $text ([IO.Path]::GetFileNameWithoutExtension($raw)) "知识卡 $card"
    }
    $cardId = Get-YamlScalar $text 'card_id'
    $cardType = Get-YamlScalar $text 'card_type'
    $cardName = [IO.Path]::GetFileName($card)
    if([string]::IsNullOrWhiteSpace($cardId) -or $cardType -notmatch '^(OBS|ISS|FND|RULE|REF)$' -or $cardName -notmatch ('^' + [regex]::Escape($cardType) + '_.+__' + [regex]::Escape($cardId) + '(?:_v?[0-9]+(?:\.[0-9]+)*|__[^.\r\n]+(?:\.[0-9]+)*)?\.md$') -or $cardName -notmatch '[\u3400-\u9fff]'){
      throw "知识卡文件名不符合 TYPE_中文标题__稳定ID: $cardName"
    }
    Assert-AliasContains $text $cardId "知识卡 $card"
    Copy-Item -LiteralPath $card -Destination (Join-Path $cardsStage ([IO.Path]::GetFileName($card)))
  }
  $destPkg = Join-Path $handoffDir $pkgName
  if(Test-Path -LiteralPath $destPkg){ throw "目标交付包已存在，拒绝覆盖: $destPkg" }
  $destHandoff = Join-Path $handoffDir $handoffName
  if(Test-Path -LiteralPath $destHandoff){ throw "目标交付包已存在，拒绝覆盖: $destHandoff" }
  foreach($f in Get-ChildItem -LiteralPath $rawStage -File){
    $destRaw = Join-Path $rawDir $f.Name
    if(Test-Path -LiteralPath $destRaw){
      if((Get-FileHash -LiteralPath $destRaw).Hash -ne (Get-FileHash -LiteralPath $f.FullName).Hash){ throw "原始记录登记已存在且内容不同，拒绝覆盖: $destRaw" }
    }
  }
  foreach($f in Get-ChildItem -LiteralPath $cardsStage -File){
    $id = (Select-String -LiteralPath $f.FullName -Pattern '(?m)^card_id:\s*(\S+)' | Select-Object -First 1).Matches.Groups[1].Value
    if([string]::IsNullOrWhiteSpace($id)){ throw "知识卡缺少 card_id: $($f.Name)" }
    $existing = @(Get-ChildItem -LiteralPath $knowledgeRoot -Recurse -File -Filter '*.md' | Where-Object {
      (Get-Content -Raw -LiteralPath $_.FullName) -match ('(?m)^card_id:\s*["'']?' + [regex]::Escape($id) + '["'']?\s*$')
    })
    if($existing.Count){ throw "稳定ID已存在，拒绝静默覆盖: $id" }
  }
  $report = [ordered]@{ status='ready'; status_label='已确认发布（published）'; vault_path=(Resolve-Path -LiteralPath $VaultPath).Path; project_directory=(Resolve-Path -LiteralPath $TargetDirectory).Path; batch_id=$BatchId; write_scope=$WriteScope; approved_by=$ApprovedBy; approval_scope=$ApprovalScope; package=$pkgName; handoff=$handoffName; raw_sources=@($RawSourceFiles | ForEach-Object {[IO.Path]::GetFileName($_)}); cards=@($CardFiles | ForEach-Object {[IO.Path]::GetFileName($_)}); committed=[bool]$Commit; relation_writeback=$false }
  if($Commit){
    if($AttachmentManifest){
      $validator = Join-Path $PSScriptRoot 'validate_registration_manifest.py'
      & python $validator --manifest $AttachmentManifest --copy-attachments --project-root $TargetDirectory
      if($LASTEXITCODE -ne 0){ throw '原件校验或入库失败。未写入笔记，请核对本批附件。' }
    }
    Copy-Item -LiteralPath $PackageJson -Destination $destPkg
    Copy-Item -LiteralPath $HandoffMarkdown -Destination $destHandoff
    foreach($f in Get-ChildItem -LiteralPath $rawStage -File){
      $destRaw = Join-Path $rawDir $f.Name
      if(-not (Test-Path -LiteralPath $destRaw)){ Copy-Item -LiteralPath $f.FullName -Destination $destRaw }
    }
    foreach($f in Get-ChildItem -LiteralPath $cardsStage -File){
      $id = (Select-String -LiteralPath $f.FullName -Pattern '(?m)^card_id:\s*(\S+)' | Select-Object -First 1).Matches.Groups[1].Value
      $text = Get-Content -Raw -LiteralPath $f.FullName
      $type = Get-YamlScalar $text 'card_type'
      $map = @{OBS='现象卡_OBS'; ISS='开放问题_ISS'; FND='证据结论_FND'; RULE='经验规则_RULE'; REF='外部知识_REF'}
      if(-not $map.ContainsKey($type)){ throw "不支持的知识卡类型，拒绝写入: $type ($($f.Name))" }
      Copy-Item -LiteralPath $f.FullName -Destination (Join-Path (Join-Path $knowledgeRoot $map[$type]) $f.Name)
    }
    $report.status='published'; $report.status_label='已确认发布（published）'
  }
  $report | ConvertTo-Json -Depth 8
} finally { Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue }
