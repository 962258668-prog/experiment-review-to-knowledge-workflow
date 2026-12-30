param(
  [string]$Path = "",

  [ValidateSet("json", "markdown")]
  [string]$OutputFormat = "json",

  [int]$RecentChanges = 8
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

if ($Path -eq "") {
  $Path = Join-Path (Join-Path $PSScriptRoot "..") "references\rules-readme.md"
}
$resolvedPath = (Resolve-Path -LiteralPath $Path).Path
$text = [System.IO.File]::ReadAllText($resolvedPath, [System.Text.Encoding]::UTF8)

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

function Split-MarkdownTableLine {
  param([Parameter(Mandatory = $true)][string]$Line)

  $trimmed = $Line.Trim()
  if (-not $trimmed.StartsWith("|")) { return @() }
  if ($trimmed.EndsWith("|")) {
    $trimmed = $trimmed.Substring(1, $trimmed.Length - 2)
  } else {
    $trimmed = $trimmed.Substring(1)
  }
  return @($trimmed.Split("|") | ForEach-Object { $_.Trim() })
}

function Get-SectionText {
  param(
    [Parameter(Mandatory = $true)][string]$Text,
    [Parameter(Mandatory = $true)][string]$Heading
  )

  $escaped = [regex]::Escape($Heading)
  $match = [regex]::Match($Text, "(?ms)^## $escaped\s*\r?\n(?<body>.*?)(?=^## |\z)")
  if ($match.Success) { return $match.Groups["body"].Value }
  return ""
}

function ConvertTo-MarkdownSafe {
  param([object]$Value)

  if ($null -eq $Value) { return "" }
  return ([string]$Value).Replace("|", "\|").Replace("`r", " ").Replace("`n", " ")
}

$h = @{
  RuleRegistry = ConvertFrom-Utf8Hex "e8a784e58899e799bbe8aeb0e8a1a8"
  ChangeLog = ConvertFrom-Utf8Hex "e8a784e58899e58f98e69bb4e8aeb0e5bd95"
  Unresolved = ConvertFrom-Utf8Hex "e69caae8a7a3e586b3e997aee9a298e4b88ee8a784e58899e586b2e7aa81"
  KeyQuestions = ConvertFrom-Utf8Hex "e5be85e794a8e688b7e8a1a5e58585e79a84e585b3e994aee997aee9a298"
}

$ruleSection = Get-SectionText -Text $text -Heading $h.RuleRegistry
$changeSection = Get-SectionText -Text $text -Heading $h.ChangeLog
$unresolvedSection = Get-SectionText -Text $text -Heading $h.Unresolved
$questionsSection = Get-SectionText -Text $text -Heading $h.KeyQuestions

$rules = [System.Collections.Generic.List[object]]::new()
foreach ($line in ($ruleSection -split "\r?\n")) {
  if ($line -notmatch "^\|\s*R-\d{4}\s*\|") { continue }
  $cells = Split-MarkdownTableLine -Line $line
  if ($cells.Count -lt 7) { continue }
  $rules.Add([pscustomobject]@{
    id = $cells[0]
    status = $cells[1]
    scope = $cells[2]
    trigger = $cells[3]
    output = $cells[5]
    note = $cells[6]
  })
}

$unresolved = [System.Collections.Generic.List[object]]::new()
foreach ($line in ($unresolvedSection -split "\r?\n")) {
  if ($line -notmatch "^\|\s*Q-\d{4}\s*\|") { continue }
  $cells = Split-MarkdownTableLine -Line $line
  if ($cells.Count -lt 5) { continue }
  $unresolved.Add([pscustomobject]@{
    id = $cells[0]
    type = $cells[1]
    linked_rule = $cells[2]
    description = $cells[3]
    current_action = $cells[4]
  })
}

$changes = [System.Collections.Generic.List[object]]::new()
$changeIndex = 0
foreach ($line in ($changeSection -split "\r?\n")) {
  if ($line -notmatch "^\|\s*\d{4}-\d{2}-\d{2}\s*\|") { continue }
  $cells = Split-MarkdownTableLine -Line $line
  if ($cells.Count -lt 6) { continue }
  $changes.Add([pscustomobject]@{
    change_index = $changeIndex
    date = $cells[0]
    type = $cells[1]
    rule_id = $cells[2]
    change = $cells[3]
    source = $cells[4]
    impact = $cells[5]
  })
  $changeIndex++
}

$keyQuestions = [System.Collections.Generic.List[string]]::new()
foreach ($line in ($questionsSection -split "\r?\n")) {
  if ($line -match "^\s*\d+\.\s+(?<question>.+?)\s*$") {
    $keyQuestions.Add($matches.question)
  }
}

$ruleNumbers = @($rules | ForEach-Object { [int]($_.id.Substring(2)) })
$latestRuleNumber = if ($ruleNumbers.Count -gt 0) { ($ruleNumbers | Measure-Object -Maximum).Maximum } else { 0 }
$latestRuleNumber = [int]$latestRuleNumber
$nextRuleId = "R-{0:D4}" -f ([int]($latestRuleNumber + 1))
$statusCounts = [ordered]@{}
foreach ($rule in $rules) {
  if (-not $statusCounts.Contains($rule.status)) {
    $statusCounts[$rule.status] = 0
  }
  $statusCounts[$rule.status] = [int]$statusCounts[$rule.status] + 1
}
$scopeCounts = [ordered]@{}
foreach ($rule in $rules) {
  if (-not $scopeCounts.Contains($rule.scope)) {
    $scopeCounts[$rule.scope] = 0
  }
  $scopeCounts[$rule.scope] = [int]$scopeCounts[$rule.scope] + 1
}

$recent = @()
if ($changes.Count -gt 0) {
  $sortedChanges = @($changes | Sort-Object -Property @{ Expression = { $_.date }; Descending = $true }, @{ Expression = { $_.change_index }; Descending = $true })
  $limit = [Math]::Min($RecentChanges, $sortedChanges.Count)
  for ($i = 0; $i -lt $limit; $i++) {
    $recent += $sortedChanges[$i]
  }
}

$summary = [pscustomobject]@{
  status = "ok"
  path = $resolvedPath
  rule_count = $rules.Count
  latest_rule_id = ("R-{0:D4}" -f ([int]$latestRuleNumber))
  next_rule_id = $nextRuleId
  status_counts = $statusCounts
  scope_counts = $scopeCounts
  unresolved_count = $unresolved.Count
  unresolved_questions = @($unresolved)
  key_question_count = $keyQuestions.Count
  key_questions = @($keyQuestions)
  recent_change_count = $recent.Count
  recent_change_selection = "latest_dates_then_change_log_order"
  recent_changes = @($recent)
  blocked_outputs = @(
    "rule_creation",
    "rule_revision",
    "rule_deprecation",
    "data_processing",
    "workbook_formatting"
  )
  note = "Read-only summary. This script does not create, revise, deprecate, or apply rules."
}

function ConvertTo-RulesSummaryMarkdown {
  param([Parameter(Mandatory = $true)]$Summary)

  $m = @{
    Title = ConvertFrom-Utf8Hex "e8a784e58899e5ba93e69198e8a681"
    Rules = ConvertFrom-Utf8Hex "e8a784e58899"
    Latest = ConvertFrom-Utf8Hex "e69c80e696b0e8a784e58899"
    Next = ConvertFrom-Utf8Hex "e4b88be4b880e4b8aa2052756c65204944"
    StatusCounts = ConvertFrom-Utf8Hex "e78ab6e68081e7bb9fe8aea1"
    ScopeCounts = ConvertFrom-Utf8Hex "e88c83e59bb4e7bb9fe8aea1"
    Unresolved = ConvertFrom-Utf8Hex "e69caae8a7a3e586b3e997aee9a298"
    KeyQuestions = ConvertFrom-Utf8Hex "e5be85e8a1a5e58585e79a84e585b3e994aee997aee9a298"
    Recent = ConvertFrom-Utf8Hex "e69c80e8bf91e58f98e69bb4"
    None = ConvertFrom-Utf8Hex "e697a0"
    Id = ConvertFrom-Utf8Hex "e7bc96e58fb7"
    Type = ConvertFrom-Utf8Hex "e7b1bbe59e8b"
    Linked = ConvertFrom-Utf8Hex "e585b3e88194e8a784e58899"
    Description = ConvertFrom-Utf8Hex "e68f8fe8bfb0"
    Date = ConvertFrom-Utf8Hex "e697a5e69c9f"
    Change = ConvertFrom-Utf8Hex "e58f98e69bb4"
  }

  $lines = [System.Collections.Generic.List[string]]::new()
  $lines.Add(("# {0}" -f $m.Title))
  $lines.Add("")
  $lines.Add(("- {0}: {1}" -f $m.Rules, $Summary.rule_count))
  $lines.Add(("- {0}: {1}" -f $m.Latest, $Summary.latest_rule_id))
  $lines.Add(("- {0}: {1}" -f $m.Next, $Summary.next_rule_id))
  $lines.Add(("- {0}: {1}" -f $m.Unresolved, $Summary.unresolved_count))
  $lines.Add("")
  $lines.Add(("## {0}" -f $m.StatusCounts))
  foreach ($key in $Summary.status_counts.Keys) {
    $lines.Add(("- {0}: {1}" -f $key, $Summary.status_counts[$key]))
  }
  $lines.Add("")
  $lines.Add(("## {0}" -f $m.ScopeCounts))
  foreach ($key in $Summary.scope_counts.Keys) {
    $lines.Add(("- {0}: {1}" -f $key, $Summary.scope_counts[$key]))
  }
  $lines.Add("")
  $lines.Add(("## {0}" -f $m.Unresolved))
  if ($Summary.unresolved_questions.Count -eq 0) {
    $lines.Add(("- {0}" -f $m.None))
  } else {
    $lines.Add(("| {0} | {1} | {2} | {3} |" -f $m.Id, $m.Type, $m.Linked, $m.Description))
    $lines.Add("| --- | --- | --- | --- |")
    foreach ($item in $Summary.unresolved_questions) {
      $lines.Add(("| {0} | {1} | {2} | {3} |" -f `
        (ConvertTo-MarkdownSafe $item.id),
        (ConvertTo-MarkdownSafe $item.type),
        (ConvertTo-MarkdownSafe $item.linked_rule),
        (ConvertTo-MarkdownSafe $item.description)))
    }
  }
  $lines.Add("")
  $lines.Add(("## {0}" -f $m.KeyQuestions))
  if ($Summary.key_questions.Count -eq 0) {
    $lines.Add(("- {0}" -f $m.None))
  } else {
    foreach ($question in $Summary.key_questions) {
      $lines.Add(("- {0}" -f (ConvertTo-MarkdownSafe $question)))
    }
  }
  $lines.Add("")
  $lines.Add(("## {0}" -f $m.Recent))
  if ($Summary.recent_changes.Count -eq 0) {
    $lines.Add(("- {0}" -f $m.None))
  } else {
    $lines.Add(("| {0} | {1} | {2} |" -f $m.Date, $m.Id, $m.Change))
    $lines.Add("| --- | --- | --- |")
    foreach ($change in $Summary.recent_changes) {
      $lines.Add(("| {0} | {1} | {2} |" -f `
        (ConvertTo-MarkdownSafe $change.date),
        (ConvertTo-MarkdownSafe $change.rule_id),
        (ConvertTo-MarkdownSafe $change.change)))
    }
  }

  return ($lines -join "`r`n")
}

if ($OutputFormat -eq "markdown") {
  ConvertTo-RulesSummaryMarkdown -Summary $summary
} else {
  $summary | ConvertTo-Json -Depth 10
}
