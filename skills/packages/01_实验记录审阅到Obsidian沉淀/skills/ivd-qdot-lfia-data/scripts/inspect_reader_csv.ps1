param(
  [Parameter(Mandatory = $true)]
  [string]$Path,

  [int[]]$SignalPosition = @(),

  [int[]]$BackgroundPosition = @(),

  [ValidateSet("json", "markdown")]
  [string]$OutputFormat = "json"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RequestedSignalPosition = @()
foreach ($position in $SignalPosition) {
  if ($RequestedSignalPosition -notcontains $position) {
    $RequestedSignalPosition += $position
  }
}
foreach ($position in $BackgroundPosition) {
  if ($RequestedSignalPosition -notcontains $position) {
    $RequestedSignalPosition += $position
  }
}
$usedBackgroundAlias = ($BackgroundPosition.Count -gt 0)

function ConvertFrom-HexString {
  param([Parameter(Mandatory = $true)][string]$Hex)

  if (($Hex.Length % 2) -ne 0) {
    throw "Hex string length must be even: $Hex"
  }

  $bytes = New-Object byte[] ($Hex.Length / 2)
  for ($i = 0; $i -lt $bytes.Length; $i++) {
    $bytes[$i] = [Convert]::ToByte($Hex.Substring($i * 2, 2), 16)
  }
  return $bytes
}

function ConvertFrom-Utf8HexText {
  param([Parameter(Mandatory = $true)][string]$Hex)
  return [System.Text.Encoding]::UTF8.GetString((ConvertFrom-HexString -Hex $Hex))
}

function ConvertTo-ExcelColumnName {
  param([Parameter(Mandatory = $true)][int]$Index)

  if ($Index -lt 0) { return $null }

  $n = $Index + 1
  $name = ""
  while ($n -gt 0) {
    $r = [int](($n - 1) % 26)
    $name = [char]([int](65 + $r)) + $name
    $n = [int][math]::Floor(($n - 1) / 26)
  }
  return $name
}

function Get-EncodingOrNull {
  param([Parameter(Mandatory = $true)][object]$Name)

  try {
    return [System.Text.Encoding]::GetEncoding($Name)
  } catch {
    return $null
  }
}

function Parse-CsvText {
  param([Parameter(Mandatory = $true)][string]$Text)

  $normalized = $Text -replace "`r`n", "`n"
  $lines = $normalized.TrimEnd().Split("`n")
  $rows = New-Object System.Collections.ArrayList
  foreach ($line in $lines) {
    if ($line.Length -gt 0) {
      $fields = [string[]]($line.TrimEnd("`r").Split(","))
      [void]$rows.Add($fields)
    }
  }
  return ,$rows
}

function Get-HeaderFields {
  param([Parameter(Mandatory = $true)][string]$Text)

  $lineEnd = $Text.IndexOf("`n")
  if ($lineEnd -ge 0) {
    $firstLine = $Text.Substring(0, $lineEnd).TrimEnd("`r")
  } else {
    $firstLine = $Text.TrimEnd("`r")
  }
  return $firstLine.Split(",")
}

function Get-FieldNumberOrNull {
  param([string]$Value)

  if ([string]::IsNullOrWhiteSpace($Value)) { return $null }

  $number = 0.0
  $style = [System.Globalization.NumberStyles]::Float
  $culture = [System.Globalization.CultureInfo]::InvariantCulture
  if ([double]::TryParse($Value.Trim(), $style, $culture, [ref]$number)) {
    return $number
  }
  return $null
}

function Find-FirstIndex {
  param(
    [Parameter(Mandatory = $true)][object[]]$Values,
    [Parameter(Mandatory = $true)][string]$Needle,
    [int]$Start = 0
  )

  for ($i = $Start; $i -lt $Values.Count; $i++) {
    if ($Values[$i] -eq $Needle) { return $i }
  }
  return -1
}

function Find-RawProfileStartIndex {
  param([Parameter(Mandatory = $true)][object[]]$Header)

  for ($i = 0; $i -lt $Header.Count; $i++) {
    if ($Header[$i] -eq "Data" -or $Header[$i] -eq $dataHeader) { return $i }
  }
  return -1
}

function New-ColumnInfo {
  param(
    [Parameter(Mandatory = $true)][object[]]$Header,
    [Parameter(Mandatory = $true)][int]$Index
  )

  if ($Index -lt 0 -or $Index -ge $Header.Count) {
    return [pscustomobject]@{
      index = $null
      column = $null
      header = $null
    }
  }

  return [pscustomobject]@{
    index = $Index
    column = ConvertTo-ExcelColumnName -Index $Index
    header = $Header[$Index]
  }
}

function ConvertTo-MarkdownList {
  param([object[]]$Items)

  if ($null -eq $Items -or $Items.Count -eq 0) {
    return ConvertFrom-Utf8HexText -Hex "2d20e697a0"
  }

  return (($Items | ForEach-Object { ("- {0}" -f $_) }) -join [Environment]::NewLine)
}

function ConvertTo-DisplayText {
  param([Parameter(Mandatory = $true)][string]$Text)

  switch ($Text) {
    "analysis project block" { return ConvertFrom-Utf8HexText -Hex "e7a1aee8aea4e69cace6aca1e58886e69e90e4bdbfe794a8e79a84e9a1b9e79baee59d97efbc88e9a1b9e79bae312fe9a1b9e79bae322fe9a1b9e79bae332fe9a1b9e79bae342fe9a1b9e79bae35efbc89" }
    "NO-to-experiment-design mapping" { return ConvertFrom-Utf8HexText -Hex "e7a1aee8aea4204e4f20e4b88ee5ae9ee9aa8ce8aebee8aea1e4b8ade8af95e58982e58da1e6b58be8af95e9a1bae5ba8fe79a84e5afb9e5ba94e585b3e7b3bb" }
    "Data profile signal position" { return ConvertFrom-Utf8HexText -Hex "e7a1aee8aea4e698afe590a6e99c80e8a681e68f90e58f9620446174612fe695b0e68dae20e8b5b7e5a78be5b3b0e59bbee4bd8de7bdaee58589e4bfa1e58fb7e580bcefbc9be5a682e99c80e8a681efbc8ce7a1aee8aea4e6849fe585b4e8b6a3e4bd8de7bdaeefbc88e4be8be5a68220323030e38081323530e3808137353020e68896e585b6e4bb96e4bd8de7bdaeefbc89" }
    "processing formulas" { return ConvertFrom-Utf8HexText -Hex "e7a1aee8aea4e8838ce699afe689a3e999a4e38081542f43e68896e585b6e4bb96e6a0b8e5bf83e4bfa1e58fb7e8aea1e7ae97e585ace5bc8f" }
    "grouping and replicate rules" { return ConvertFrom-Utf8HexText -Hex "e7a1aee8aea4e58886e7bb84e38081e9878de5a48de38081e59088e5b9b6e5928ce8af84e4bbb7e8a784e58899" }
    "quality-control thresholds" { return ConvertFrom-Utf8HexText -Hex "e7a1aee8aea443e7babfe69c89e69588e680a7e380814356e38081e68b9fe59088e4bc98e5baa6e68896e585b6e4bb96e8b4a8e68ea7e99888e580bc" }
    "output format" { return ConvertFrom-Utf8HexText -Hex "e7a1aee8aea4e8be93e587bae6a0bce5bc8fe38081e5ad97e6aeb5e9a1bae5ba8fe38081e59bbee8a1a8e5928ce697a5e5bf97e8a681e6b182" }
    "raw data recognition summary" { return ConvertFrom-Utf8HexText -Hex "e58e9fe5a78be695b0e68daee8af86e588abe69198e8a681" }
    "missing confirmation checklist" { return ConvertFrom-Utf8HexText -Hex "e7bcbae5a4b1e7a1aee8aea4e9a1b9e5928ce8bfbde997aee6b885e58d95" }
    "draft NO-to-design mapping table" { return ConvertFrom-Utf8HexText -Hex "e88d89e7a8bfe7baa7204e4f202d3e20e69da1e4bbb62fe6a0b7e69cac2fe7bb84e588ab2fe9878de5a48de698a0e5b084e8a1a8" }
    "Data profile signal preview explicitly marked as preview" { return ConvertFrom-Utf8HexText -Hex "e6988ee7a1aee6a087e6b3a8e4b8bae6a380e69fa5e9a284e8a788e79a84e4bd8de7bdaee58589e4bfa1e58fb7e580bce4bd8de7bdaee5928ce4bfa1e58fb7e580bc" }
    "formal Data profile signal extraction or background correction" { return ConvertFrom-Utf8HexText -Hex "e6ada3e5bc8fe4bd8de7bdaee58589e4bfa1e58fb7e580bce68f90e58f96e38081e8838ce699afe689a3e999a4e68896e4be9de8b596e8afa5e580bce79a84e6b4bee7949fe68c87e6a087" }
    "derived metrics that depend on Data profile signal" { return ConvertFrom-Utf8HexText -Hex "e4be9de8b596e4bd8de7bdaee58589e4bfa1e58fb7e580bce79a84e6b4bee7949fe68c87e6a087" }
    "group summary or replicate merge" { return ConvertFrom-Utf8HexText -Hex "e7bb84e588abe6b187e680bbe38081e9878de5a48de59088e5b9b6" }
    "standard curve fitting or concentration back-calculation" { return ConvertFrom-Utf8HexText -Hex "e6a087e58786e69bb2e7babfe68b9fe59088e68896e6b593e5baa6e58f8de7ae97" }
    "quality-control pass/fail conclusion" { return ConvertFrom-Utf8HexText -Hex "e8b4a8e68ea7e9809ae8bf872fe5a4b1e8b4a5e7bb93e8aeba" }
    "final section 7 conclusion data" { return ConvertFrom-Utf8HexText -Hex "e58699e585a5e5ae9ee9aa8ce8aeb0e5bd95e7acac37e88a82e79a84e69c80e7bb88e7bb93e8aebae680a7e695b0e68dae" }
    "formal section 9 processed experimental data" { return ConvertFrom-Utf8HexText -Hex "e58699e585a5e5ae9ee9aa8ce8aeb0e5bd95e7acac39e88a82e79a84e6ada3e5bc8fe695b4e79086e5908ee5ae9ee9aa8ce695b0e68dae" }
    default { return $Text }
  }
}

function ConvertTo-DisplayMarkdownList {
  param([object[]]$Items)

  if ($null -eq $Items -or $Items.Count -eq 0) {
    return ConvertFrom-Utf8HexText -Hex "2d20e697a0"
  }

  return (($Items | ForEach-Object { ("- {0}" -f (ConvertTo-DisplayText -Text ([string]$_))) }) -join [Environment]::NewLine)
}

function ConvertTo-ProjectBlockText {
  param([object[]]$ProjectBlocks)

  $lines = New-Object System.Collections.Generic.List[string]
  foreach ($block in $ProjectBlocks) {
    $lines.Add(((ConvertFrom-Utf8HexText -Hex "2d20e9a1b9e79bae7b307d3a20e9a1b9e79baee58897207b317d2c20543d7b327d2c20433d7b337d2c20e7bb93e69e9c3d7b347d2c20542f433d7b357d") -f $block.project_number, $block.project.column, $block.t.column, $block.c.column, $block.result.column, $block.tc.column))
  }
  return ($lines -join [Environment]::NewLine)
}

function ConvertTo-SignalPositionPreviewText {
  param([object[]]$RowPreview)

  $lines = New-Object System.Collections.Generic.List[string]
  foreach ($row in $RowPreview) {
    if ($null -eq $row.signal_position_preview -or $row.signal_position_preview.Count -eq 0) { continue }
    $parts = @($row.signal_position_preview | ForEach-Object {
      if ($_.within_effective_profile) {
        (ConvertFrom-Utf8HexText -Hex "e4bd8de7bdae207b307d3d7b317d") -f $_.position, $_.value
      } else {
        (ConvertFrom-Utf8HexText -Hex "e4bd8de7bdae207b307d3de8b685e587bae69c89e69588e5b3b0e59bbe") -f $_.position
      }
    })
    $lines.Add(((ConvertFrom-Utf8HexText -Hex "2d204e4f207b307d3a207b317d") -f $row.no, ($parts -join "; ")))
  }

  if ($lines.Count -eq 0) {
    return ConvertFrom-Utf8HexText -Hex "2d20e69caae68f90e4be9be8838ce699afe4bd8de7bdaeefbc9be4b88de8be93e587bae8838ce699afe9a284e8a788e38082"
  }
  return ($lines -join [Environment]::NewLine)
}

function ConvertTo-ReaderCsvMarkdown {
  param([Parameter(Mandatory = $true)]$Summary)

  $duplicates = if ($Summary.no.duplicate_no.Count -gt 0) { ($Summary.no.duplicate_no -join ", ") } else { ConvertFrom-Utf8HexText -Hex "e697a0" }
  $signalPositionPreview = ConvertTo-SignalPositionPreviewText -RowPreview @($Summary.row_preview)
  $projectBlocks = ConvertTo-ProjectBlockText -ProjectBlocks @($Summary.project_blocks)
  $missing = ConvertTo-DisplayMarkdownList -Items @($Summary.processing_gate.missing_confirmations)
  $allowed = ConvertTo-DisplayMarkdownList -Items @($Summary.processing_gate.allowed_outputs)
  $blocked = ConvertTo-DisplayMarkdownList -Items @($Summary.processing_gate.blocked_outputs)
  $followUp = ConvertTo-MarkdownList -Items @($Summary.required_follow_up)

  $lines = New-Object System.Collections.Generic.List[string]
  $lines.Add((ConvertFrom-Utf8HexText -Hex "2320e58e9fe5a78be695b0e68daee8af86e588abe69198e8a681"))
  $lines.Add("")
  $lines.Add((ConvertFrom-Utf8HexText -Hex "232320e69687e4bbb6e8af86e588ab"))
  $lines.Add("")
  $lines.Add((ConvertFrom-Utf8HexText -Hex "7c20e9a1b9e79bae207c20e58685e5aeb9207c"))
  $lines.Add("| --- | --- |")
  $lines.Add(((ConvertFrom-Utf8HexText -Hex "7c20e69687e4bbb6207c207b307d207c") -f $Summary.file))
  $lines.Add(((ConvertFrom-Utf8HexText -Hex "7c20e8af86e588abe6a0bce5bc8f207c207b307d207c") -f $Summary.recognized_format))
  $lines.Add(((ConvertFrom-Utf8HexText -Hex "7c20e7bc96e7a081207c207b307d207c") -f $Summary.detected_encoding))
  $lines.Add(((ConvertFrom-Utf8HexText -Hex "7c20e8a1a8e5a4b4e58897e695b0207c207b307d207c") -f $Summary.header_column_count))
  $lines.Add(((ConvertFrom-Utf8HexText -Hex "7c20e695b0e68daee8a18ce695b0207c207b307d207c") -f $Summary.data_row_count))
  $lines.Add(((ConvertFrom-Utf8HexText -Hex "7c20e78ab6e68081207c207b307d207c") -f $Summary.recognition_status.file))
  $lines.Add("")
  $lines.Add((ConvertFrom-Utf8HexText -Hex "2323204e4f20e6b58be8af95e9a1bae5ba8f"))
  $lines.Add("")
  $lines.Add((ConvertFrom-Utf8HexText -Hex "7c20e9a1b9e79bae207c20e58685e5aeb9207c"))
  $lines.Add("| --- | --- |")
  $lines.Add(((ConvertFrom-Utf8HexText -Hex "7c204e4f20e58897207c207b307d207c") -f $Summary.no.column))
  $lines.Add(((ConvertFrom-Utf8HexText -Hex "7c20e9a696e8a18c204e4f207c207b307d207c") -f $Summary.no.first_row_no))
  $lines.Add(((ConvertFrom-Utf8HexText -Hex "7c20e69cabe8a18c204e4f207c207b307d207c") -f $Summary.no.last_row_no))
  $lines.Add(((ConvertFrom-Utf8HexText -Hex "7c204e4f20e88c83e59bb4207c207b307d2d7b317d207c") -f $Summary.no.min_no, $Summary.no.max_no))
  $lines.Add(((ConvertFrom-Utf8HexText -Hex "7c20e698afe590a6e8bf9ee7bbade58092e5ba8f207c207b307d207c") -f $Summary.no.descending_continuous))
  $lines.Add(((ConvertFrom-Utf8HexText -Hex "7c20e9878de5a48d204e4f207c207b307d207c") -f $duplicates))
  $lines.Add(((ConvertFrom-Utf8HexText -Hex "7c20e78ab6e68081207c207b307d207c") -f $Summary.recognition_status.no_order))
  $lines.Add("")
  $lines.Add((ConvertFrom-Utf8HexText -Hex "232320e9a1b9e79baee59d97"))
  $lines.Add("")
  $lines.Add($projectBlocks)
  $lines.Add("")
  $lines.Add(((ConvertFrom-Utf8HexText -Hex "e78ab6e680813a207b307d") -f $Summary.recognition_status.project_block))
  $lines.Add("")
  $lines.Add((ConvertFrom-Utf8HexText -Hex "232320e5b3b0e59bbe"))
  $lines.Add("")
  $lines.Add((ConvertFrom-Utf8HexText -Hex "7c20e9a1b9e79bae207c20e58685e5aeb9207c"))
  $lines.Add("| --- | --- |")
  $lines.Add(((ConvertFrom-Utf8HexText -Hex "7c20e8b5b7e5a78be58897207c207b307d207c") -f $Summary.raw_profile.start_column))
  $lines.Add(((ConvertFrom-Utf8HexText -Hex "7c20e8b5b7e5a78be8a1a8e5a4b4207c207b307d207c") -f $Summary.raw_profile.start_header))
  $lines.Add(((ConvertFrom-Utf8HexText -Hex "7c20e7acac203120e782b9e4bd8de7bdae207c207b307d207c") -f $Summary.raw_profile.first_point_position))
  $lines.Add(((ConvertFrom-Utf8HexText -Hex "7c20e9a696e6aca1203020e4bd8de7bdaee88c83e59bb4207c207b307d2d7b317d207c") -f $Summary.raw_profile.first_zero_position_min, $Summary.raw_profile.first_zero_position_max))
  $lines.Add(((ConvertFrom-Utf8HexText -Hex "7c20e69c89e69588e5b3b0e59bbee995bfe5baa6e88c83e59bb4207c207b307d2d7b317d207c") -f $Summary.raw_profile.effective_length_min, $Summary.raw_profile.effective_length_max))
  $lines.Add(((ConvertFrom-Utf8HexText -Hex "7c20e69caae8afbbe588b0203020e79a84e8a18ce695b0207c207b307d207c") -f $Summary.raw_profile.rows_without_first_zero))
  $lines.Add(((ConvertFrom-Utf8HexText -Hex "7c20e78ab6e68081207c207b307d207c") -f $Summary.recognition_status.raw_profile))
  $lines.Add("")
  $lines.Add((ConvertFrom-Utf8HexText -Hex "232320e4bd8de7bdaee58589e4bfa1e58fb7e580bc"))
  $lines.Add("")
  $signalPositionStatus = if ($null -ne $Summary.recognition_status.signal_position) { $Summary.recognition_status.signal_position } else { $Summary.recognition_status.background }
  $lines.Add(((ConvertFrom-Utf8HexText -Hex "e78ab6e680813a207b307d") -f $signalPositionStatus))
  $lines.Add("")
  $lines.Add($signalPositionPreview)
  $lines.Add("")
  $lines.Add((ConvertFrom-Utf8HexText -Hex "232320e5a484e79086e997a8e6a79b"))
  $lines.Add("")
  $lines.Add(((ConvertFrom-Utf8HexText -Hex "e5bd93e5898de997a8e6a79b3a207b307d") -f $Summary.processing_gate.status))
  $lines.Add("")
  $lines.Add((ConvertFrom-Utf8HexText -Hex "e7bcbae5a4b1e7a1aee8aea4e9a1b93a"))
  $lines.Add($missing)
  $lines.Add("")
  $lines.Add((ConvertFrom-Utf8HexText -Hex "e58581e8aeb8e8be93e587ba3a"))
  $lines.Add($allowed)
  $lines.Add("")
  $lines.Add((ConvertFrom-Utf8HexText -Hex "e7a681e6ada2e8be93e587ba3a"))
  $lines.Add($blocked)
  $lines.Add("")
  $lines.Add((ConvertFrom-Utf8HexText -Hex "232320e5bf85e9a1bbe8bfbde997ae"))
  $lines.Add("")
  $lines.Add($followUp)

  return ($lines -join [Environment]::NewLine)
}

function Select-ReaderCsvEncoding {
  param(
    [Parameter(Mandatory = $true)][byte[]]$Bytes,
    [Parameter(Mandatory = $true)][string]$DataHeader,
    [Parameter(Mandatory = $true)][string]$Project1Header
  )

  try {
    [System.Text.Encoding]::RegisterProvider([System.Text.CodePagesEncodingProvider]::Instance)
  } catch {
  }

  $candidates = @(
    [pscustomobject]@{ name = "utf-8-strict"; encoding = (New-Object System.Text.UTF8Encoding($false, $true)) },
    [pscustomobject]@{ name = "gb18030"; encoding = (Get-EncodingOrNull -Name "GB18030") },
    [pscustomobject]@{ name = "gbk"; encoding = (Get-EncodingOrNull -Name 936) },
    [pscustomobject]@{ name = "default"; encoding = [System.Text.Encoding]::Default }
  ) | Where-Object { $null -ne $_.encoding }

  $best = $null
  foreach ($candidate in $candidates) {
    try {
      $text = $candidate.encoding.GetString($Bytes)
      $header = @(Get-HeaderFields -Text $text)
      $score = 0
      if ($header.Count -gt 0 -and ($header[0] -eq "NO" -or $header[0] -eq "NO.")) { $score += 4 }
      if (($header -contains $DataHeader) -or ($header -contains "Data")) { $score += 4 }
      if ($header -contains $Project1Header) { $score += 2 }
      if ($text -notmatch [char]0xFFFD) { $score += 1 }

      $current = [pscustomobject]@{
        name = $candidate.name
        encoding = $candidate.encoding
        text = $text
        score = $score
      }
      if ($null -eq $best -or $current.score -gt $best.score) {
        $best = $current
      }
    } catch {
    }
  }

  if ($null -eq $best -or $best.score -lt 8) {
    throw "Could not recognize this file as the confirmed reader CSV format."
  }

  return $best
}

$resolvedPath = (Resolve-Path -LiteralPath $Path).Path
$bytes = [System.IO.File]::ReadAllBytes($resolvedPath)

$dataHeader = ConvertFrom-Utf8HexText -Hex "e695b0e68dae"
$projectPrefix = ConvertFrom-Utf8HexText -Hex "e9a1b9e79bae"
$resultPrefix = ConvertFrom-Utf8HexText -Hex "e7bb93e69e9c"
$project1Header = "$projectPrefix" + "1"

$decoded = Select-ReaderCsvEncoding -Bytes $bytes -DataHeader $dataHeader -Project1Header $project1Header
$rows = Parse-CsvText -Text $decoded.text
$header = @($rows[0])
$dataRows = New-Object System.Collections.ArrayList
for ($i = 1; $i -lt $rows.Count; $i++) {
  if ($rows[$i].Count -gt 0) {
    [void]$dataRows.Add($rows[$i])
  }
}

$noIndex = -1
for ($i = 0; $i -lt $header.Count; $i++) {
  if ($header[$i] -eq "NO" -or $header[$i] -eq "NO.") {
    $noIndex = $i
    break
  }
}
$dataIndex = Find-RawProfileStartIndex -Header $header
if ($noIndex -lt 0 -or $dataIndex -lt 0) {
  throw "Missing required NO/NO. or Data/data header column."
}

$noValues = New-Object System.Collections.Generic.List[int]
$rowSummaries = New-Object System.Collections.Generic.List[object]
$effectiveLengths = New-Object System.Collections.Generic.List[int]
$firstZeroPositions = New-Object System.Collections.Generic.List[int]
$rowsWithoutZero = 0

foreach ($row in $dataRows) {
  $no = [int](Get-FieldNumberOrNull -Value $row[$noIndex])
  $noValues.Add($no)

  $firstZeroPosition = $null
  $rawNumericCount = 0
  for ($i = $dataIndex; $i -lt $row.Count; $i++) {
    $rawValue = $row[$i].Trim()
    if ($rawValue.Length -eq 0) { continue }
    $rawNumericCount += 1
    if ($null -eq $firstZeroPosition -and ($rawValue -eq "0" -or $rawValue -eq "0.0" -or $rawValue -eq "0.00")) {
      $firstZeroPosition = ($i - $dataIndex) + 1
      break
    }
  }

  if ($null -eq $firstZeroPosition) {
    $rowsWithoutZero += 1
    $effectiveLength = $rawNumericCount
  } else {
    $effectiveLength = $firstZeroPosition - 1
    $firstZeroPositions.Add([int]$firstZeroPosition)
  }
  $effectiveLengths.Add([int]$effectiveLength)

  $signalPositionChecks = @()
  foreach ($position in $RequestedSignalPosition) {
    $value = $null
    if ($position -ge 1 -and $position -le $effectiveLength) {
      $value = Get-FieldNumberOrNull -Value $row[$dataIndex + $position - 1]
    }
    $signalPositionChecks += [pscustomobject]@{
      position = $position
      within_effective_profile = ($null -ne $value)
      value = $value
    }
  }

  $rowSummaries.Add([pscustomobject]@{
    no = $no
    raw_numeric_count = $rawNumericCount
    first_zero_position = $firstZeroPosition
    effective_profile_length = $effectiveLength
    signal_position_preview = $signalPositionChecks
    background_preview = $signalPositionChecks
  })
}

$descendingContinuous = $true
for ($i = 1; $i -lt $noValues.Count; $i++) {
  if ($noValues[$i - 1] -ne ($noValues[$i] + 1)) {
    $descendingContinuous = $false
    break
  }
}

$duplicateNo = @($noValues | Group-Object | Where-Object { $_.Count -gt 1 } | ForEach-Object { [int]$_.Name })

$projectBlocks = @()
for ($n = 1; $n -le 5; $n++) {
  $projectIndex = Find-FirstIndex -Values $header -Needle ("$projectPrefix" + "$n")
  $tIndex = Find-FirstIndex -Values $header -Needle ("T" + "$n")
  $cIndex = Find-FirstIndex -Values $header -Needle ("C" + "$n")
  $resultIndex = Find-FirstIndex -Values $header -Needle ("$resultPrefix" + "$n")
  $tcIndex = if ($resultIndex -ge 0) { Find-FirstIndex -Values $header -Needle "T/C" -Start ($resultIndex + 1) } else { -1 }
  $projectBlocks += [pscustomobject]@{
    project_number = $n
    project = New-ColumnInfo -Header $header -Index $projectIndex
    t = New-ColumnInfo -Header $header -Index $tIndex
    c = New-ColumnInfo -Header $header -Index $cIndex
    result = New-ColumnInfo -Header $header -Index $resultIndex
    tc = New-ColumnInfo -Header $header -Index $tcIndex
  }
}

$signalPositionStatus = if ($RequestedSignalPosition.Count -gt 0) {
  "Data profile signal positions explicitly supplied for inspection; confirm they are scientifically intended before processing"
} else {
  "not extracted; ask whether the R&D user needs a Data profile position signal value and which position to use"
}

$summary = [pscustomobject]@{
  file = $resolvedPath
  recognized_format = "qdot_immunofluorescence_reader_csv"
  detected_encoding = $decoded.name
  header_column_count = $header.Count
  data_row_count = $dataRows.Count
  no = [pscustomobject]@{
    column = ConvertTo-ExcelColumnName -Index $noIndex
    first_row_no = if ($noValues.Count -gt 0) { $noValues[0] } else { $null }
    last_row_no = if ($noValues.Count -gt 0) { $noValues[$noValues.Count - 1] } else { $null }
    min_no = if ($noValues.Count -gt 0) { ($noValues | Measure-Object -Minimum).Minimum } else { $null }
    max_no = if ($noValues.Count -gt 0) { ($noValues | Measure-Object -Maximum).Maximum } else { $null }
    descending_continuous = $descendingContinuous
    duplicate_no = $duplicateNo
  }
  project_blocks = $projectBlocks
  raw_profile = [pscustomobject]@{
    start_column = ConvertTo-ExcelColumnName -Index $dataIndex
    start_header = $header[$dataIndex]
    first_point_position = 1
    rows_without_first_zero = $rowsWithoutZero
    first_zero_position_min = if ($firstZeroPositions.Count -gt 0) { ($firstZeroPositions | Measure-Object -Minimum).Minimum } else { $null }
    first_zero_position_max = if ($firstZeroPositions.Count -gt 0) { ($firstZeroPositions | Measure-Object -Maximum).Maximum } else { $null }
    effective_length_min = if ($effectiveLengths.Count -gt 0) { ($effectiveLengths | Measure-Object -Minimum).Minimum } else { $null }
    effective_length_max = if ($effectiveLengths.Count -gt 0) { ($effectiveLengths | Measure-Object -Maximum).Maximum } else { $null }
  }
  signal_position = [pscustomobject]@{
    status = $signalPositionStatus
    requested_positions = $RequestedSignalPosition
    parameter = "SignalPosition"
  }
  background = [pscustomobject]@{
    status = $signalPositionStatus
    requested_positions = $RequestedSignalPosition
    compatibility_note = "alias for signal_position"
    alias_parameter_used = $usedBackgroundAlias
  }
  recognition_status = [pscustomobject]@{
    file = "recognized"
    no_order = "matched_pending_design"
    project_block = "pending_project_block"
    raw_profile = "recognized_profile"
    signal_position = if ($RequestedSignalPosition.Count -gt 0) { "preview_only" } else { "pending_signal_position" }
    background = if ($RequestedSignalPosition.Count -gt 0) { "preview_only" } else { "pending_signal_position" }
    design_mapping = "pending_design_mapping"
  }
  processing_gate = [pscustomobject]@{
    status = "recognition_only"
    allowed_outputs = @(
      "raw data recognition summary",
      "missing confirmation checklist",
      "draft NO-to-design mapping table",
      "Data profile signal preview explicitly marked as preview"
    )
    blocked_outputs = @(
      "formal Data profile signal extraction or background correction",
      "derived metrics that depend on Data profile signal",
      "group summary or replicate merge",
      "standard curve fitting or concentration back-calculation",
      "quality-control pass/fail conclusion",
      "final section 7 conclusion data",
      "formal section 9 processed experimental data"
    )
    missing_confirmations = @(
      "analysis project block",
      "NO-to-experiment-design mapping",
      "Data profile signal position",
      "processing formulas",
      "grouping and replicate rules",
      "quality-control thresholds",
      "output format"
    )
  }
  follow_up_sequence = @(
    [pscustomobject]@{ order = 0; level = "output intent"; question = (ConvertFrom-Utf8HexText -Hex "e69cace6aca1e58588e58faae99c80e8a681e58e9fe5a78be695b0e68daee8af86e588abe69198e8a681efbc8ce8bf98e698afe5b88ce69c9be7bba7e7bbade8bf9be585a5e695b0e68daee5a484e790862fe5ae9ee9aa8ce8aeb0e5bd95e695b4e79086efbc9f") }
    [pscustomobject]@{ order = 1; level = "project block"; question = (ConvertFrom-Utf8HexText -Hex "e8afb7e7a1aee8aea4e69cace6aca1e58e9fe5a78be695b0e68daee99c80e8a681e4bdbfe794a8e593aae4b8aae9a1b9e79baee59d97efbc8ce4be8be5a682e9a1b9e79bae31e38081e9a1b9e79bae32e38081e9a1b9e79bae33e38081e9a1b9e79bae34e68896e9a1b9e79bae35e38082") }
    [pscustomobject]@{ order = 2; level = "NO design mapping"; question = (ConvertFrom-Utf8HexText -Hex "e8afb7e68f90e4be9be69cace6aca1e5ae9ee9aa8ce8aebee8aea1e4b8ade79a84e8af95e58982e58da1e6b58be8af95e9a1bae5ba8fefbc8ce68896e8afb4e6988ee6af8fe4b8aa204e4f20e5afb9e5ba94e79a84e6a0b7e69cac2fe6b593e5baa62fe7bb84e588ab2fe9878de5a48de7bc96e58fb7efbc9be5908ee7bbade68c89204e4f20e4b88ee5ae9ee9aa8ce8aebee8aea1e9a1bae5ba8fe58cb9e9858defbc8ce4b88de68c892043535620e8a18ce58fb7e58cb9e9858de38082") }
    [pscustomobject]@{ order = 3; level = "Data profile signal position"; question = (ConvertFrom-Utf8HexText -Hex "e69cace6aca1e698afe590a6e99c80e8a681e68f90e58f9620446174612fe695b0e68dae20e8b5b7e5a78be5b3b0e59bbee69f90e4b8aae6849fe585b4e8b6a3e4bd8de7bdaee79a84e58e9fe5a78be58589e4bfa1e58fb7e580bcefbc9fe5a682e99c80e8a681efbc8ce8afb7e8afb4e6988ee4bd8de7bdaeefbc88e4be8be5a68220323030e38081323530e3808137353020e68896e585b6e4bb96e4bd8de7bdaeefbc89e38082") }
    [pscustomobject]@{ order = 4; level = "processing rules"; question = (ConvertFrom-Utf8HexText -Hex "e8afb7e7a1aee8aea4e69cace6aca1e4bdbfe794a8e593aae4ba9be5a484e79086e585ace5bc8fe38081e58886e7bb842fe9878de5a48de8a784e58899e38081e8b4a8e68ea7e99888e580bce5928ce8be93e587bae6a0bce5bc8fe38082") }
  )
  required_follow_up = @(
    (ConvertFrom-Utf8HexText -Hex "e69cace6aca1e58588e58faae99c80e8a681e58e9fe5a78be695b0e68daee8af86e588abe69198e8a681efbc8ce8bf98e698afe5b88ce69c9be7bba7e7bbade8bf9be585a5e695b0e68daee5a484e790862fe5ae9ee9aa8ce8aeb0e5bd95e695b4e79086efbc9f"),
    (ConvertFrom-Utf8HexText -Hex "e8afb7e7a1aee8aea4e69cace6aca1e58e9fe5a78be695b0e68daee99c80e8a681e4bdbfe794a8e593aae4b8aae9a1b9e79baee59d97efbc8ce4be8be5a682e9a1b9e79bae31e38081e9a1b9e79bae32e38081e9a1b9e79bae33e38081e9a1b9e79bae34e68896e9a1b9e79bae35e38082"),
    (ConvertFrom-Utf8HexText -Hex "e8afb7e68f90e4be9be69cace6aca1e5ae9ee9aa8ce8aebee8aea1e4b8ade79a84e8af95e58982e58da1e6b58be8af95e9a1bae5ba8fefbc8ce68896e8afb4e6988ee6af8fe4b8aa204e4f20e5afb9e5ba94e79a84e6a0b7e69cac2fe6b593e5baa62fe7bb84e588ab2fe9878de5a48de7bc96e58fb7efbc9be5908ee7bbade68c89204e4f20e4b88ee5ae9ee9aa8ce8aebee8aea1e9a1bae5ba8fe58cb9e9858defbc8ce4b88de68c892043535620e8a18ce58fb7e58cb9e9858de38082"),
    (ConvertFrom-Utf8HexText -Hex "e69cace6aca1e698afe590a6e99c80e8a681e68f90e58f9620446174612fe695b0e68dae20e8b5b7e5a78be5b3b0e59bbee69f90e4b8aae6849fe585b4e8b6a3e4bd8de7bdaee79a84e58e9fe5a78be58589e4bfa1e58fb7e580bcefbc9fe5a682e99c80e8a681efbc8ce8afb7e8afb4e6988ee4bd8de7bdaeefbc88e4be8be5a68220323030e38081323530e3808137353020e68896e585b6e4bb96e4bd8de7bdaeefbc89e38082"),
    (ConvertFrom-Utf8HexText -Hex "e8afb7e7a1aee8aea4e69cace6aca1e4bdbfe794a8e593aae4ba9be5a484e79086e585ace5bc8fe38081e58886e7bb842fe9878de5a48de8a784e58899e38081e8b4a8e68ea7e99888e580bce5928ce8be93e587bae6a0bce5bc8fe38082")
  )
  row_preview = @($rowSummaries | Select-Object -First 5)
}

if ($OutputFormat -eq "markdown") {
  ConvertTo-ReaderCsvMarkdown -Summary $summary
} else {
  $summary | ConvertTo-Json -Depth 10
}
