param(
  [string]$OutPath = "",

  [ValidateSet("utf8bom", "utf8")]
  [string]$Encoding = "utf8bom"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

if ($OutPath -eq "") {
  $outDir = Join-Path (Get-Location).Path "work\generated"
  [System.IO.Directory]::CreateDirectory($outDir) | Out-Null
  $OutPath = Join-Path $outDir "table_format_requirements_template.csv"
} else {
  $outDir = Split-Path -Parent $OutPath
  if ($outDir -ne "") {
    [System.IO.Directory]::CreateDirectory($outDir) | Out-Null
  }
}

$resolvedOutDir = Split-Path -Parent $OutPath
if ($resolvedOutDir -eq "") {
  $resolvedOutDir = (Get-Location).Path
} else {
  $resolvedOutDir = (Resolve-Path -LiteralPath $resolvedOutDir).Path
}
$resolvedOutPath = Join-Path $resolvedOutDir (Split-Path -Leaf $OutPath)

function ConvertFrom-Utf8Hex {
  param([Parameter(Mandatory = $true)][string]$Hex)

  if (($Hex.Length % 2) -ne 0) {
    throw "Hex string length must be even."
  }

  $bytes = New-Object byte[] ($Hex.Length / 2)
  for ($i = 0; $i -lt $bytes.Length; $i++) {
    $bytes[$i] = [Convert]::ToByte($Hex.Substring($i * 2, 2), 16)
  }
  return [System.Text.Encoding]::UTF8.GetString($bytes)
}

function Escape-CsvField {
  param([object]$Value)

  if ($null -eq $Value) { return "" }
  $text = [string]$Value
  if ($text -match '[,"\r\n]') {
    return '"' + $text.Replace('"', '""') + '"'
  }
  return $text
}

$t = @{
  Level = ConvertFrom-Utf8Hex "e98787e99b86e5b182e7baa7"
  Sheet = ConvertFrom-Utf8Hex "e98082e794a8e5b7a5e4bd9ce8a1a8"
  Item = ConvertFrom-Utf8Hex "e6a0bce5bc8fe9a1b9e79bae"
  Requirement = ConvertFrom-Utf8Hex "e585b7e4bd93e8a681e6b182"
  Scope = ConvertFrom-Utf8Hex "e98082e794a8e88c83e59bb4"
  Example = ConvertFrom-Utf8Hex "e7a4bae4be8b"
  Universal = ConvertFrom-Utf8Hex "e698afe590a6e9809ae794a8e8a784e58899"
  Note = ConvertFrom-Utf8Hex "e5a487e6b3a8"
  All = ConvertFrom-Utf8Hex "e585a8e983a8"
  Workbook = ConvertFrom-Utf8Hex "e5b7a5e4bd9ce7b0bfe695b4e4bd93"
  Home = ConvertFrom-Utf8Hex "e4b8bbe9a1b5"
  RawSheet = ConvertFrom-Utf8Hex "e58e9fe5a78be695b0e68daee5b7a5e4bd9ce8a1a8"
  RawData = ConvertFrom-Utf8Hex "e58e9fe5a78be695b0e68dae"
  ProcessedSheet = ConvertFrom-Utf8Hex "e5a484e79086e5a5bde79a84e695b0e68daee5b7a5e4bd9ce8a1a8"
  ProcessedData = ConvertFrom-Utf8Hex "e5a484e79086e5a5bde79a84e695b0e68dae"
  Numeric = ConvertFrom-Utf8Hex "e695b0e5ad97e6a0bce5bc8f"
  Conditional = ConvertFrom-Utf8Hex "e69da1e4bbb6e6a0bce5bc8f"
  Readability = ConvertFrom-Utf8Hex "e58fafe8afbbe680a7e8be85e58aa9"
  Print = ConvertFrom-Utf8Hex "e8be93e587bae4b88ee68993e58db0"
  Protection = ConvertFrom-Utf8Hex "e4bf9de68aa4e4b88ee8bfbde6baaf"
  WorkbookNote = ConvertFrom-Utf8Hex "e4be8be5a682e7bb9fe4b880e5ad97e4bd93e38081e5ad97e58fb7e38081e9bb98e8aea4e8a18ce9ab98e38081e58897e5aebde38081e586bbe7bb93e38081e9a1b5e99da2e8aebee7bdaee7ad89efbc9be69caae7a1aee8aea4e5898de4b88de4bd9ce4b8bae8a784e58899"
  HomeNote = ConvertFrom-Utf8Hex "e4be8be5a682e6a087e9a298e38081e6ada3e69687e38081e5ae9ee9aa8ce8aebee8aea1e38081e7bb93e69e9ce69198e8a681e38081e7bcbae5a4b1e9a1b9e68f90e7a4bae79a84e6a0bce5bc8f"
  RawNote = ConvertFrom-Utf8Hex "e4b88de5be97e694b9e58f98e58e9fe5a78be695b0e68daee580bce38081e9a1bae5ba8fe5928ce58897e7bb93e69e84efbc9be99c80e5908ce697b6e6bba1e8b6b320522d30303234"
  ProcessedNote = ConvertFrom-Utf8Hex "e4be8be5a682e8a1a8e5a4b4e38081e7ad9be98089e38081e586bbe7bb93e7aa97e6a0bce38081e8beb9e6a186e38081e58897e5aebde38081e9a29ce889b2e38081e5a487e6b3a8e58897e7ad89"
  NumericNote = ConvertFrom-Utf8Hex "e4be8be5a6822054e3808143e38081542f43e38081e4bd8de7bdaee58589e4bfa1e58fb7e580bce38081e6b8a9e5baa6e38081e6b593e5baa6e38081435620e79a84e5b08fe695b0e4bd8de5928ce58d95e4bd8d"
  ConditionalNote = ConvertFrom-Utf8Hex "e5bf85e9a1bbe585b3e88194e5b7b2e7a1aee8aea4e99888e580bce68896e8b4a8e68ea7e8a784e58899efbc9be69caae7a1aee8aea4e99888e580bce5898de4b88de5819ae5bc82e5b8b8e68896e9809ae8bf872fe5a4b1e8b4a5e9ab98e4baae"
  ReadabilityNote = ConvertFrom-Utf8Hex "e4be8be5a682e586bbe7bb93e7aa97e6a0bce38081e887aae58aa8e7ad9be98089e38081e695b0e68daee58cbae59f9fe8beb9e6a186e38081e5a487e6b3a8e68f90e7a4baefbc9be58897e5aebde68c89e5b7b2e7a1aee8aea4e8a784e58899e5a484e79086efbc8ce8a1a8e6a0bce58685e887aae58aa8e68da2e8a18ce5b7b2e68c8920522d3030343020e7a681e6ada2efbc8ce4b88de5868de4bd9ce4b8bae58fafe98089e6a0bce5bc8f"
  PrintNote = ConvertFrom-Utf8Hex "e4be8be5a682e9a1b5e99da2e696b9e59091e38081e7bab8e5bca0e5a4a7e5b08fe38081e9a1b5e8beb9e8b79de38081e9878de5a48de6a087e9a298e8a18ce38081e68993e58db0e58cbae59f9fe38081504446e5afbce587ba"
  ProtectionNote = ConvertFrom-Utf8Hex "e4be8be5a682e4bf9de68aa4e5b7a5e4bd9ce8a1a8e38081e99481e5ae9ae58e9fe5a78be695b0e68daee38081e698bee7a4bae8a784e58899e78988e69cace68896e7949fe68890e697b6e997b4"
}

$header = @(
  $t.Level,
  $t.Sheet,
  $t.Item,
  $t.Requirement,
  $t.Scope,
  $t.Example,
  $t.Universal,
  $t.Note,
  "RequirementConfirmed"
)

$rowDefinitions = @(
  @($t.Workbook, $t.All, "workbook_format_rule", $t.WorkbookNote),
  @($t.Home, $t.Home, "homepage_format_rule", $t.HomeNote),
  @($t.RawSheet, $t.RawData, "raw_data_sheet_format_rule", $t.RawNote),
  @($t.ProcessedSheet, $t.ProcessedData, "processed_data_sheet_format_rule", $t.ProcessedNote),
  @($t.Numeric, $t.ProcessedData, "numeric_format_rule", $t.NumericNote),
  @($t.Conditional, $t.ProcessedData, "conditional_format_rule", $t.ConditionalNote),
  @($t.Readability, $t.All, "readability_format_rule", $t.ReadabilityNote),
  @($t.Print, $t.All, "print_export_format_rule", $t.PrintNote),
  @($t.Protection, $t.All, "protection_trace_format_rule", $t.ProtectionNote)
)

$lines = [System.Collections.Generic.List[string]]::new()
$lines.Add(($header | ForEach-Object { Escape-CsvField $_ }) -join ",")
foreach ($definition in $rowDefinitions) {
  $values = @(
    $definition[0],
    $definition[1],
    $definition[2],
    "",
    "",
    "",
    "",
    $definition[3],
    ""
  )
  $lines.Add(($values | ForEach-Object { Escape-CsvField $_ }) -join ",")
}

$text = ($lines -join "`r`n") + "`r`n"
$encoder = if ($Encoding -eq "utf8bom") {
  [System.Text.UTF8Encoding]::new($true)
} else {
  [System.Text.UTF8Encoding]::new($false)
}
[System.IO.File]::WriteAllText($resolvedOutPath, $text, $encoder)

[pscustomobject]@{
  status = "created"
  outPath = (Resolve-Path -LiteralPath $resolvedOutPath).Path
  rows = $rowDefinitions.Count
  columns = $header
  encoding = $Encoding
  note = ("Fill concrete table-formatting requirements and set RequirementConfirmed to {0} before treating any row as a confirmed formatting rule." -f (ConvertFrom-Utf8Hex "545255452f5945532f312f636f6e6669726d65642fe5b7b2e7a1aee8aea4"))
} | ConvertTo-Json -Depth 5
