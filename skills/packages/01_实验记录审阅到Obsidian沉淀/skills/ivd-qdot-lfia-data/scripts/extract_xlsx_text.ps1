param(
  [Parameter(Mandatory = $true)]
  [string]$Path,

  [string]$Sheet,

  [switch]$AsJson
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Read-ZipEntryText {
  param(
    [Parameter(Mandatory = $true)] $Zip,
    [Parameter(Mandatory = $true)] [string]$Name
  )

  $entry = $Zip.GetEntry($Name)
  if (-not $entry) { return $null }

  $stream = $entry.Open()
  try {
    $reader = [System.IO.StreamReader]::new($stream, [System.Text.Encoding]::UTF8)
    try {
      return $reader.ReadToEnd()
    } finally {
      $reader.Dispose()
    }
  } finally {
    $stream.Dispose()
  }
}

function Resolve-CellValue {
  param(
    [Parameter(Mandatory = $true)] $Cell,
    [AllowEmptyCollection()]
    [string[]]$SharedStrings = @()
  )

  $hasType = $Cell.PSObject.Properties.Name -contains "t"
  $type = if ($hasType) { [string]$Cell.t } else { "" }
  $hasValueNode = $Cell.PSObject.Properties.Name -contains "v"
  $valueNode = if ($hasValueNode) { $Cell.v } else { $null }

  if ($type -eq "s") {
    if (-not $valueNode) { return "" }
    $idx = [int]$valueNode
    if ($idx -ge 0 -and $idx -lt $SharedStrings.Count) {
      return $SharedStrings[$idx]
    }
    return ""
  }

  if ($type -eq "inlineStr") {
    $hasInlineString = $Cell.PSObject.Properties.Name -contains "is"
    if ($hasInlineString -and $Cell.is) { return [string]$Cell.is.InnerText }
    return ""
  }
  if ($type -eq "str") { return [string]$valueNode }
  if ($valueNode) { return [string]$valueNode }
  return ""
}

$resolvedPath = (Resolve-Path -LiteralPath $Path).Path

Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [System.IO.Compression.ZipFile]::OpenRead($resolvedPath)

try {
  [xml]$sharedXml = Read-ZipEntryText -Zip $zip -Name "xl/sharedStrings.xml"
  $sharedStrings = @()
  if ($sharedXml -and $sharedXml.sst -and $sharedXml.sst.si) {
    foreach ($si in $sharedXml.sst.si) {
      $sharedStrings += [string]$si.InnerText
    }
  }

  [xml]$workbookXml = Read-ZipEntryText -Zip $zip -Name "xl/workbook.xml"
  [xml]$relsXml = Read-ZipEntryText -Zip $zip -Name "xl/_rels/workbook.xml.rels"

  $relationshipTargets = @{}
  foreach ($relationship in $relsXml.Relationships.Relationship) {
    $relationshipTargets[[string]$relationship.Id] = [string]$relationship.Target
  }

  $sheets = @()
  foreach ($sheetNode in $workbookXml.workbook.sheets.sheet) {
    $relationshipId = [string]$sheetNode.GetAttribute("id", "http://schemas.openxmlformats.org/officeDocument/2006/relationships")
    $target = $relationshipTargets[$relationshipId]
    if (-not $target) { continue }

    $entryName = if ($target.StartsWith("/")) {
      $target.TrimStart("/")
    } else {
      "xl/" + $target.TrimStart("/")
    }

    $sheetName = [string]$sheetNode.name
    if ($Sheet -and $sheetName -ne $Sheet) { continue }

    [xml]$worksheetXml = Read-ZipEntryText -Zip $zip -Name $entryName
    $rows = @()

    foreach ($rowNode in $worksheetXml.worksheet.sheetData.row) {
      $cells = @()
      $hasCells = $rowNode.PSObject.Properties.Name -contains "c"
      if (-not $hasCells) { continue }

      foreach ($cellNode in $rowNode.c) {
        $value = Resolve-CellValue -Cell $cellNode -SharedStrings ([string[]]$sharedStrings)
        if ($value -ne "") {
          $cells += [pscustomobject]@{
            ref = [string]$cellNode.r
            value = $value
          }
        }
      }

      if ($cells.Count -gt 0) {
        $rows += [pscustomobject]@{
          row = [int]$rowNode.r
          cells = $cells
        }
      }
    }

    $sheets += [pscustomobject]@{
      name = $sheetName
      path = $entryName
      rows = $rows
    }
  }

  if ($AsJson) {
    $sheets | ConvertTo-Json -Depth 8
  } else {
    foreach ($sheetInfo in $sheets) {
      "=== Sheet: $($sheetInfo.name) ($($sheetInfo.path)) ==="
      foreach ($row in $sheetInfo.rows) {
        $cellText = @()
        foreach ($cell in $row.cells) {
          $cellText += "$($cell.ref)=$($cell.value)"
        }
        "Row $($row.row): " + ($cellText -join " | ")
      }
    }
  }
} finally {
  $zip.Dispose()
}
