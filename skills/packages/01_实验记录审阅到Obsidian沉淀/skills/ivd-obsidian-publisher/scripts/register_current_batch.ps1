param(
  [Parameter(Mandatory=$true)][string]$Manifest,
  [switch]$Commit
)
$ErrorActionPreference = 'Stop'
$manifestPath = (Resolve-Path -LiteralPath $Manifest).Path
$doc = Get-Content -Raw -LiteralPath $manifestPath | ConvertFrom-Json
$validator = Join-Path $PSScriptRoot 'validate_registration_manifest.py'
$publisher = Join-Path $PSScriptRoot 'publish_approved_assets.ps1'

& python $validator --manifest $manifestPath
if($LASTEXITCODE -ne 0){ throw '当前批次预检失败，未执行登记。' }

$source = $doc.source_files
$publishArgs = @{
  AttachmentManifest = $manifestPath
  VaultPath = [string]$doc.vault_path
  TargetDirectory = [string]$doc.project_directory
  PackageJson = [string]$source.package_json
  HandoffMarkdown = [string]$source.handoff_markdown
  RawSourceFiles = [string[]]@($source.raw_source_files)
  CardFiles = [string[]]@($source.card_files)
  ApprovedBy = [string]$doc.approved_by
  ApprovalScope = [string]$doc.approval_scope
  BatchId = [string]$doc.batch_id
  WriteScope = [string]$doc.write_scope
}
if($Commit){ $publishArgs.Commit = $true }
& $publisher @publishArgs
if($LASTEXITCODE -ne 0){ throw 'Obsidian 登记脚本失败，未报告完成。' }
if($Commit){
  & python $validator --manifest $manifestPath --post-publish
  if($LASTEXITCODE -ne 0){ throw '发布后批次校验失败，请保留已写入文件并人工复核。' }
}
