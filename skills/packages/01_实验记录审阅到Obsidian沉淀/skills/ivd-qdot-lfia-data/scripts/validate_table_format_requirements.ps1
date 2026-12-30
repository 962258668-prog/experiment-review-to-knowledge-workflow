param(
  [Parameter(Mandatory = $true)]
  [string]$Path,

  [ValidateSet("json", "markdown")]
  [string]$OutputFormat = "json"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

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

function Read-CsvText {
  param(
    [Parameter(Mandatory = $true)][string]$LiteralPath,
    [Parameter(Mandatory = $true)][string[]]$RequiredHeaders
  )

  $bytes = [System.IO.File]::ReadAllBytes($LiteralPath)
  $candidates = @(
    [pscustomobject]@{ name = "utf-8-strict"; encoding = (New-Object System.Text.UTF8Encoding($false, $true)) },
    [pscustomobject]@{ name = "utf-8"; encoding = [System.Text.Encoding]::UTF8 },
    [pscustomobject]@{ name = "default"; encoding = [System.Text.Encoding]::Default }
  )

  $best = $null
  foreach ($candidate in $candidates) {
    try {
      $text = $candidate.encoding.GetString($bytes)
      $headerLineEnd = $text.IndexOf("`n")
      $headerLine = if ($headerLineEnd -ge 0) { $text.Substring(0, $headerLineEnd).TrimEnd("`r") } else { $text.TrimEnd("`r") }
      if ($headerLine.Length -gt 0 -and $headerLine[0] -eq [char]0xFEFF) {
        $headerLine = $headerLine.Substring(1)
      }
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
    throw "Could not identify CSV encoding or required headers: $LiteralPath"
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

  if ($rows.Count -gt 0) {
    $first = [string[]]$rows[0]
    if ($first.Count -gt 0 -and $first[0].Length -gt 0 -and $first[0][0] -eq [char]0xFEFF) {
      $first[0] = $first[0].Substring(1)
      $rows[0] = $first
    }
  }

  return ,$rows
}

function Test-RequirementConfirmed {
  param([string]$Value)

  $normalized = ([string]$Value).Trim().ToLowerInvariant()
  $confirmedZh = ConvertFrom-Utf8Hex "e5b7b2e7a1aee8aea4"
  return (@("true", "yes", "y", "1", "confirmed") -contains $normalized) -or (([string]$Value).Trim() -eq $confirmedZh)
}

function Get-RequiredHeaderIndex {
  param(
    [Parameter(Mandatory = $true)][object[]]$Header,
    [Parameter(Mandatory = $true)][string]$Name
  )

  for ($i = 0; $i -lt $Header.Count; $i++) {
    if ($Header[$i] -eq $Name) { return $i }
  }
  throw "CSV is missing required column: $Name"
}

function ConvertTo-MarkdownSafe {
  param([object]$Value)

  if ($null -eq $Value) { return "" }
  return ([string]$Value).Replace("|", "\|").Replace("`r", " ").Replace("`n", " ")
}

function ConvertTo-TableFormatRequirementsMarkdown {
  param([Parameter(Mandatory = $true)]$Summary)

  $md = @{
    Title = ConvertFrom-Utf8Hex "e8a1a8e6a0bce6a0bce5bc8fe8a681e6b182e6a380e69fa5e69198e8a681"
    Status = ConvertFrom-Utf8Hex "e78ab6e68081"
    File = ConvertFrom-Utf8Hex "e69687e4bbb6"
    DataRows = ConvertFrom-Utf8Hex "e695b0e68daee8a18ce695b0"
    Confirmed = ConvertFrom-Utf8Hex "e5b7b2e7a1aee8aea4e8a681e6b182"
    Pending = ConvertFrom-Utf8Hex "e5be85e7a1aee8aea4e58685e5aeb9e8a18c"
    Issues = ConvertFrom-Utf8Hex "e997aee9a298e8a18c"
    Next = ConvertFrom-Utf8Hex "e4b88be4b880e6ada5"
    ConfirmedSection = ConvertFrom-Utf8Hex "e5b7b2e7a1aee8aea4e4bd86e5b09ae69caae799bbe8aeb0e79a84e8a681e6b182"
    None = ConvertFrom-Utf8Hex "e697a0"
    Line = ConvertFrom-Utf8Hex "e8a18ce58fb7"
    Level = ConvertFrom-Utf8Hex "e5b182e7baa7"
    Sheet = ConvertFrom-Utf8Hex "e5b7a5e4bd9ce8a1a8"
    Item = ConvertFrom-Utf8Hex "e6a0bce5bc8fe9a1b9e79bae"
    Requirement = ConvertFrom-Utf8Hex "e585b7e4bd93e8a681e6b182"
    Current = ConvertFrom-Utf8Hex "e5bd93e5898de58685e5aeb9"
    Issue = ConvertFrom-Utf8Hex "e997aee9a298"
    Message = ConvertFrom-Utf8Hex "e8afb4e6988e"
    Blocked = ConvertFrom-Utf8Hex "e7a681e6ada2e8be93e587ba"
  }

  $lines = [System.Collections.Generic.List[string]]::new()
  $lines.Add(("# {0}" -f $md.Title))
  $lines.Add("")
  $lines.Add(("- {0}: {1}" -f $md.Status, $Summary.status))
  $lines.Add(("- {0}: {1}" -f $md.File, $Summary.path))
  $lines.Add(("- {0}: {1}" -f $md.DataRows, $Summary.data_rows))
  $lines.Add(("- {0}: {1}" -f $md.Confirmed, $Summary.confirmed_count))
  $lines.Add(("- {0}: {1}" -f $md.Pending, $Summary.pending_count))
  $lines.Add(("- {0}: {1}" -f $md.Issues, $Summary.issue_count))
  $lines.Add("")
  $lines.Add(("## {0}" -f $md.Next))
  $lines.Add("")
  $lines.Add($Summary.next_action)
  $lines.Add("")
  $lines.Add(("## {0}" -f $md.ConfirmedSection))
  $lines.Add("")
  if ($Summary.confirmed_requirements.Count -eq 0) {
    $lines.Add(("- {0}" -f $md.None))
  } else {
    $lines.Add(("| {0} | {1} | {2} | {3} | {4} |" -f $md.Line, $md.Level, $md.Sheet, $md.Item, $md.Requirement))
    $lines.Add("| --- | --- | --- | --- | --- |")
    foreach ($item in $Summary.confirmed_requirements) {
      $lines.Add(("| {0} | {1} | {2} | {3} | {4} |" -f `
        $item.line,
        (ConvertTo-MarkdownSafe $item.level),
        (ConvertTo-MarkdownSafe $item.sheet),
        (ConvertTo-MarkdownSafe $item.format_item),
        (ConvertTo-MarkdownSafe $item.requirement)))
    }
  }
  $lines.Add("")
  $lines.Add(("## {0}" -f $md.Pending))
  $lines.Add("")
  if ($Summary.pending_unconfirmed_rows.Count -eq 0) {
    $lines.Add(("- {0}" -f $md.None))
  } else {
    $lines.Add(("| {0} | {1} | {2} | {3} | {4} |" -f $md.Line, $md.Level, $md.Sheet, $md.Item, $md.Current))
    $lines.Add("| --- | --- | --- | --- | --- |")
    foreach ($item in $Summary.pending_unconfirmed_rows) {
      $content = if ($item.requirement -ne "") { $item.requirement } elseif ($item.scope -ne "") { $item.scope } else { $item.example }
      $lines.Add(("| {0} | {1} | {2} | {3} | {4} |" -f `
        $item.line,
        (ConvertTo-MarkdownSafe $item.level),
        (ConvertTo-MarkdownSafe $item.sheet),
        (ConvertTo-MarkdownSafe $item.format_item),
        (ConvertTo-MarkdownSafe $content)))
    }
  }
  $lines.Add("")
  $lines.Add(("## {0}" -f $md.Issues))
  $lines.Add("")
  if ($Summary.issues.Count -eq 0) {
    $lines.Add(("- {0}" -f $md.None))
  } else {
    $lines.Add(("| {0} | {1} | {2} |" -f $md.Line, $md.Issue, $md.Message))
    $lines.Add("| --- | --- | --- |")
    foreach ($issue in $Summary.issues) {
      $lines.Add(("| {0} | {1} | {2} |" -f `
        $issue.line,
        (ConvertTo-MarkdownSafe $issue.issue),
        (ConvertTo-MarkdownSafe $issue.message)))
    }
  }
  $lines.Add("")
  $lines.Add(("## {0}" -f $md.Blocked))
  $lines.Add("")
  foreach ($blocked in $Summary.blocked_outputs) {
    $lines.Add(("- {0}" -f $blocked))
  }

  return ($lines -join "`r`n")
}

$c = @{
  Level = ConvertFrom-Utf8Hex "e98787e99b86e5b182e7baa7"
  Sheet = ConvertFrom-Utf8Hex "e98082e794a8e5b7a5e4bd9ce8a1a8"
  Item = ConvertFrom-Utf8Hex "e6a0bce5bc8fe9a1b9e79bae"
  Requirement = ConvertFrom-Utf8Hex "e585b7e4bd93e8a681e6b182"
  Scope = ConvertFrom-Utf8Hex "e98082e794a8e88c83e59bb4"
  Example = ConvertFrom-Utf8Hex "e7a4bae4be8b"
  Universal = ConvertFrom-Utf8Hex "e698afe590a6e9809ae794a8e8a784e58899"
  Note = ConvertFrom-Utf8Hex "e5a487e6b3a8"
}

$requiredHeaders = @($c.Level, $c.Sheet, $c.Item, $c.Requirement, "RequirementConfirmed")
$resolvedPath = (Resolve-Path -LiteralPath $Path).Path
$decoded = Read-CsvText -LiteralPath $resolvedPath -RequiredHeaders $requiredHeaders
$rows = Parse-CsvRows -Text $decoded.text
if ($rows.Count -lt 1) {
  throw "CSV is empty: $resolvedPath"
}

$header = [string[]]$rows[0]
$levelIndex = Get-RequiredHeaderIndex -Header $header -Name $c.Level
$sheetIndex = Get-RequiredHeaderIndex -Header $header -Name $c.Sheet
$itemIndex = Get-RequiredHeaderIndex -Header $header -Name $c.Item
$requirementIndex = Get-RequiredHeaderIndex -Header $header -Name $c.Requirement
$confirmationIndex = Get-RequiredHeaderIndex -Header $header -Name "RequirementConfirmed"
$scopeIndex = -1
$exampleIndex = -1
$universalIndex = -1
$noteIndex = -1
for ($i = 0; $i -lt $header.Count; $i++) {
  if ($header[$i] -eq $c.Scope) { $scopeIndex = $i }
  if ($header[$i] -eq $c.Example) { $exampleIndex = $i }
  if ($header[$i] -eq $c.Universal) { $universalIndex = $i }
  if ($header[$i] -eq $c.Note) { $noteIndex = $i }
}

$confirmed = [System.Collections.Generic.List[object]]::new()
$pending = [System.Collections.Generic.List[object]]::new()
$issues = [System.Collections.Generic.List[object]]::new()
$validFormatItems = @(
  "workbook_format_rule",
  "homepage_format_rule",
  "raw_data_sheet_format_rule",
  "processed_data_sheet_format_rule",
  "numeric_format_rule",
  "conditional_format_rule",
  "print_export_format_rule",
  "protection_trace_format_rule",
  "readability_format_rule"
)

for ($r = 1; $r -lt $rows.Count; $r++) {
  $row = [string[]]$rows[$r]
  $lineNumber = $r + 1
  $get = {
    param([int]$Index)
    if ($Index -ge 0 -and $Index -lt $row.Count) { return ([string]$row[$Index]).Trim() }
    return ""
  }

  $level = & $get $levelIndex
  $sheet = & $get $sheetIndex
  $item = & $get $itemIndex
  $requirement = & $get $requirementIndex
  $confirmation = & $get $confirmationIndex
  $scope = & $get $scopeIndex
  $example = & $get $exampleIndex
  $universal = & $get $universalIndex
  $note = & $get $noteIndex
  $hasContent = ($requirement -ne "" -or $scope -ne "" -or $example -ne "" -or $universal -ne "")
  $isConfirmed = Test-RequirementConfirmed -Value $confirmation

  $record = [pscustomobject]@{
    line = $lineNumber
    level = $level
    sheet = $sheet
    format_item = $item
    requirement = $requirement
    scope = $scope
    example = $example
    universal_rule = $universal
    note = $note
    requirement_confirmed = $confirmation
  }

  if ($item -eq "" -and $hasContent) {
    $issues.Add([pscustomobject]@{
      line = $lineNumber
      issue = "missing_format_item"
      message = "A row with content must include a format item."
    })
    continue
  }

  if ($item -ne "" -and ($validFormatItems -notcontains $item)) {
    $issues.Add([pscustomobject]@{
      line = $lineNumber
      issue = "unknown_format_item"
      format_item = $item
      message = "Format item is not in the current capture checklist."
    })
  }

  if ($isConfirmed) {
    if ($requirement -eq "") {
      $issues.Add([pscustomobject]@{
        line = $lineNumber
        issue = "confirmed_without_requirement"
        format_item = $item
        message = "RequirementConfirmed is set, but the concrete requirement is blank."
      })
    } else {
      $confirmed.Add($record)
    }
  } elseif ($hasContent) {
    $pending.Add($record)
  }
}

$status = if ($issues.Count -gt 0) {
  "needs_fix"
} elseif ($confirmed.Count -gt 0) {
  "ready_to_register"
} else {
  "needs_input"
}

$summary = [pscustomobject]@{
  status = $status
  path = $resolvedPath
  encoding = $decoded.name
  data_rows = [Math]::Max(0, $rows.Count - 1)
  confirmed_count = $confirmed.Count
  pending_count = $pending.Count
  issue_count = $issues.Count
  confirmed_requirements = @($confirmed)
  pending_unconfirmed_rows = @($pending)
  issues = @($issues)
  blocked_outputs = @(
    "workbook_formatting",
    "confirmed_rule_registration",
    "final_report_formatting"
  )
  next_action = if ($status -eq "ready_to_register") {
    "Register confirmed requirements in references/rules-readme.md before applying formatting."
  } elseif ($status -eq "needs_fix") {
    "Fix issue rows before registering or applying formatting requirements."
  } else {
    ("Fill concrete requirements and set RequirementConfirmed to {0} for rows that should become rules." -f (ConvertFrom-Utf8Hex "545255452f5945532f312f636f6e6669726d65642fe5b7b2e7a1aee8aea4"))
  }
}

if ($OutputFormat -eq "markdown") {
  ConvertTo-TableFormatRequirementsMarkdown -Summary $summary
} else {
  $summary | ConvertTo-Json -Depth 10
}
