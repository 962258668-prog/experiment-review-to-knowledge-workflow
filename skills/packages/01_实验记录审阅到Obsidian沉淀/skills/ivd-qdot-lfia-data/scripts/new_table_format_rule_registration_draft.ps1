param(
  [Parameter(Mandatory = $true)]
  [string]$Path,

  [string]$StartRuleId = "",

  [string]$RulesReadmePath = "",

  [string]$ChangeDate = (Get-Date -Format "yyyy-MM-dd"),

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

function ConvertTo-RuleId {
  param([Parameter(Mandatory = $true)][int]$Number)
  return ("R-{0:D4}" -f $Number)
}

function ConvertFrom-RuleId {
  param([Parameter(Mandatory = $true)][string]$RuleId)
  if ($RuleId -notmatch "^R-(\d{4})$") {
    throw "StartRuleId must look like R-0032."
  }
  return [int]$matches[1]
}

function Get-NextRuleIdFromReadme {
  param([Parameter(Mandatory = $true)][string]$LiteralPath)

  $resolvedReadmePath = (Resolve-Path -LiteralPath $LiteralPath).Path
  $readmeText = [System.IO.File]::ReadAllText($resolvedReadmePath, [System.Text.Encoding]::UTF8)
  $matches = [regex]::Matches($readmeText, "\|\s*R-(\d{4})\s*\|")
  $maxRuleNumber = 0
  foreach ($match in $matches) {
    $ruleNumber = [int]$match.Groups[1].Value
    if ($ruleNumber -gt $maxRuleNumber) {
      $maxRuleNumber = $ruleNumber
    }
  }
  return ConvertTo-RuleId -Number ($maxRuleNumber + 1)
}

function Join-NonBlankParts {
  param([string[]]$Parts)

  $kept = @()
  foreach ($part in $Parts) {
    if ($null -ne $part -and ([string]$part).Trim() -ne "") {
      $kept += ([string]$part).Trim()
    }
  }
  return ($kept -join "; ")
}

function ConvertTo-RegistrationDraftMarkdown {
  param([Parameter(Mandatory = $true)]$Summary)

  $m = @{
    Title = ConvertFrom-Utf8Hex "e8a1a8e6a0bce6a0bce5bc8fe8a784e58899e799bbe8aeb0e88d89e7a8bf"
    Status = ConvertFrom-Utf8Hex "e78ab6e68081"
    File = ConvertFrom-Utf8Hex "e69687e4bbb6"
    Count = ConvertFrom-Utf8Hex "e58099e98089e8a784e58899e695b0"
    StartRuleId = ConvertFrom-Utf8Hex "e8b5b7e5a78b2052756c65204944"
    Registry = ConvertFrom-Utf8Hex "e8a784e58899e799bbe8aeb0e8a1a8e58099e98089e8a18c"
    OutputRules = ConvertFrom-Utf8Hex "e8be93e587bae8a784e58899e8a1a5e58585e58099e98089"
    ChangeLog = ConvertFrom-Utf8Hex "e8a784e58899e58f98e69bb4e8aeb0e5bd95e58099e98089e8a18c"
    Issues = ConvertFrom-Utf8Hex "e997aee9a298e8a18c"
    Next = ConvertFrom-Utf8Hex "e4b88be4b880e6ada5"
    Blocked = ConvertFrom-Utf8Hex "e7a681e6ada2e8be93e587ba"
    None = ConvertFrom-Utf8Hex "e697a0"
  }

  $lines = [System.Collections.Generic.List[string]]::new()
  $lines.Add(("# {0}" -f $m.Title))
  $lines.Add("")
  $lines.Add(("- {0}: {1}" -f $m.Status, $Summary.status))
  $lines.Add(("- {0}: {1}" -f $m.File, $Summary.path))
  $lines.Add(("- {0}: {1}" -f $m.Count, $Summary.candidate_count))
  $lines.Add(("- {0}: {1}" -f $m.StartRuleId, $Summary.start_rule_id))
  $lines.Add(("- StartRuleIdSource: {0}" -f $Summary.start_rule_id_source))
  $lines.Add("")
  $lines.Add(("## {0}" -f $m.Next))
  $lines.Add("")
  $lines.Add($Summary.next_action)
  $lines.Add("")
  $lines.Add(("## {0}" -f $m.Registry))
  $lines.Add("")
  if ($Summary.registry_rows.Count -eq 0) {
    $lines.Add(("- {0}" -f $m.None))
  } else {
    foreach ($line in $Summary.registry_rows) {
      $lines.Add($line)
    }
  }
  $lines.Add("")
  $lines.Add(("## {0}" -f $m.OutputRules))
  $lines.Add("")
  if ($Summary.output_rule_rows.Count -eq 0) {
    $lines.Add(("- {0}" -f $m.None))
  } else {
    foreach ($line in $Summary.output_rule_rows) {
      $lines.Add($line)
    }
  }
  $lines.Add("")
  $lines.Add(("## {0}" -f $m.ChangeLog))
  $lines.Add("")
  if ($Summary.change_log_rows.Count -eq 0) {
    $lines.Add(("- {0}" -f $m.None))
  } else {
    foreach ($line in $Summary.change_log_rows) {
      $lines.Add($line)
    }
  }
  $lines.Add("")
  $lines.Add(("## {0}" -f $m.Issues))
  $lines.Add("")
  if ($Summary.issues.Count -eq 0) {
    $lines.Add(("- {0}" -f $m.None))
  } else {
    foreach ($issue in $Summary.issues) {
      $lines.Add(("- line {0}: {1} - {2}" -f $issue.line, $issue.issue, (ConvertTo-MarkdownSafe $issue.message)))
    }
  }
  $lines.Add("")
  $lines.Add(("## {0}" -f $m.Blocked))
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

$labels = @{
  OutputScope = ConvertFrom-Utf8Hex "e8be93e587bae68aa5e5918a2de8a1a8e6a0bce6a0bce5bc8f"
  ConfirmedRequirements = ConvertFrom-Utf8Hex "e5b7b2e7a1aee8aea4e79a84e8a1a8e6a0bce6a0bce5bc8fe8a681e6b182"
  Blank = ConvertFrom-Utf8Hex "e69caae5a1abe58699"
  Source = ConvertFrom-Utf8Hex "e69da5e6ba90"
  ApplyImpact = ConvertFrom-Utf8Hex "e799bbe8aeb0e5908ee58581e8aeb8e68c89e7a1aee8aea4e88c83e59bb4e5ba94e794a8e588b020776f726b626f6f6befbc9be5ba94e794a8e5898de4bb8de99c80e6a0b8e5afb920522d30303331"
  ChangeText = ConvertFrom-Utf8Hex "e799bbe8aeb0e8a1a8e6a0bce6a0bce5bc8fe8a681e6b182"
  ChangeSource = ConvertFrom-Utf8Hex "e69da5e6ba902043535620e5b7b2e7a1aee8aea420526571756972656d656e74436f6e6669726d6564"
  ChangeImpact = ConvertFrom-Utf8Hex "e58fafe68c89e7a1aee8aea4e88c83e59bb4e4bd9ce4b8bae8a1a8e6a0bce6a0bce5bc8fe8a784e58899efbc9be5ba94e794a820776f726b626f6f6b20e5898de4bb8de99c80e981b5e5ae8820522d30303331"
  Ready = ConvertFrom-Utf8Hex "e5b7b2e69c89e7a1aee8aea4e8a18cefbc8ce58fafe4babae5b7a5e5a48de588b6e58099e98089e8a18ce588b020524541444d45efbc9be5a48de588b6e5898de4bb8de99c80e6a0b8e5afb9e98082e794a8e88c83e59bb4e5928c2052756c65204944e38082"
  Fix = ConvertFrom-Utf8Hex "e4bfaee5a48de997aee9a298e8a18ce5908ee5868de799bbe8aeb0e38082"
  NeedsInput = ConvertFrom-Utf8Hex "e6b2a1e69c89e5b7b2e7a1aee8aea4e79a84e6a0bce5bc8fe8a681e6b182efbc9be99c80e8a681e5a1abe58699e585b7e4bd93e8a681e6b182e5b9b6e7a1aee8aea420526571756972656d656e74436f6e6669726d6564e38082"
  EmptyRequirement = ConvertFrom-Utf8Hex "e585b7e4bd93e8a681e6b182e4b8bae7a9ba"
  UnknownItem = ConvertFrom-Utf8Hex "e6a0bce5bc8fe9a1b9e79baee69caae79fa5"
  Note = ConvertFrom-Utf8Hex "e8a1a8e6a0bce6a0bce5bc8fe799bbe8aeb0e88d89e7a8bfe58faae8afbbefbc9be4b88de4bfaee694b920524541444d45efbc8ce4b88de5ba94e794a820776f726b626f6f6b20e6a0bce5bc8fe38082"
}

$displayNameByItem = @{
  workbook_format_rule = ConvertFrom-Utf8Hex "e5b7a5e4bd9ce7b0bfe6a0bce5bc8f"
  homepage_format_rule = ConvertFrom-Utf8Hex "e4b8bbe9a1b5e6a0bce5bc8f"
  raw_data_sheet_format_rule = ConvertFrom-Utf8Hex "e58e9fe5a78be695b0e68daee5b7a5e4bd9ce8a1a8e6a0bce5bc8f"
  processed_data_sheet_format_rule = ConvertFrom-Utf8Hex "e5a484e79086e5a5bde79a84e695b0e68daee5b7a5e4bd9ce8a1a8e6a0bce5bc8f"
  numeric_format_rule = ConvertFrom-Utf8Hex "e695b0e5ad97e6a0bce5bc8f"
  conditional_format_rule = ConvertFrom-Utf8Hex "e69da1e4bbb6e6a0bce5bc8f"
  readability_format_rule = ConvertFrom-Utf8Hex "e58fafe8afbbe680a7e8be85e58aa9e6a0bce5bc8f"
  print_export_format_rule = ConvertFrom-Utf8Hex "e68993e58db0e5afbce587bae6a0bce5bc8f"
  protection_trace_format_rule = ConvertFrom-Utf8Hex "e4bf9de68aa4e8bfbde6baafe6a0bce5bc8f"
}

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

$requiredHeaders = @($c.Level, $c.Sheet, $c.Item, $c.Requirement, "RequirementConfirmed")
if ($ChangeDate -notmatch "^\d{4}-\d{2}-\d{2}$") {
  throw "ChangeDate must use yyyy-MM-dd format."
}
if ($RulesReadmePath -eq "") {
  $RulesReadmePath = Join-Path (Join-Path $PSScriptRoot "..") "references\rules-readme.md"
}
$resolvedRulesReadmePath = if (Test-Path -LiteralPath $RulesReadmePath) {
  (Resolve-Path -LiteralPath $RulesReadmePath).Path
} else {
  $RulesReadmePath
}
$startRuleIdSource = "parameter"
if ($StartRuleId -eq "") {
  $StartRuleId = Get-NextRuleIdFromReadme -LiteralPath $RulesReadmePath
  $startRuleIdSource = "rules_readme"
}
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

$issues = [System.Collections.Generic.List[object]]::new()
$confirmed = [System.Collections.Generic.List[object]]::new()
$startNumber = ConvertFrom-RuleId -RuleId $StartRuleId
$currentNumber = $startNumber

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
  $isConfirmed = Test-RequirementConfirmed -Value $confirmation

  if (-not $isConfirmed) { continue }

  if ($item -eq "" -or ($validFormatItems -notcontains $item)) {
    $issues.Add([pscustomobject]@{
      line = $lineNumber
      issue = "unknown_format_item"
      format_item = $item
      message = $labels.UnknownItem
    })
    continue
  }

  if ($requirement -eq "") {
    $issues.Add([pscustomobject]@{
      line = $lineNumber
      issue = "confirmed_without_requirement"
      format_item = $item
      message = $labels.EmptyRequirement
    })
    continue
  }

  $ruleId = ConvertTo-RuleId -Number $currentNumber
  $currentNumber++
  $displayName = $displayNameByItem[$item]
  $scopeText = if ($scope -ne "") { $scope } else { $labels.Blank }
  $universalText = if ($universal -ne "") { $universal } else { $labels.Blank }
  $noteText = Join-NonBlankParts -Parts @(
    ("{0}: {1}" -f $c.Level, $level),
    ("{0}: {1}" -f $c.Sheet, $sheet),
    ("{0}: {1}" -f $c.Scope, $scopeText),
    ("{0}: {1}" -f $c.Universal, $universalText),
    ("{0}: {1}" -f $labels.Source, ("CSV line {0}" -f $lineNumber)),
    $note
  )
  $trigger = "{0}; {1}={2}; {3}={4}" -f $labels.ConfirmedRequirements, $c.Sheet, $sheet, $c.Item, $item
  $process = "{0}; {1}: {2}; {3}: {4}" -f $requirement, $c.Scope, $scopeText, $c.Universal, $universalText

  $registryLine = "| {0} | confirmed | {1} | {2} | {3} | {4} | {5} |" -f `
    $ruleId,
    $labels.OutputScope,
    $trigger,
    $process,
    $labels.ApplyImpact,
    $noteText
  $outputRuleLine = "| {0} | {1} | confirmed | {2} | {3} |" -f `
    $displayName,
    $item,
    $requirement,
    $labels.ApplyImpact
  $changeLogLine = "| {0} | create | {1} | {2}: {3} | {4} | {5} |" -f `
    $ChangeDate,
    $ruleId,
    $labels.ChangeText,
    $requirement,
    $labels.ChangeSource,
    $labels.ChangeImpact

  $confirmed.Add([pscustomobject]@{
    line = $lineNumber
    rule_id = $ruleId
    format_item = $item
    display_name = $displayName
    sheet = $sheet
    requirement = $requirement
    scope = $scope
    universal_rule = $universal
    note = $note
    registry_row = $registryLine
    output_rule_row = $outputRuleLine
    change_log_row = $changeLogLine
  })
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
  rules_readme_path = $resolvedRulesReadmePath
  start_rule_id = $StartRuleId
  start_rule_id_source = $startRuleIdSource
  change_date = $ChangeDate
  candidate_count = $confirmed.Count
  candidates = @($confirmed)
  registry_rows = @($confirmed | ForEach-Object { $_.registry_row })
  output_rule_rows = @($confirmed | ForEach-Object { $_.output_rule_row })
  change_log_rows = @($confirmed | ForEach-Object { $_.change_log_row })
  issues = @($issues)
  blocked_outputs = @(
    "readme_auto_edit",
    "workbook_formatting",
    "final_report_formatting"
  )
  next_action = if ($status -eq "ready_to_register") {
    $labels.Ready
  } elseif ($status -eq "needs_fix") {
    $labels.Fix
  } else {
    $labels.NeedsInput
  }
  boundary = "read-only registration draft; does not edit README; does not apply workbook formatting; verify Rule ID and R-0031 before README registration"
  note = $labels.Note
}

if ($OutputFormat -eq "markdown") {
  ConvertTo-RegistrationDraftMarkdown -Summary $summary
} else {
  $summary | ConvertTo-Json -Depth 10
}
