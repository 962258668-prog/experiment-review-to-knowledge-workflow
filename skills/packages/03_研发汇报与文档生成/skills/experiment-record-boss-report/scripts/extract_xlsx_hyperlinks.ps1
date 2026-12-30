param(
    [Parameter(Mandatory = $true)]
    [string]$Path,

    [string]$SheetName,

    [ValidateSet('json', 'markdown', 'csv')]
    [string]$OutputFormat = 'json'
)

$ErrorActionPreference = 'Stop'

function Resolve-ZipPartPath {
    param(
        [string]$BaseDirectory,
        [string]$Target
    )

    if ($Target.StartsWith('/')) {
        return $Target.TrimStart('/').Replace('\', '/')
    }

    $combined = if ([string]::IsNullOrWhiteSpace($BaseDirectory)) {
        $Target
    } else {
        "$BaseDirectory/$Target"
    }

    $parts = New-Object System.Collections.Generic.List[string]
    foreach ($part in ($combined -split '/')) {
        if ([string]::IsNullOrWhiteSpace($part) -or $part -eq '.') { continue }
        if ($part -eq '..') {
            if ($parts.Count -gt 0) { $parts.RemoveAt($parts.Count - 1) }
            continue
        }
        $parts.Add($part)
    }
    return ($parts -join '/')
}

function Get-ColumnIndex {
    param([string]$CellRef)
    $letters = ([regex]::Match($CellRef, '^[A-Z]+')).Value
    $index = 0
    foreach ($ch in $letters.ToCharArray()) {
        $index = ($index * 26) + ([int][char]$ch - [int][char]'A' + 1)
    }
    return $index
}

function ConvertTo-MarkdownTable {
    param($Rows)

    $headers = @('Sheet', 'Cell', 'Text', 'Target', 'Location', 'RowText')
    $lines = New-Object System.Collections.Generic.List[string]
    $lines.Add('| ' + ($headers -join ' | ') + ' |')
    $lines.Add('| ' + (($headers | ForEach-Object { '---' }) -join ' | ') + ' |')

    $rowList = New-Object System.Collections.Generic.List[object]
    foreach ($item in $Rows) {
        [void]$rowList.Add($item)
    }

    foreach ($row in $rowList) {
        $values = foreach ($header in $headers) {
            $value = [string]$row.$header
            $value = $value -replace '\|', '\|' -replace "`r?`n", ' '
            $value
        }
        $lines.Add('| ' + ($values -join ' | ') + ' |')
    }

    $lines -join [Environment]::NewLine
}

$resolvedPath = (Resolve-Path -LiteralPath $Path).Path
$tempDir = Join-Path ([System.IO.Path]::GetTempPath()) ("xlsx-links-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $tempDir | Out-Null

try {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::ExtractToDirectory($resolvedPath, $tempDir)

    $sharedStrings = @()
    $sharedPath = Join-Path $tempDir 'xl/sharedStrings.xml'
    if (Test-Path -LiteralPath $sharedPath) {
        [xml]$sharedXml = Get-Content -LiteralPath $sharedPath -Raw -Encoding UTF8
        $sharedStrings = @($sharedXml.sst.si | ForEach-Object { $_.InnerText })
    }

    [xml]$workbookXml = Get-Content -LiteralPath (Join-Path $tempDir 'xl/workbook.xml') -Raw -Encoding UTF8
    [xml]$workbookRelsXml = Get-Content -LiteralPath (Join-Path $tempDir 'xl/_rels/workbook.xml.rels') -Raw -Encoding UTF8

    $workbookRelMap = @{}
    foreach ($rel in $workbookRelsXml.Relationships.Relationship) {
        $workbookRelMap[$rel.Id] = $rel.Target
    }

    $officeRelNs = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    $results = New-Object System.Collections.Generic.List[object]

    foreach ($sheet in $workbookXml.workbook.sheets.sheet) {
        $name = [string]$sheet.name
        if ($SheetName -and $name -ne $SheetName) { continue }

        $sheetRelId = $sheet.GetAttribute('id', $officeRelNs)
        if (-not $workbookRelMap.ContainsKey($sheetRelId)) { continue }

        $sheetPart = Resolve-ZipPartPath -BaseDirectory 'xl' -Target $workbookRelMap[$sheetRelId]
        $sheetDiskPath = Join-Path $tempDir ($sheetPart -replace '/', [System.IO.Path]::DirectorySeparatorChar)
        if (-not (Test-Path -LiteralPath $sheetDiskPath)) { continue }

        [xml]$sheetXml = Get-Content -LiteralPath $sheetDiskPath -Raw -Encoding UTF8

        $sheetDir = Split-Path -Path $sheetPart -Parent
        $sheetFile = Split-Path -Path $sheetPart -Leaf
        $sheetRelsPart = Resolve-ZipPartPath -BaseDirectory $sheetDir -Target ("_rels/$sheetFile.rels")
        $sheetRelsPath = Join-Path $tempDir ($sheetRelsPart -replace '/', [System.IO.Path]::DirectorySeparatorChar)

        $sheetRelMap = @{}
        if (Test-Path -LiteralPath $sheetRelsPath) {
            [xml]$sheetRelsXml = Get-Content -LiteralPath $sheetRelsPath -Raw -Encoding UTF8
            foreach ($rel in $sheetRelsXml.Relationships.Relationship) {
                $sheetRelMap[$rel.Id] = [pscustomobject]@{
                    Target = [string]$rel.Target
                    TargetMode = [string]$rel.TargetMode
                }
            }
        }

        $cellText = @{}
        $rowCells = @{}

        foreach ($cell in $sheetXml.worksheet.sheetData.row.c) {
            $ref = [string]$cell.r
            if ([string]::IsNullOrWhiteSpace($ref)) { continue }

            $text = ''
            if ($cell.t -eq 's' -and $cell.v -ne $null) {
                $idx = [int]$cell.v
                if ($idx -ge 0 -and $idx -lt $sharedStrings.Count) { $text = [string]$sharedStrings[$idx] }
            } elseif ($cell.t -eq 'inlineStr') {
                $text = [string]$cell.is.InnerText
            } elseif ($cell.v -ne $null) {
                $text = [string]$cell.v
            }

            $cellText[$ref] = $text
            $rowNumber = ([regex]::Match($ref, '\d+$')).Value
            if (-not $rowCells.ContainsKey($rowNumber)) {
                $rowCells[$rowNumber] = New-Object System.Collections.Generic.List[object]
            }
            $rowCells[$rowNumber].Add([pscustomobject]@{
                Cell = $ref
                Text = $text
                Column = Get-ColumnIndex -CellRef $ref
            })
        }

        $hyperlinks = @()
        if ($sheetXml.worksheet.hyperlinks -and $sheetXml.worksheet.hyperlinks.hyperlink) {
            $hyperlinks = @($sheetXml.worksheet.hyperlinks.hyperlink)
        }

        foreach ($hyperlink in $hyperlinks) {
            $ref = [string]$hyperlink.ref
            $firstCell = ($ref -split ':')[0]
            $rowNumber = ([regex]::Match($firstCell, '\d+$')).Value
            $relId = $hyperlink.GetAttribute('id', $officeRelNs)
            $target = ''
            $targetMode = ''
            if ($relId -and $sheetRelMap.ContainsKey($relId)) {
                $target = $sheetRelMap[$relId].Target
                $targetMode = $sheetRelMap[$relId].TargetMode
            }

            $display = [string]$hyperlink.display
            $text = if ($display) { $display } elseif ($cellText.ContainsKey($firstCell)) { [string]$cellText[$firstCell] } else { '' }
            $location = [string]$hyperlink.location
            $tooltip = [string]$hyperlink.tooltip
            $rowText = ''
            if ($rowCells.ContainsKey($rowNumber)) {
                $rowText = (($rowCells[$rowNumber] | Sort-Object Column | ForEach-Object { $_.Text }) -join ' | ')
            }

            $results.Add([pscustomobject]@{
                Workbook = $resolvedPath
                Sheet = $name
                Cell = $ref
                Text = $text
                Target = $target
                TargetMode = $targetMode
                Location = $location
                Tooltip = $tooltip
                Row = $rowNumber
                RowText = $rowText
            })
        }
    }

    if ($OutputFormat -eq 'json') {
        $results | ConvertTo-Json -Depth 5
    } elseif ($OutputFormat -eq 'csv') {
        $results | ConvertTo-Csv -NoTypeInformation
    } else {
        ConvertTo-MarkdownTable -Rows $results
    }
}
finally {
    if (Test-Path -LiteralPath $tempDir) {
        Remove-Item -LiteralPath $tempDir -Recurse -Force
    }
}
