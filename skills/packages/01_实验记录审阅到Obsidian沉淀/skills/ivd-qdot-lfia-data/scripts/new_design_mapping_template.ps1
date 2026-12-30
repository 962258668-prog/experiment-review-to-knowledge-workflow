param(
  [Parameter(Mandatory = $true)]
  [int]$NoMin,

  [Parameter(Mandatory = $true)]
  [int]$NoMax,

  [string]$OutPath = "",

  [string[]]$Columns = @("实验条件", "样本浓度", "反应温度(℃)", "工艺", "组别", "重复编号", "测试目的", "备注", "MappingConfirmed"),

  [ValidateSet("utf8bom", "utf8")]
  [string]$Encoding = "utf8bom"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

if ($NoMin -lt 1) {
  throw "NoMin must be greater than or equal to 1."
}
if ($NoMax -lt $NoMin) {
  throw "NoMax must be greater than or equal to NoMin."
}

if ($OutPath -eq "") {
  $outDir = Join-Path (Get-Location).Path "work\generated"
  [System.IO.Directory]::CreateDirectory($outDir) | Out-Null
  $OutPath = Join-Path $outDir ("design_mapping_NO{0}-{1}_template.csv" -f $NoMin, $NoMax)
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

function Escape-CsvField {
  param([object]$Value)

  if ($null -eq $Value) { return "" }
  $text = [string]$Value
  if ($text -match '[,"\r\n]') {
    return '"' + $text.Replace('"', '""') + '"'
  }
  return $text
}

$normalizedColumns = @()
foreach ($column in $Columns) {
  $trimmed = ([string]$column).Trim()
  if ($trimmed -ne "" -and $trimmed -ne "NO" -and $normalizedColumns -notcontains $trimmed) {
    $normalizedColumns += $trimmed
  }
}
$confirmationColumn = "MappingConfirmed"
if ($normalizedColumns -notcontains $confirmationColumn) {
  $normalizedColumns += $confirmationColumn
}
if (@($normalizedColumns | Where-Object { $_ -ne $confirmationColumn }).Count -eq 0) {
  throw "At least one condition column other than NO is required."
}

$rows = [System.Collections.Generic.List[string]]::new()
$header = @("NO") + $normalizedColumns
$rows.Add(($header | ForEach-Object { Escape-CsvField $_ }) -join ",")

for ($no = $NoMin; $no -le $NoMax; $no++) {
  $values = @($no)
  foreach ($column in $normalizedColumns) {
    $values += ""
  }
  $rows.Add(($values | ForEach-Object { Escape-CsvField $_ }) -join ",")
}

$text = ($rows -join "`r`n") + "`r`n"
$encoder = if ($Encoding -eq "utf8bom") {
  [System.Text.UTF8Encoding]::new($true)
} else {
  [System.Text.UTF8Encoding]::new($false)
}
[System.IO.File]::WriteAllText($resolvedOutPath, $text, $encoder)

[pscustomobject]@{
  status = "created"
  outPath = (Resolve-Path -LiteralPath $resolvedOutPath).Path
  no_min = $NoMin
  no_max = $NoMax
  rows = ($NoMax - $NoMin + 1)
  columns = $header
  encoding = $Encoding
  note = "Fill every NO row with the confirmed experiment condition and set MappingConfirmed to TRUE before using this CSV as DesignMappingPath."
} | ConvertTo-Json -Depth 5
