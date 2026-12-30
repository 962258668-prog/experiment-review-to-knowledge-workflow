param(
  [Parameter(Mandatory = $true)]
  [string]$Path,

  [string[]]$ExpectedSheetNames = @("主页", "原始数据", "处理好的数据"),

  [string[]]$ExpectedProcessedHeader = @("NO", "实验条件", "T", "C", "T/C"),

  [string[]]$PreviewProcessedRows = @("1", "2"),

  [string]$SourceCsvPath = ""
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

if ($ExpectedSheetNames.Count -eq 1 -and $ExpectedSheetNames[0] -match ",") {
  $ExpectedSheetNames = @($ExpectedSheetNames[0].Split(",") | ForEach-Object { $_.Trim() })
}
if ($ExpectedProcessedHeader.Count -eq 1 -and $ExpectedProcessedHeader[0] -match ",") {
  $ExpectedProcessedHeader = @($ExpectedProcessedHeader[0].Split(",") | ForEach-Object { $_.Trim() })
}
$normalizedPreviewProcessedRows = @()
foreach ($rowValue in $PreviewProcessedRows) {
  foreach ($part in ([string]$rowValue).Split(",")) {
    $trimmed = $part.Trim()
    if ($trimmed -ne "") {
      $normalizedPreviewProcessedRows += [int]$trimmed
    }
  }
}
if ($normalizedPreviewProcessedRows.Count -eq 0) {
  $normalizedPreviewProcessedRows = @(1, 2)
}

function Add-Check {
  param(
    [AllowEmptyCollection()]
    [Parameter(Mandatory = $true)][System.Collections.Generic.List[object]]$Checks,
    [Parameter(Mandatory = $true)][string]$Name,
    [Parameter(Mandatory = $true)][bool]$Passed,
    [string]$Detail = ""
  )

  $Checks.Add([pscustomobject]@{
    name = $Name
    passed = $Passed
    detail = $Detail
  })
}

function Read-ZipEntryText {
  param(
    [Parameter(Mandatory = $true)][System.IO.Compression.ZipArchive]$Zip,
    [Parameter(Mandatory = $true)][string]$Name
  )

  $entry = $Zip.GetEntry($Name)
  if ($null -eq $entry) {
    throw "Workbook is missing required entry: $Name"
  }

  $reader = [System.IO.StreamReader]::new($entry.Open(), [System.Text.Encoding]::UTF8)
  try {
    return $reader.ReadToEnd()
  } finally {
    $reader.Dispose()
  }
}

function Convert-XmlCellText {
  param([Parameter(Mandatory = $true)][string]$Value)

  return [System.Net.WebUtility]::HtmlDecode($Value)
}

function Convert-ExcelColumnNameToNumber {
  param([Parameter(Mandatory = $true)][string]$Name)

  $value = 0
  foreach ($char in $Name.ToUpperInvariant().ToCharArray()) {
    $value = ($value * 26) + ([int][char]$char - [int][char]'A' + 1)
  }
  return $value
}

function Convert-CellXmlToText {
  param([Parameter(Mandatory = $true)][string]$CellXml)

  $textMatch = [regex]::Match($CellXml, '<t[^>]*>(.*?)</t>', [System.Text.RegularExpressions.RegexOptions]::Singleline)
  if ($textMatch.Success) {
    return Convert-XmlCellText -Value $textMatch.Groups[1].Value
  }

  $valueMatch = [regex]::Match($CellXml, '<v>(.*?)</v>', [System.Text.RegularExpressions.RegexOptions]::Singleline)
  if ($valueMatch.Success) {
    return $valueMatch.Groups[1].Value
  }

  $formulaMatch = [regex]::Match($CellXml, '<f[^>]*>(.*?)</f>', [System.Text.RegularExpressions.RegexOptions]::Singleline)
  if ($formulaMatch.Success) {
    return "=" + (Convert-XmlCellText -Value $formulaMatch.Groups[1].Value)
  }

  return ""
}

function Get-RowValuesFromWorksheetXml {
  param(
    [Parameter(Mandatory = $true)][string]$WorksheetXml,
    [Parameter(Mandatory = $true)][int]$RowNumber,
    [int]$ExpectedColumnCount = 0
  )

  $pattern = '<row r="' + $RowNumber + '"[^>]*>(.*?)</row>'
  $rowMatch = [regex]::Match($WorksheetXml, $pattern, [System.Text.RegularExpressions.RegexOptions]::Singleline)
  if (-not $rowMatch.Success) {
    if ($ExpectedColumnCount -gt 0) {
      return [string[]](@("") * $ExpectedColumnCount)
    }
    return @()
  }

  $cells = [regex]::Matches($rowMatch.Groups[1].Value, '<c r="([A-Z]+)\d+"[^>]*?/>|<c r="([A-Z]+)\d+"[^>]*>.*?</c>', [System.Text.RegularExpressions.RegexOptions]::Singleline)
  $maxColumn = $ExpectedColumnCount
  foreach ($cell in $cells) {
    $columnName = if ($cell.Groups[1].Success) { $cell.Groups[1].Value } else { $cell.Groups[2].Value }
    $columnNumber = Convert-ExcelColumnNameToNumber -Name $columnName
    if ($columnNumber -gt $maxColumn) { $maxColumn = $columnNumber }
  }

  if ($maxColumn -eq 0) { return @() }
  $values = [string[]]::new($maxColumn)
  for ($i = 0; $i -lt $values.Length; $i++) { $values[$i] = "" }
  foreach ($cell in $cells) {
    $columnName = if ($cell.Groups[1].Success) { $cell.Groups[1].Value } else { $cell.Groups[2].Value }
    $columnNumber = Convert-ExcelColumnNameToNumber -Name $columnName
    if ($columnNumber -ge 1 -and $columnNumber -le $values.Length) {
      $values[$columnNumber - 1] = Convert-CellXmlToText -CellXml $cell.Value
    }
  }

  return $values
}

function Get-Dimension {
  param([Parameter(Mandatory = $true)][string]$WorksheetXml)

  $match = [regex]::Match($WorksheetXml, '<dimension ref="([^"]+)"')
  if ($match.Success) { return $match.Groups[1].Value }
  return ""
}

function Test-ContainsAllInOrder {
  param(
    [AllowEmptyString()]
    [string[]]$Actual,
    [Parameter(Mandatory = $true)][string[]]$Expected
  )

  $cursor = 0
  foreach ($expectedValue in $Expected) {
    $found = $false
    for ($i = $cursor; $i -lt $Actual.Count; $i++) {
      if ($Actual[$i] -eq $expectedValue) {
        $cursor = $i + 1
        $found = $true
        break
      }
    }
    if (-not $found) { return $false }
  }
  return $true
}

function Register-ChineseCodePages {
  try {
    [System.Text.Encoding]::RegisterProvider([System.Text.CodePagesEncodingProvider]::Instance)
  } catch {
  }
}

function Get-EncodingOrNull {
  param([Parameter(Mandatory = $true)][object]$Name)

  try {
    return [System.Text.Encoding]::GetEncoding($Name)
  } catch {
    return $null
  }
}

function Read-CsvText {
  param(
    [Parameter(Mandatory = $true)][string]$LiteralPath,
    [string[]]$RequiredHeaders = @()
  )

  Register-ChineseCodePages
  $bytes = [System.IO.File]::ReadAllBytes($LiteralPath)
  $candidates = @(
    [pscustomobject]@{ name = "utf-8-strict"; encoding = (New-Object System.Text.UTF8Encoding($false, $true)) },
    [pscustomobject]@{ name = "gb18030"; encoding = (Get-EncodingOrNull -Name "GB18030") },
    [pscustomobject]@{ name = "gbk"; encoding = (Get-EncodingOrNull -Name 936) },
    [pscustomobject]@{ name = "default"; encoding = [System.Text.Encoding]::Default }
  ) | Where-Object { $null -ne $_.encoding }

  $best = $null
  foreach ($candidate in $candidates) {
    try {
      $text = $candidate.encoding.GetString($bytes)
      $headerLineEnd = $text.IndexOf("`n")
      $headerLine = if ($headerLineEnd -ge 0) { $text.Substring(0, $headerLineEnd).TrimEnd("`r") } else { $text.TrimEnd("`r") }
      $header = @($headerLine.Split(","))
      $score = 0
      foreach ($requiredHeader in $RequiredHeaders) {
        if ($header -contains $requiredHeader) { $score += 4 }
      }
      if ($text -notmatch [char]0xFFFD) { $score += 1 }

      $current = [pscustomobject]@{
        name = $candidate.name
        text = $text
        score = $score
      }
      if ($null -eq $best -or $current.score -gt $best.score) {
        $best = $current
      }
    } catch {
    }
  }

  if ($null -eq $best -or $best.score -lt 1) {
    throw "无法识别 CSV 编码或表头：$LiteralPath"
  }

  return $best
}

function Parse-CsvRows {
  param([Parameter(Mandatory = $true)][string]$Text)

  $rows = [System.Collections.Generic.List[object]]::new()
  $row = [System.Collections.Generic.List[string]]::new()
  $field = [System.Text.StringBuilder]::new()
  $inQuotes = $false

  for ($i = 0; $i -lt $Text.Length; $i++) {
    $ch = $Text[$i]
    if ($inQuotes) {
      if ($ch -eq '"') {
        if (($i + 1) -lt $Text.Length -and $Text[$i + 1] -eq '"') {
          [void]$field.Append('"')
          $i++
        } else {
          $inQuotes = $false
        }
      } else {
        [void]$field.Append($ch)
      }
      continue
    }

    if ($ch -eq '"') {
      $inQuotes = $true
    } elseif ($ch -eq ',') {
      $row.Add($field.ToString())
      [void]$field.Clear()
    } elseif ($ch -eq "`r") {
      if (($i + 1) -lt $Text.Length -and $Text[$i + 1] -eq "`n") { $i++ }
      $row.Add($field.ToString())
      $rows.Add([string[]]$row.ToArray())
      $row.Clear()
      [void]$field.Clear()
    } elseif ($ch -eq "`n") {
      $row.Add($field.ToString())
      $rows.Add([string[]]$row.ToArray())
      $row.Clear()
      [void]$field.Clear()
    } else {
      [void]$field.Append($ch)
    }
  }

  if ($field.Length -gt 0 -or $row.Count -gt 0) {
    $row.Add($field.ToString())
    $rows.Add([string[]]$row.ToArray())
  }

  for ($i = $rows.Count - 1; $i -ge 0; $i--) {
    $hasValue = $false
    foreach ($value in [string[]]($rows[$i])) {
      if ($value -ne "") {
        $hasValue = $true
        break
      }
    }
    if (-not $hasValue) { $rows.RemoveAt($i) }
  }

  return ,$rows
}

function Compare-WorksheetXmlToRows {
  param(
    [Parameter(Mandatory = $true)][string]$WorksheetXml,
    [Parameter(Mandatory = $true)][System.Collections.Generic.List[object]]$ExpectedRows,
    [int]$MaxMismatchPreview = 10
  )

  $mismatchCount = 0
  $mismatchPreview = [System.Collections.Generic.List[object]]::new()
  $actualRowCount = [regex]::Matches($WorksheetXml, '<row r="\d+"').Count

  if ($actualRowCount -ne $ExpectedRows.Count) {
    $mismatchCount += 1
    $mismatchPreview.Add([pscustomobject]@{
      type = "row_count"
      expected = $ExpectedRows.Count
      actual = $actualRowCount
    })
  }

  for ($rowIndex = 0; $rowIndex -lt $ExpectedRows.Count; $rowIndex++) {
    $rowNumber = $rowIndex + 1
    $expected = [string[]]($ExpectedRows[$rowIndex])
    $actual = [string[]](Get-RowValuesFromWorksheetXml -WorksheetXml $WorksheetXml -RowNumber $rowNumber)

    if ($actual.Count -ne $expected.Count) {
      $mismatchCount += 1
      if ($mismatchPreview.Count -lt $MaxMismatchPreview) {
        $mismatchPreview.Add([pscustomobject]@{
          type = "column_count"
          row = $rowNumber
          expected = $expected.Count
          actual = $actual.Count
        })
      }
    }

    $compareCount = [math]::Min($actual.Count, $expected.Count)
    for ($columnIndex = 0; $columnIndex -lt $compareCount; $columnIndex++) {
      if ($actual[$columnIndex] -ne $expected[$columnIndex]) {
        $mismatchCount += 1
        if ($mismatchPreview.Count -lt $MaxMismatchPreview) {
          $mismatchPreview.Add([pscustomobject]@{
            type = "cell_value"
            row = $rowNumber
            column = $columnIndex + 1
            expected = $expected[$columnIndex]
            actual = $actual[$columnIndex]
          })
        }
      }
    }
  }

  return [pscustomobject]@{
    expected_rows = $ExpectedRows.Count
    actual_rows = $actualRowCount
    mismatch_count = $mismatchCount
    mismatch_preview = $mismatchPreview
  }
}

$resolvedPath = (Resolve-Path -LiteralPath $Path).Path
$resolvedSourceCsvPath = if ($SourceCsvPath -ne "") { (Resolve-Path -LiteralPath $SourceCsvPath).Path } else { "" }
$checks = [System.Collections.Generic.List[object]]::new()

Add-Type -AssemblyName System.IO.Compression
$stream = [System.IO.File]::Open($resolvedPath, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
$zip = [System.IO.Compression.ZipArchive]::new($stream, [System.IO.Compression.ZipArchiveMode]::Read)
try {
  $workbook = Read-ZipEntryText -Zip $zip -Name "xl/workbook.xml"
  $actualSheetNames = @([regex]::Matches($workbook, '<sheet name="([^"]+)"') | ForEach-Object {
    Convert-XmlCellText -Value $_.Groups[1].Value
  })

  $worksheetXmlByNumber = @{}
  Add-Check -Checks $checks -Name "expected sheet count" -Passed ($actualSheetNames.Count -ge $ExpectedSheetNames.Count) -Detail ("actual={0}; expected_at_least={1}" -f $actualSheetNames.Count, $ExpectedSheetNames.Count)

  $sheetOrderOk = $true
  for ($i = 0; $i -lt $ExpectedSheetNames.Count; $i++) {
    if ($i -ge $actualSheetNames.Count -or $actualSheetNames[$i] -ne $ExpectedSheetNames[$i]) {
      $sheetOrderOk = $false
      break
    }
  }
  Add-Check -Checks $checks -Name "expected first sheets in order" -Passed $sheetOrderOk -Detail ("actual={0}; expected={1}" -f ($actualSheetNames -join " / "), ($ExpectedSheetNames -join " / "))

  $sheetDimensions = [ordered]@{}
  for ($i = 0; $i -lt $ExpectedSheetNames.Count; $i++) {
    $sheetNumber = $i + 1
    $sheetXml = Read-ZipEntryText -Zip $zip -Name "xl/worksheets/sheet$sheetNumber.xml"
    $worksheetXmlByNumber[$sheetNumber] = $sheetXml
    $dimension = Get-Dimension -WorksheetXml $sheetXml
    $sheetDimensions[$ExpectedSheetNames[$i]] = $dimension
    Add-Check -Checks $checks -Name ("sheet{0} has dimension" -f $sheetNumber) -Passed ($dimension -ne "") -Detail $dimension
  }

  $rawDataComparison = $null
  if ($resolvedSourceCsvPath -ne "") {
    $rawDataSheetIndex = [array]::IndexOf($ExpectedSheetNames, "原始数据")
    if ($rawDataSheetIndex -lt 0) { $rawDataSheetIndex = 1 }
    $rawDataSheetNumber = $rawDataSheetIndex + 1
    if (-not $worksheetXmlByNumber.ContainsKey($rawDataSheetNumber)) {
      $worksheetXmlByNumber[$rawDataSheetNumber] = Read-ZipEntryText -Zip $zip -Name "xl/worksheets/sheet$rawDataSheetNumber.xml"
    }
    $sourceCsv = Read-CsvText -LiteralPath $resolvedSourceCsvPath -RequiredHeaders @("NO")
    $sourceRows = Parse-CsvRows -Text $sourceCsv.text
    $rawDataComparison = Compare-WorksheetXmlToRows -WorksheetXml $worksheetXmlByNumber[$rawDataSheetNumber] -ExpectedRows $sourceRows
    Add-Check -Checks $checks -Name "raw data sheet matches source CSV exactly" -Passed ($rawDataComparison.mismatch_count -eq 0) -Detail ("source={0}; expected_rows={1}; actual_rows={2}; mismatches={3}" -f $resolvedSourceCsvPath, $rawDataComparison.expected_rows, $rawDataComparison.actual_rows, $rawDataComparison.mismatch_count)
  }

  $processedSheetIndex = [array]::IndexOf($ExpectedSheetNames, "处理好的数据")
  if ($processedSheetIndex -lt 0) { $processedSheetIndex = 2 }
  $processedSheetNumber = $processedSheetIndex + 1
  $processedXml = if ($worksheetXmlByNumber.ContainsKey($processedSheetNumber)) { $worksheetXmlByNumber[$processedSheetNumber] } else { Read-ZipEntryText -Zip $zip -Name "xl/worksheets/sheet$processedSheetNumber.xml" }
  $processedHeader = [string[]](Get-RowValuesFromWorksheetXml -WorksheetXml $processedXml -RowNumber 1)
  Add-Check -Checks $checks -Name "processed header contains expected fields in order" -Passed (Test-ContainsAllInOrder -Actual $processedHeader -Expected $ExpectedProcessedHeader) -Detail ("actual={0}; expected_order={1}" -f ($processedHeader -join " | "), ($ExpectedProcessedHeader -join " | "))

  $processedPreview = [ordered]@{}
  foreach ($rowNumber in $normalizedPreviewProcessedRows) {
    $processedPreview["row$rowNumber"] = @(Get-RowValuesFromWorksheetXml -WorksheetXml $processedXml -RowNumber $rowNumber)
  }

  $failed = @($checks | Where-Object { -not $_.passed })
  $summary = [pscustomobject]@{
    status = if ($failed.Count -eq 0) { "pass" } else { "fail" }
    workbook = $resolvedPath
    raw_data_source_csv = $resolvedSourceCsvPath
    raw_data_comparison = $rawDataComparison
    sheet_names = $actualSheetNames
    sheet_dimensions = $sheetDimensions
    processed_header = $processedHeader
    processed_preview = $processedPreview
    checks = $checks
  }

  $summary | ConvertTo-Json -Depth 8
  if ($failed.Count -gt 0) {
    exit 1
  }
} finally {
  $zip.Dispose()
  $stream.Dispose()
}
