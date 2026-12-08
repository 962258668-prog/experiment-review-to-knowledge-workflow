param(
  [Parameter(Mandatory=$true)][string]$Url,
  [Parameter(Mandatory=$true)][string]$OutputDir,
  [string[]]$IncludeSheetId = @(),
  [string[]]$ExcludeSheetId = @(),
  [string]$ExclusionReason = 'user_instruction',
  [ValidateSet('first_review','cached_review','fact_correction','data_only_check')][string]$ReviewMode = 'first_review',
  [switch]$ForceFullRead,
  [switch]$HandshakeOnly
)
$ErrorActionPreference = 'Stop'
$runId = [guid]::NewGuid().ToString()
$runStarted = [DateTimeOffset]::UtcNow
$stageTimes = [ordered]@{}
function Start-Stage([string]$Name){ $stageTimes[$Name] = [ordered]@{started_at=[DateTimeOffset]::UtcNow.ToString('o')} ; return [Diagnostics.Stopwatch]::StartNew() }
function Stop-Stage([string]$Name,[Diagnostics.Stopwatch]$Watch){ $Watch.Stop(); $stageTimes[$Name].ended_at=[DateTimeOffset]::UtcNow.ToString('o'); $stageTimes[$Name].elapsed_ms=$Watch.Elapsed.TotalMilliseconds }
function Write-Timing([string]$OutputDir,[string]$Status,[hashtable]$Extra=@{}){
  $ended=[DateTimeOffset]::UtcNow
  $payload=[ordered]@{schema_version='1.0';run_id=$runId;review_mode=$ReviewMode;status=$Status;started_at=$runStarted.ToString('o');ended_at=$ended.ToString('o');total_elapsed_ms=($ended-$runStarted).TotalMilliseconds;stages=$stageTimes}
  foreach($key in $Extra.Keys){$payload[$key]=$Extra[$key]}
  $payload | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath (Join-Path $OutputDir 'timing.json') -Encoding utf8
}
if($Url -notmatch '^https://docs\.qq\.com/(?<type>[^/]+)/(?<id>[A-Za-z0-9_-]+)'){ throw '需要完整 docs.qq.com 链接' }
$candidateId = $Matches['id']; $tab = $null
if($Url -match '[?&]tab=([^&#]+)'){ $tab = [Uri]::UnescapeDataString($Matches[1]) }
New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null
$preflightWatch=Start-Stage 'preflight'
function Invoke-McpJson([string]$Server,[string]$Tool,[hashtable]$ToolArgs){
  $json = $ToolArgs | ConvertTo-Json -Compress
  $raw = & mcporter call --server $Server --tool $Tool --args $json
  if($LASTEXITCODE -ne 0){ throw "MCP调用失败: $Server/$Tool" }
  return ($raw -join "`n" | ConvertFrom-Json)
}
function Get-StringSha256([string]$Value){
  $bytes = [Text.Encoding]::UTF8.GetBytes($Value)
  $sha = [Security.Cryptography.SHA256]::Create()
  try { return ([BitConverter]::ToString($sha.ComputeHash($bytes))).Replace('-','').ToLowerInvariant() }
  finally { $sha.Dispose() }
}
$canParallel = $PSVersionTable.PSVersion.Major -ge 7
$usedParallel = $false
if($canParallel){
  try {
    $requests = @(
      [pscustomobject]@{key='info';server='tencent-docs';tool='manage.query_file_info';args=@{file_id=$candidateId}},
      [pscustomobject]@{key='sheets';server='sheet-mcp';tool='get_sheet_info';args=@{file_url=$Url}}
    )
    $responses = @($requests | ForEach-Object -Parallel {
      $json = $_.args | ConvertTo-Json -Compress
      $raw = & mcporter call --server $_.server --tool $_.tool --args $json 2>$null
      if($LASTEXITCODE -ne 0){ throw "MCP调用失败: $($_.server)/$($_.tool)" }
      [pscustomobject]@{key=$_.key;data=($raw -join "`n" | ConvertFrom-Json)}
    } -ThrottleLimit 2)
    $info = ($responses | Where-Object key -eq 'info' | Select-Object -First 1).data
    $sheetInfo = ($responses | Where-Object key -eq 'sheets' | Select-Object -First 1).data
    $usedParallel = $null -ne $info -and $null -ne $sheetInfo
  } catch {
    $usedParallel = $false
  }
}
if(-not $usedParallel){
  $info = Invoke-McpJson 'tencent-docs' 'manage.query_file_info' @{file_id=$candidateId}
  $sheetInfo = Invoke-McpJson 'sheet-mcp' 'get_sheet_info' @{file_url=$Url}
}
if($info.error){ throw "query_file_info失败: $($info.error)" }
$docType = if($info.type){[string]$info.type}else{''}
if($docType -notin @('sheet','tencentsheet')){ throw "文档类型不是在线表格: $docType" }
$fileId = if($info.file_id){$info.file_id}else{$candidateId}
if($sheetInfo.error){ throw "sheet.get_sheet_info失败: $($sheetInfo.error)" }
$allSheets = @($sheetInfo.sheets | Where-Object {$_.sheet_type -eq 'worksheet'})
if(-not $allSheets.Count){ throw '未找到可读取的 worksheet' }
$includeIds = @($IncludeSheetId | Where-Object {-not [string]::IsNullOrWhiteSpace($_)} | Select-Object -Unique)
$excludeIds = @($ExcludeSheetId | Where-Object {-not [string]::IsNullOrWhiteSpace($_)} | Select-Object -Unique)
$conflicts = @($includeIds | Where-Object {$_ -in $excludeIds})
if($conflicts.Count){ throw "工作表同时出现在包含和排除列表: $($conflicts -join ', ')" }
$allIds = @($allSheets | ForEach-Object {[string]$_.sheet_id})
$missingIncludes = @($includeIds | Where-Object {$_ -notin $allIds})
$missingExcludes = @($excludeIds | Where-Object {$_ -notin $allIds})
if($missingIncludes.Count){ throw "包含列表中的工作表不存在: $($missingIncludes -join ', ')" }
if($missingExcludes.Count){ throw "排除列表中的工作表不存在: $($missingExcludes -join ', ')" }
if($includeIds.Count){
  $candidateSheets = @($allSheets | Where-Object {[string]$_.sheet_id -in $includeIds})
  $selectionBasis = 'explicit_include'
} elseif(-not [string]::IsNullOrWhiteSpace($tab)) {
  $candidateSheets = @($allSheets | Where-Object {[string]$_.sheet_id -eq $tab})
  if(-not $candidateSheets.Count){ throw "URL tab 未匹配工作表: $tab" }
  $selectionBasis = 'url_tab'
} else {
  $candidateSheets = @($allSheets)
  $selectionBasis = 'all_worksheets'
}
$sheets = @($candidateSheets | Where-Object {[string]$_.sheet_id -notin $excludeIds})
$excludedSheets = @($allSheets | Where-Object {[string]$_.sheet_id -in $excludeIds})
if(-not $sheets.Count){ throw '应用工作表排除列表后没有可读取的目标工作表' }
$includedIds = @($sheets | ForEach-Object {[string]$_.sheet_id})
$handshake = [ordered]@{
  handshake_mode=if($usedParallel){'parallel_targeted_live_calls'}else{'targeted_live_calls_with_parallel_fallback'}
  server_status='ok'
  candidate_file_id=$candidateId
  file_id=$fileId
  document_type=$docType
  title=$info.title
  status=$info.status
  last_modify_time=[string]$info.last_modify_time
  requested_tab=$tab
  selection_basis=$selectionBasis
  included_sheet_ids=$includedIds
  excluded_sheet_ids=$excludeIds
  exclusion_reason=if($excludeIds.Count){$ExclusionReason}else{''}
  tools=@('tencent-docs/manage.query_file_info','sheet-mcp/get_sheet_info')
  trace_ids=@($info.trace_id,$sheetInfo.trace_id | Where-Object {$_})
  sheets=@($allSheets)
  checked_at=(Get-Date).ToString('o')
}
$handshakePath = Join-Path $OutputDir 'handshake.json'
$handshake | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $handshakePath -Encoding utf8
Stop-Stage 'preflight' $preflightWatch
Write-Output ("HANDSHAKE_OK: "+$handshakePath)
if($HandshakeOnly){ Write-Timing $OutputDir 'handshake_only'; exit 0 }
$manifestPath = Join-Path $OutputDir 'read-manifest.json'; $old=$null
if((Test-Path -LiteralPath $manifestPath) -and -not $ForceFullRead){ $old=Get-Content -Raw -LiteralPath $manifestPath|ConvertFrom-Json }
$cacheWatch=Start-Stage 'cache_validation'
$cacheReason='no_previous_manifest'
$same=$false
$onlineModifyTime=[string]$info.last_modify_time
$same=$old -and $old.file_id -eq $fileId -and $old.read_mode -eq 'ivd_full_table' -and $old.scope_complete -eq $true -and $old.coverage_complete -eq $true -and $old.extraction_incomplete -eq $false -and -not [string]::IsNullOrWhiteSpace($onlineModifyTime) -and [string]$old.authority.last_modify_time -eq $onlineModifyTime -and [string]$old.authority.document_type -eq $docType -and [string]$old.authority.status -eq [string]$info.status
if(-not $old){$cacheReason='no_previous_manifest'} elseif($ForceFullRead){$cacheReason='force_full_read'} elseif(-not $same){$cacheReason='authority_or_scope_mismatch'}
if($same){
  $same=(@($old.included_sheet_ids)-join '|') -eq (@($includedIds)-join '|') -and (@($old.excluded_sheet_ids)-join '|') -eq (@($excludeIds)-join '|') -and [string]$old.exclusion_reason -eq $(if($excludeIds.Count){$ExclusionReason}else{''})
  if(-not $same){$cacheReason='sheet_selection_changed'}
}
if($same){
  $oldSheets=@($old.sheets|ForEach-Object {"$($_.sheet_id):$($_.sheet_name):$($_.sheet_type):$($_.row_count):$($_.col_count)"})
  $newSheets=@($sheets|ForEach-Object {"$($_.sheet_id):$($_.sheet_name):$($_.sheet_type):$($_.row_count):$($_.col_count)"})
  $same=(@($oldSheets)-join '|') -eq (@($newSheets)-join '|')
}
if($same){
  $cachedManifests=@($old.sheet_manifests)
  $same=$cachedManifests.Count -eq $sheets.Count
  foreach($entry in $cachedManifests){
    if(-not $same){break}
    $sheetManifestPath=[string]$entry.manifest
    if(-not (Test-Path -LiteralPath $sheetManifestPath)){ $same=$false; $cacheReason='sheet_manifest_missing'; break }
    $sheetManifest=Get-Content -Raw -LiteralPath $sheetManifestPath|ConvertFrom-Json
    $normalizedPath=[string]$sheetManifest.normalized_file
    if($sheetManifest.coverage_complete -ne $true -or $sheetManifest.extraction_incomplete -ne $false -or -not (Test-Path -LiteralPath $normalizedPath)){ $same=$false; $cacheReason='coverage_or_normalized_file_invalid'; break }
    $actualHash=(Get-FileHash -Algorithm SHA256 -LiteralPath $normalizedPath).Hash.ToLowerInvariant()
    if($actualHash -ne ([string]$sheetManifest.content_sha256).ToLowerInvariant()){ $same=$false; $cacheReason='normalized_hash_mismatch'; break }
  }
}
if($same){$cacheReason='cache_hit'}
Stop-Stage 'cache_validation' $cacheWatch
if($same){
  $oldMutable=[ordered]@{}
  foreach($property in $old.PSObject.Properties){ $oldMutable[$property.Name]=$property.Value }
  $oldMutable['cache_status']='valid'; $oldMutable['cache_hit']=$true; $oldMutable['cache_reason']=$cacheReason; $oldMutable['review_mode']=$ReviewMode; $oldMutable['last_validated_at']=[DateTimeOffset]::UtcNow.ToString('o')
  $oldMutable | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $manifestPath -Encoding utf8
  Write-Timing $OutputDir 'cache_reused' @{cache_hit=$true;cache_reason=$cacheReason;full_read=$false;read_calls=0}
  Write-Output ("CACHE_REUSED: "+$manifestPath); exit 0
}
$fullReadWatch=Start-Stage 'full_read'
$allCells=@();$ranges=@()
foreach($sheet in $sheets){
  $rows=[int]$sheet.row_count;$cols=[int]$sheet.col_count
  if($rows -eq 0 -or $cols -eq 0){continue}
  $chunkRows=[Math]::Max(1,[Math]::Floor(20000/$cols))
  for($sr=0;$sr -lt $rows;$sr+=$chunkRows){
    $er=[Math]::Min($rows-1,$sr+$chunkRows-1)
    $resp=Invoke-McpJson 'sheet-mcp' 'get_cell_data' @{file_id=$fileId;sheet_id=$sheet.sheet_id;start_row=$sr;start_col=0;end_row=$er;end_col=$cols-1;return_csv=$false;include_formula=$true}
    if($resp.error){throw "分块读取失败: $($sheet.sheet_id) $sr-$er"}
    $allCells+=@($resp.cells|ForEach-Object {$_|Add-Member -NotePropertyName sheet_id -NotePropertyValue $sheet.sheet_id -PassThru})
    $ranges+=@{sheet_id=$sheet.sheet_id;start_row=$sr;start_col=0;end_row=$er;end_col=$cols-1;ok=$true}
  }
}
Stop-Stage 'full_read' $fullReadWatch
$normalizationWatch=Start-Stage 'normalization'
$rawPath=Join-Path $OutputDir 'mcp-export.json';@{cells=$allCells;ranges=$ranges}|ConvertTo-Json -Depth 12|Set-Content -LiteralPath $rawPath -Encoding utf8
foreach($sheet in $sheets){
  $sheetOut=Join-Path $OutputDir $sheet.sheet_id; New-Item -ItemType Directory -Force -Path $sheetOut|Out-Null
  python (Join-Path $PSScriptRoot 'normalize_read_export.py') $rawPath $sheetOut --file-id $fileId --sheet-id $sheet.sheet_id --sheet-name ([string]$sheet.sheet_name) --rows ([int]$sheet.row_count) --cols ([int]$sheet.col_count) --source-url $Url
  if($LASTEXITCODE -ne 0){ throw "规范化读取结果失败: $($sheet.sheet_id)" }
}
Stop-Stage 'normalization' $normalizationWatch
$sheetManifests=@($sheets|ForEach-Object {@{sheet_id=$_.sheet_id;manifest=(Join-Path (Join-Path $OutputDir $_.sheet_id) 'read-manifest.json')}})
$contentHashes=@($sheetManifests|ForEach-Object {$sm=Get-Content -Raw -LiteralPath $_.manifest|ConvertFrom-Json; "$($_.sheet_id):$($sm.content_sha256)"})
$selectedRanges=@($ranges|ForEach-Object {"$($_.sheet_id)!R$($_.start_row)C$($_.start_col):R$($_.end_row)C$($_.end_col)"})
$cacheIdentity=[ordered]@{file_id=$fileId;last_modify_time=$onlineModifyTime;included_sheet_ids=$includedIds;excluded_sheet_ids=$excludeIds;sheet_shapes=@($sheets|ForEach-Object {"$($_.sheet_id):$($_.sheet_name):$($_.row_count):$($_.col_count)"});read_mode='ivd_full_table';selected_ranges=$selectedRanges;normalized_content_hash=(Get-StringSha256 ($contentHashes -join '|'))}
$summary=[ordered]@{file_id=$fileId;source_url=$Url;requested_tab=$tab;selection_basis=$selectionBasis;included_sheet_ids=$includedIds;excluded_sheet_ids=$excludeIds;excluded_sheets=$excludedSheets;exclusion_reason=if($excludeIds.Count){$ExclusionReason}else{''};read_mode='ivd_full_table';review_mode=$ReviewMode;selected_ranges=$selectedRanges;read_calls=$ranges.Count;tool_call_count=(2+$ranges.Count);scope_complete=$true;authority=@{document_type=$docType;title=$info.title;status=$info.status;last_modify_time=$onlineModifyTime};handshake_manifest=$handshakePath;coverage_complete=$true;extraction_incomplete=$false;cache_status='valid';cache_hit=$false;cache_reason=$cacheReason;cache_key=(Get-StringSha256 ($cacheIdentity|ConvertTo-Json -Depth 8 -Compress));normalized_content_hash=$cacheIdentity.normalized_content_hash;sheets=@($sheets);sheet_manifests=$sheetManifests}
$summary|ConvertTo-Json -Depth 12|Set-Content -LiteralPath $manifestPath -Encoding utf8
Write-Timing $OutputDir 'full_read' @{cache_hit=$false;cache_reason=$cacheReason;full_read=$true;read_calls=$ranges.Count}
Write-Output ("FULL_READ: "+$manifestPath)
