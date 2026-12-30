param(
  [string]$SkillRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")).Path
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$checks = New-Object System.Collections.Generic.List[object]
$utf8 = [System.Text.Encoding]::UTF8

function Add-Check {
  param(
    [Parameter(Mandatory = $true)][string]$Name,
    [Parameter(Mandatory = $true)][bool]$Passed,
    [string]$Detail = ""
  )

  $script:checks.Add([pscustomobject]@{
    name = $Name
    passed = $Passed
    detail = $Detail
  })
}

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

function Test-ByteSequence {
  param(
    [Parameter(Mandatory = $true)][byte[]]$Bytes,
    [Parameter(Mandatory = $true)][byte[]]$Pattern
  )

  if ($Pattern.Length -eq 0) { return $true }
  if ($Bytes.Length -lt $Pattern.Length) { return $false }

  for ($i = 0; $i -le ($Bytes.Length - $Pattern.Length); $i++) {
    $matched = $true
    for ($j = 0; $j -lt $Pattern.Length; $j++) {
      if ($Bytes[$i + $j] -ne $Pattern[$j]) {
        $matched = $false
        break
      }
    }
    if ($matched) { return $true }
  }
  return $false
}

function Test-ContainsUtf8Hex {
  param(
    [Parameter(Mandatory = $true)][byte[]]$Bytes,
    [Parameter(Mandatory = $true)][string]$Hex
  )

  $pattern = ConvertFrom-HexString -Hex $Hex
  return Test-ByteSequence -Bytes $Bytes -Pattern $pattern
}

function Test-ContainsAscii {
  param(
    [Parameter(Mandatory = $true)][byte[]]$Bytes,
    [Parameter(Mandatory = $true)][string]$Needle
  )

  $pattern = $script:utf8.GetBytes($Needle)
  return Test-ByteSequence -Bytes $Bytes -Pattern $pattern
}

function Find-MissingUtf8Hex {
  param(
    [Parameter(Mandatory = $true)][byte[]]$Bytes,
    [Parameter(Mandatory = $true)]$Needles
  )

  $missing = @()
  foreach ($needle in $Needles) {
    if (-not (Test-ContainsUtf8Hex -Bytes $Bytes -Hex $needle.hex)) {
      $missing += $needle.label
    }
  }
  return $missing
}

function Find-MissingAscii {
  param(
    [Parameter(Mandatory = $true)][byte[]]$Bytes,
    [Parameter(Mandatory = $true)][string[]]$Needles
  )

  $missing = @()
  foreach ($needle in $Needles) {
    if (-not (Test-ContainsAscii -Bytes $Bytes -Needle $needle)) {
      $missing += $needle
    }
  }
  return $missing
}

function ConvertTo-TextFromHex {
  param([Parameter(Mandatory = $true)][string]$Hex)
  return $script:utf8.GetString((ConvertFrom-HexString -Hex $Hex))
}

function Get-MarkdownSection {
  param(
    [Parameter(Mandatory = $true)][string]$Text,
    [Parameter(Mandatory = $true)][string]$Heading
  )

  $escaped = [regex]::Escape($Heading)
  $match = [regex]::Match($Text, "(?ms)^$escaped\s*\r?\n(?<body>.*?)(?=^## |\z)")
  if ($match.Success) { return $match.Groups["body"].Value }
  return ""
}

$readmePath = Join-Path $SkillRoot "references\rules-readme.md"
$skillPath = Join-Path $SkillRoot "SKILL.md"
$openaiYamlPath = Join-Path $SkillRoot "agents\openai.yaml"
$templatePath = Join-Path $SkillRoot "assets\experiment-record-template.xlsx"
$designPdfPath = Join-Path $SkillRoot "assets\experimental-design-principles-and-methods.pdf"
$readerCsvInspectorPath = Join-Path $SkillRoot "scripts\inspect_reader_csv.ps1"
$designMappingTemplatePath = Join-Path $SkillRoot "scripts\new_design_mapping_template.ps1"
$tableFormatTemplatePath = Join-Path $SkillRoot "scripts\new_table_format_requirements_template.ps1"
$tableFormatValidatorPath = Join-Path $SkillRoot "scripts\validate_table_format_requirements.ps1"
$tableFormatRegistrationDraftPath = Join-Path $SkillRoot "scripts\new_table_format_rule_registration_draft.ps1"
$rulesSummaryPath = Join-Path $SkillRoot "scripts\summarize_rules_readme.ps1"
$recordDraftScriptPath = Join-Path $SkillRoot "scripts\new_reader_csv_experiment_record_draft.ps1"
$recordWorkbookValidatorPath = Join-Path $SkillRoot "scripts\validate_experiment_record_workbook.ps1"
$skillGeneratedPath = Join-Path $SkillRoot "generated"

Add-Check -Name "rules-readme exists" -Passed (Test-Path -LiteralPath $readmePath) -Detail $readmePath
Add-Check -Name "SKILL.md exists" -Passed (Test-Path -LiteralPath $skillPath) -Detail $skillPath
Add-Check -Name "agents openai.yaml exists" -Passed (Test-Path -LiteralPath $openaiYamlPath) -Detail $openaiYamlPath
Add-Check -Name "experiment template asset exists" -Passed (Test-Path -LiteralPath $templatePath) -Detail $templatePath
Add-Check -Name "experimental design PDF asset exists" -Passed (Test-Path -LiteralPath $designPdfPath) -Detail $designPdfPath
Add-Check -Name "reader CSV inspector script exists" -Passed (Test-Path -LiteralPath $readerCsvInspectorPath) -Detail $readerCsvInspectorPath
Add-Check -Name "design mapping template script exists" -Passed (Test-Path -LiteralPath $designMappingTemplatePath) -Detail $designMappingTemplatePath
Add-Check -Name "table format requirements template script exists" -Passed (Test-Path -LiteralPath $tableFormatTemplatePath) -Detail $tableFormatTemplatePath
Add-Check -Name "table format requirements validator script exists" -Passed (Test-Path -LiteralPath $tableFormatValidatorPath) -Detail $tableFormatValidatorPath
Add-Check -Name "table format registration draft script exists" -Passed (Test-Path -LiteralPath $tableFormatRegistrationDraftPath) -Detail $tableFormatRegistrationDraftPath
Add-Check -Name "rules summary script exists" -Passed (Test-Path -LiteralPath $rulesSummaryPath) -Detail $rulesSummaryPath
Add-Check -Name "reader CSV draft record script exists" -Passed (Test-Path -LiteralPath $recordDraftScriptPath) -Detail $recordDraftScriptPath
Add-Check -Name "experiment record workbook validator exists" -Passed (Test-Path -LiteralPath $recordWorkbookValidatorPath) -Detail $recordWorkbookValidatorPath
Add-Check -Name "generated outputs are not kept in skill root" -Passed (-not (Test-Path -LiteralPath $skillGeneratedPath)) -Detail $skillGeneratedPath

if (-not (Test-Path -LiteralPath $readmePath) -or -not (Test-Path -LiteralPath $skillPath)) {
  $checks | Format-Table -AutoSize
  exit 1
}

$scriptEncodingIssues = @()
$scriptsDir = Join-Path $SkillRoot "scripts"
if (Test-Path -LiteralPath $scriptsDir) {
  foreach ($scriptFile in Get-ChildItem -LiteralPath $scriptsDir -Filter "*.ps1") {
    $scriptFileBytes = [System.IO.File]::ReadAllBytes($scriptFile.FullName)
    $hasUtf8Bom = $scriptFileBytes.Length -ge 3 -and $scriptFileBytes[0] -eq 0xEF -and $scriptFileBytes[1] -eq 0xBB -and $scriptFileBytes[2] -eq 0xBF
    $hasNonAscii = $false
    foreach ($scriptByte in $scriptFileBytes) {
      if ($scriptByte -gt 0x7F) {
        $hasNonAscii = $true
        break
      }
    }
    if ($hasNonAscii -and -not $hasUtf8Bom) {
      $scriptEncodingIssues += $scriptFile.Name
    }
  }
}
Add-Check -Name "PowerShell scripts with non-ASCII bytes use UTF-8 BOM" -Passed ($scriptEncodingIssues.Count -eq 0) -Detail (($scriptEncodingIssues -join "; "))

$readmeBytes = [System.IO.File]::ReadAllBytes($readmePath)
$skillBytes = [System.IO.File]::ReadAllBytes($skillPath)
$openaiYamlBytes = if (Test-Path -LiteralPath $openaiYamlPath) { [System.IO.File]::ReadAllBytes($openaiYamlPath) } else { [byte[]]::new(0) }
$readerCsvInspectorBytes = if (Test-Path -LiteralPath $readerCsvInspectorPath) { [System.IO.File]::ReadAllBytes($readerCsvInspectorPath) } else { [byte[]]::new(0) }
$designMappingTemplateBytes = if (Test-Path -LiteralPath $designMappingTemplatePath) { [System.IO.File]::ReadAllBytes($designMappingTemplatePath) } else { [byte[]]::new(0) }
$tableFormatTemplateBytes = if (Test-Path -LiteralPath $tableFormatTemplatePath) { [System.IO.File]::ReadAllBytes($tableFormatTemplatePath) } else { [byte[]]::new(0) }
$tableFormatValidatorBytes = if (Test-Path -LiteralPath $tableFormatValidatorPath) { [System.IO.File]::ReadAllBytes($tableFormatValidatorPath) } else { [byte[]]::new(0) }
$tableFormatRegistrationDraftBytes = if (Test-Path -LiteralPath $tableFormatRegistrationDraftPath) { [System.IO.File]::ReadAllBytes($tableFormatRegistrationDraftPath) } else { [byte[]]::new(0) }
$rulesSummaryBytes = if (Test-Path -LiteralPath $rulesSummaryPath) { [System.IO.File]::ReadAllBytes($rulesSummaryPath) } else { [byte[]]::new(0) }
$recordDraftScriptBytes = if (Test-Path -LiteralPath $recordDraftScriptPath) { [System.IO.File]::ReadAllBytes($recordDraftScriptPath) } else { [byte[]]::new(0) }
$recordWorkbookValidatorBytes = if (Test-Path -LiteralPath $recordWorkbookValidatorPath) { [System.IO.File]::ReadAllBytes($recordWorkbookValidatorPath) } else { [byte[]]::new(0) }
$readmeText = $utf8.GetString($readmeBytes)
$skillText = $utf8.GetString($skillBytes)

$skillFrontmatterMatch = [regex]::Match($skillText, "^---\r?\n(?<front>.*?)\r?\n---", "Singleline")
$skillFrontmatter = if ($skillFrontmatterMatch.Success) { $skillFrontmatterMatch.Groups["front"].Value } else { "" }
$skillNameMatch = [regex]::Match($skillFrontmatter, "(?m)^name:\s*(?<name>[a-z0-9-]+)\s*$")
$skillDescriptionMatch = [regex]::Match($skillFrontmatter, "(?m)^description:\s*(?<description>.+?)\s*$")
$skillName = if ($skillNameMatch.Success) { $skillNameMatch.Groups["name"].Value.Trim() } else { "" }
$skillDescription = if ($skillDescriptionMatch.Success) { $skillDescriptionMatch.Groups["description"].Value.Trim() } else { "" }
$frontmatterUnexpectedKeys = @()
if ($skillFrontmatter -ne "") {
  $frontmatterKeys = @([regex]::Matches($skillFrontmatter, "(?m)^([A-Za-z0-9_-]+):") | ForEach-Object { $_.Groups[1].Value })
  foreach ($key in $frontmatterKeys) {
    if (@("name", "description", "license", "allowed-tools", "metadata") -notcontains $key) {
      $frontmatterUnexpectedKeys += $key
    }
  }
}
Add-Check -Name "SKILL frontmatter quick-validate equivalent" -Passed (
  $skillFrontmatterMatch.Success -and
  $skillName -eq "ivd-qdot-lfia-data" -and
  [regex]::IsMatch($skillName, "^[a-z0-9-]+$") -and
  -not $skillName.StartsWith("-") -and
  -not $skillName.EndsWith("-") -and
  ($skillName -notmatch "--") -and
  $skillName.Length -le 64 -and
  $skillDescription.Length -gt 0 -and
  $skillDescription.Length -le 1024 -and
  ($skillDescription -notmatch "[<>]") -and
  $frontmatterUnexpectedKeys.Count -eq 0
) -Detail ("name={0}; description_length={1}; unexpected_keys={2}" -f $skillName, $skillDescription.Length, ($frontmatterUnexpectedKeys -join ","))

$requiredReadmeSections = @(
  @{ label = "target"; hex = "232320e79baee6a087" },
  @{ label = "scope"; hex = "232320e98082e794a8e88c83e59bb4" },
  @{ label = "principles"; hex = "232320e680bbe4bd93e58e9fe58899" },
  @{ label = "rule status"; hex = "232320e8a784e58899e78ab6e68081" },
  @{ label = "numbering"; hex = "232320e7bc96e58fb7e8a784e88c83" },
  @{ label = "rule update workflow"; hex = "232320e8a784e58899e69bb4e696b0e6b581e7a88b" },
  @{ label = "terminology aliases"; hex = "232320e69cafe8afade4b88ee588abe5908d" },
  @{ label = "pre-processing checklist"; hex = "232320e695b0e68daee5a484e79086e5898de7bdaee6a380e69fa5e6b885e58d95" },
  @{ label = "script boundary index"; hex = "232320e58fafe689a7e8a18ce8849ae69cace4b88ee98082e794a8e8beb9e7958c" },
  @{ label = "coverage status overview"; hex = "232320e5bd93e5898de8a784e58899e8a686e79b96e78ab6e68081e680bbe8a788" },
  @{ label = "automation boundaries"; hex = "232320e887aae58aa8e58c96e6b581e7a88be8beb9e7958c" },
  @{ label = "rule registry"; hex = "232320e8a784e58899e799bbe8aeb0e8a1a8" },
  @{ label = "raw recognition rules"; hex = "232320e58e9fe5a78be695b0e68daee8af86e588abe8a784e58899" },
  @{ label = "experiment record field rules"; hex = "232320e5ae9ee9aa8ce8aeb0e5bd95e5ad97e6aeb5e8a784e58899" },
  @{ label = "experiment record Excel template rules"; hex = "232320e5ae9ee9aa8ce8aeb0e5bd9520457863656c20e6a8a1e69dbfe8a784e58899" },
  @{ label = "processing rules"; hex = "232320e695b0e68daee5a484e79086e8a784e58899" },
  @{ label = "qc rules"; hex = "232320e8b4a8e68ea7e8a784e58899" },
  @{ label = "output rules"; hex = "232320e8be93e587bae8a784e58899" },
  @{ label = "change log"; hex = "232320e8a784e58899e58f98e69bb4e8aeb0e5bd95" },
  @{ label = "unresolved questions"; hex = "232320e69caae8a7a3e586b3e997aee9a298e4b88ee8a784e58899e586b2e7aa81" }
)
$missingSections = @(Find-MissingUtf8Hex -Bytes $readmeBytes -Needles $requiredReadmeSections)
Add-Check -Name "required README sections" -Passed ($missingSections.Count -eq 0) -Detail (($missingSections -join "; "))

$requiredExperimentRulesAscii = @(
  "R-0007",
  "R-0008",
  "R-0009",
  "R-0010",
  "R-0011",
  "R-0012",
  "R-0013",
  "R-0014",
  "R-0015",
  "R-0016",
  "R-0017",
  "R-0018",
  "R-0019",
  "R-0020",
  "R-0021",
  "R-0022",
  "R-0023",
  "R-0024",
  "R-0025",
  "R-0026",
  "R-0027",
  "R-0028",
  "R-0029",
  "R-0030",
  "R-0031",
  "EDQ-001",
  "EDQ-006",
  "EDQ-007",
  "EDR-005",
  "coverage-status-overview",
  "assets/experimental-design-principles-and-methods.pdf",
  "NO",
  "T/C",
  "Data",
  "GB18030",
  "20260609110536.csv",
  "experiment_record_20260609110536_review_draft.xlsx",
  "table_beautification_format_rule",
  "table-beautification-capture-checklist",
  "ready_to_register",
  "workbook_format_rule",
  "processed_data_sheet_format_rule",
  "numeric_format_rule",
  "conditional_format_rule",
  "readability_format_rule",
  "Q-0008",
  "script-inspect-reader-csv",
  "script-boundary-index",
  "script-new-table-format-requirements-template",
  "script-validate-table-format-requirements",
  "script-new-table-format-rule-registration-draft",
  "script-summarize-rules-readme",
  "-RulesReadmePath",
  "-ChangeDate",
  "readability_format_rule",
  "follow_up_sequence",
  "scripts/inspect_reader_csv.ps1",
  "scripts/new_design_mapping_template.ps1",
  "scripts/new_table_format_requirements_template.ps1",
  "scripts/validate_table_format_requirements.ps1",
  "scripts/new_table_format_rule_registration_draft.ps1",
  "scripts/summarize_rules_readme.ps1",
  "scripts/new_reader_csv_experiment_record_draft.ps1",
  "scripts/validate_experiment_record_workbook.ps1",
  "SourceCsvPath",
  "raw_data_comparison",
  "scripts/extract_xlsx_text.ps1",
  "scripts/validate_rules_readme.ps1",
  "recognition-summary-template",
  "-OutputFormat markdown",
  "recognition_only",
  "signal_position",
  "-SignalPosition",
  "-NoSignalPosition",
  "-BackgroundPosition",
  "background",
  "work/generated",
  "NO ->",
  "within_concentration",
  "case-20260609110536-no-mapping",
  "sheet1",
  "sheet2",
  "sheet3",
  "200"
)
$missingExperimentRulesAscii = @(Find-MissingAscii -Bytes $readmeBytes -Needles $requiredExperimentRulesAscii)
$requiredExperimentRulesUtf8 = @(
  @{ label = "fully electronic record"; hex = "e5ae8ce585a8e794b5e5ad90e78988e5ae9ee9aa8ce8aeb0e5bd95" },
  @{ label = "three elements"; hex = "e5ae9ee9aa8ce8aebee8aea1e4b889e8a681e7b4a0" },
  @{ label = "six principles"; hex = "e5ae9ee9aa8ce8aebee8aea1e585ade58e9fe58899" },
  @{ label = "randomization"; hex = "e99a8fe69cbae58e9fe58899" },
  @{ label = "control"; hex = "e5afb9e785a7e58e9fe58899" },
  @{ label = "repeat"; hex = "e9878de5a48de58e9fe58899" },
  @{ label = "balance"; hex = "e5b9b3e8a1a1e58e9fe58899" },
  @{ label = "economy"; hex = "e7bb8fe6b58ee58e9fe58899" },
  @{ label = "flexibility"; hex = "e5bcb9e680a7e58e9fe58899" },
  @{ label = "raw-design order checklist"; hex = "e58e9fe5a78be695b0e68daee4b88ee5ae9ee9aa8ce8aebee8aea1e9a1bae5ba8fe58cb9e9858de6a380e69fa5e6b885e58d95" },
  @{ label = "CSV row number warning"; hex = "43535620e8a18ce58fb7" },
  @{ label = "raw recognition summary template"; hex = "e58e9fe5a78be695b0e68daee8af86e588abe69198e8a681e6a8a1e69dbf" },
  @{ label = "reader CSV follow-up sequence"; hex = "e8afbbe695b0e4bbaa2043535620e8af86e588abe5908ee79a84e6a087e58786e8bfbde997aee9a1bae5ba8f" },
  @{ label = "output intent confirmation"; hex = "e8be93e587bae6848fe59bbee7a1aee8aea4" },
  @{ label = "home sheet"; hex = "e4b8bbe9a1b5" },
  @{ label = "raw data sheet"; hex = "e58e9fe5a78be695b0e68dae" },
  @{ label = "processed data sheet"; hex = "e5a484e79086e5a5bde79a84e695b0e68dae" },
  @{ label = "background value"; hex = "e8838ce699afe580bc" },
  @{ label = "position signal value"; hex = "e4bd8de7bdaee58589e4bfa1e58fb7e580bc" },
  @{ label = "terminology aliases text"; hex = "e69cafe8afade4b88ee588abe5908d" },
  @{ label = "experiment condition"; hex = "e5ae9ee9aa8ce69da1e4bbb6" },
  @{ label = "direct T C TC extraction"; hex = "54e380814320e5928c20542f4320e79bb4e68ea5e58f96e794a8e4bbaae599a8e5b7b2e7bb8fe58699e6988ee79a84e695b0e68daeefbc8ce4b88de9a29de5a496e5a484e79086" },
  @{ label = "position raw light signal value"; hex = "e5b3b0e59bbee4bd8de7bdaee58e9fe5a78be58589e4bfa1e58fb7e580bc" },
  @{ label = "position 200 signal value"; hex = "e4bd8de7bdae323030e4bfa1e58fb7e580bc" },
  @{ label = "current sample NO mapping"; hex = "e5bd93e5898de6a0b7e4be8befbc9a32303236303630393131303533362e63737620e79a84204e4f20e69da1e4bbb6e698a0e5b084" },
  @{ label = "low high concentration"; hex = "e4bd8ee580bce38081e9ab98e580bc" },
  @{ label = "process control experiment"; hex = "e5b7a5e889ba31e4b8bae5afb9e785a7e7bb84efbc8ce5b7a5e889ba32e5928ce5b7a5e889ba33e4b8bae5ae9ee9aa8ce7bb84" },
  @{ label = "four analysis data fields"; hex = "e59b9be7b1bbe58886e69e90e695b0e68dae" },
  @{ label = "T C TC and position 200 signal"; hex = "54e3808143e38081542f4320e5928ce4bd8de7bdae323030e4bfa1e58fb7e580bc" }
)
$missingExperimentRulesUtf8 = @(Find-MissingUtf8Hex -Bytes $readmeBytes -Needles $requiredExperimentRulesUtf8)
$missingExperimentRules = @($missingExperimentRulesAscii + $missingExperimentRulesUtf8)
Add-Check -Name "confirmed core rules present" -Passed ($missingExperimentRules.Count -eq 0) -Detail (($missingExperimentRules -join "; "))

$requiredSkillText = @(
  "Electronic Excel experiment-record",
  "references/rules-readme.md",
  "assets/experiment-record-template.xlsx",
  "fully electronic experiment records",
  "structured-vs-simple test judgment",
  "three elements",
  "six principles",
  "section 7-9 rules",
  "Data",
  "position signal extraction",
  "Working With Reader CSV Files",
  "scripts/inspect_reader_csv.ps1",
  "-SignalPosition",
  "scripts/new_reader_csv_experiment_record_draft.ps1",
  "scripts/validate_experiment_record_workbook.ps1",
  "-OutputFormat markdown",
  "processing_gate",
  "recognition_only",
  "experiment-design card order",
  "NO",
  "Data",
  "first signal value",
  "Creating Design Mapping Templates",
  "new_design_mapping_template.ps1",
  "NoMin",
  "NoMax",
  "Creating Draft Experiment Records",
  "validate_experiment_record_workbook.ps1",
  "ExpectedProcessedHeader",
  "SourceCsvPath",
  "raw_data_comparison",
  "DesignMappingPreset",
  "DesignMappingPath",
  "MappingConfirmed",
  "work/generated",
  "table-formatting rules",
  "table_beautification_format_rule",
  "Working With Output Formatting",
  "scripts/new_table_format_requirements_template.ps1",
  "scripts/validate_table_format_requirements.ps1",
  "scripts/new_table_format_rule_registration_draft.ps1",
  "RequirementConfirmed",
  "OutputFormat",
  "-OutputFormat markdown",
  "ready_to_register",
  "R-0031",
  "StartRuleId",
  "RulesReadmePath",
  "ChangeDate",
  "By default it derives the next",
  "candidate rows",
  "rule registry",
  "output-rules section",
  "change log",
  "output-rules section and change log",
  "needs_fix",
  "needs_input",
  "table-formatting requirements",
  "basic draft workbook format",
  "Summarizing Rule State",
  "scripts/summarize_rules_readme.ps1",
  "RecentChanges",
  "rule count",
  "latest and next",
  "recent change-log rows selected by date",
  "does not create, revise, deprecate, or apply rules"
)
$missingSkillText = @(Find-MissingAscii -Bytes $skillBytes -Needles $requiredSkillText)
$requiredSkillTextUtf8 = @(
  @{ label = "script boundary section reference"; hex = "e58fafe689a7e8a18ce8849ae69cace4b88ee98082e794a8e8beb9e7958c" },
  @{ label = "reader CSV follow-up section reference"; hex = "e8afbbe695b0e4bbaa2043535620e8af86e588abe5908ee79a84e6a087e58786e8bfbde997aee9a1bae5ba8f" },
  @{ label = "table beautification capture checklist reference"; hex = "e8a1a8e6a0bce7be8ee58c96e4b88ee6a0bce5bc8fe8a681e6b182e98787e99b86e6b885e58d95" }
)
$missingSkillTextUtf8 = @(Find-MissingUtf8Hex -Bytes $skillBytes -Needles $requiredSkillTextUtf8)
$missingSkillAll = @($missingSkillText + $missingSkillTextUtf8)
Add-Check -Name "SKILL references rule assets and section checks" -Passed ($missingSkillAll.Count -eq 0) -Detail (($missingSkillAll -join "; "))

$requiredReaderCsvInspectorText = @(
  "recognition_status",
  "signal_position",
  "SignalPosition",
  "BackgroundPosition",
  "RequestedSignalPosition",
  "ConvertTo-SignalPositionPreviewText",
  "alias_parameter_used",
  "processing_gate",
  "recognition_only",
  "allowed_outputs",
  "blocked_outputs",
  "missing_confirmations",
  "follow_up_sequence",
  "output intent",
  "processing rules",
  "OutputFormat",
  "ConvertTo-ReaderCsvMarkdown",
  "ConvertTo-DisplayText",
  "ConvertTo-DisplayMarkdownList",
  "2320e58e9fe5a78be695b0e68daee8af86e588abe69198e8a681"
)
$missingReaderCsvInspectorText = @(Find-MissingAscii -Bytes $readerCsvInspectorBytes -Needles $requiredReaderCsvInspectorText)
Add-Check -Name "reader CSV inspector gate fields present" -Passed ((Test-Path -LiteralPath $readerCsvInspectorPath) -and $missingReaderCsvInspectorText.Count -eq 0) -Detail (($missingReaderCsvInspectorText -join "; "))

$requiredDesignMappingTemplateText = @(
  "NoMin",
  "NoMax",
  "OutPath",
  "Columns",
  "utf8bom",
  "UTF8Encoding",
  "design_mapping_NO",
  "MappingConfirmed",
  "work\generated",
  "Fill every NO row",
  "status",
  "created"
)
$missingDesignMappingTemplateText = @(Find-MissingAscii -Bytes $designMappingTemplateBytes -Needles $requiredDesignMappingTemplateText)
$requiredDesignMappingTemplateUtf8 = @(
  @{ label = "NO header in design mapping template"; hex = "4e4f" },
  @{ label = "experiment condition in design mapping template"; hex = "e5ae9ee9aa8ce69da1e4bbb6" },
  @{ label = "sample concentration in design mapping template"; hex = "e6a0b7e69cace6b593e5baa6" },
  @{ label = "group in design mapping template"; hex = "e7bb84e588ab" },
  @{ label = "repeat number in design mapping template"; hex = "e9878de5a48de7bc96e58fb7" }
)
$missingDesignMappingTemplateUtf8 = @(Find-MissingUtf8Hex -Bytes $designMappingTemplateBytes -Needles $requiredDesignMappingTemplateUtf8)
$missingDesignMappingTemplate = @($missingDesignMappingTemplateText + $missingDesignMappingTemplateUtf8)
Add-Check -Name "design mapping template script boundaries present" -Passed ((Test-Path -LiteralPath $designMappingTemplatePath) -and $missingDesignMappingTemplate.Count -eq 0) -Detail (($missingDesignMappingTemplate -join "; "))

$requiredTableFormatTemplateText = @(
  "OutPath",
  "utf8bom",
  "UTF8Encoding",
  "table_format_requirements_template.csv",
  "RequirementConfirmed",
  "work\generated",
  "workbook_format_rule",
  "homepage_format_rule",
  "raw_data_sheet_format_rule",
  "processed_data_sheet_format_rule",
  "numeric_format_rule",
  "conditional_format_rule",
  "readability_format_rule",
  "print_export_format_rule",
  "protection_trace_format_rule",
  "e58fafe8afbbe680a7e8be85e58aa9",
  "e586bbe7bb93e7aa97e6a0bc",
  "e887aae58aa8e7ad9be98089",
  "522d30303430",
  "e4b88de5868de4bd9ce4b8bae58fafe98089e6a0bce5bc8f",
  "e887aae58aa8e68da2e8a18c",
  "e695b0e68daee58cbae59f9fe8beb9e6a186",
  "e98787e99b86e5b182e7baa7",
  "e98082e794a8e5b7a5e4bd9ce8a1a8",
  "e6a0bce5bc8fe9a1b9e79bae",
  "e585b7e4bd93e8a681e6b182",
  "545255452f5945532f312f636f6e6669726d65642fe5b7b2e7a1aee8aea4",
  "Fill concrete table-formatting requirements",
  "confirmed formatting rule",
  "status",
  "created"
)
$missingTableFormatTemplateText = @(Find-MissingAscii -Bytes $tableFormatTemplateBytes -Needles $requiredTableFormatTemplateText)
$missingTableFormatTemplate = @($missingTableFormatTemplateText)
Add-Check -Name "table format requirements template script boundaries present" -Passed ((Test-Path -LiteralPath $tableFormatTemplatePath) -and $missingTableFormatTemplate.Count -eq 0) -Detail (($missingTableFormatTemplate -join "; "))

$requiredTableFormatValidatorText = @(
  "Read-CsvText",
  "Parse-CsvRows",
  "OutputFormat",
  "ConvertTo-TableFormatRequirementsMarkdown",
  "ConvertTo-MarkdownSafe",
  "RequirementConfirmed",
  "Test-RequirementConfirmed",
  "e5b7b2e7a1aee8aea4",
  "545255452f5945532f312f636f6e6669726d65642fe5b7b2e7a1aee8aea4",
  "confirmed_requirements",
  "pending_unconfirmed_rows",
  "issues",
  "needs_input",
  "needs_fix",
  "ready_to_register",
  "markdown",
  "workbook_formatting",
  "confirmed_rule_registration",
  "final_report_formatting",
  "confirmed_without_requirement",
  "unknown_format_item",
  "workbook_format_rule",
  "homepage_format_rule",
  "raw_data_sheet_format_rule",
  "processed_data_sheet_format_rule",
  "numeric_format_rule",
  "conditional_format_rule",
  "print_export_format_rule",
  "protection_trace_format_rule",
  "Register confirmed requirements in references/rules-readme.md before applying formatting"
)
$missingTableFormatValidatorText = @(Find-MissingAscii -Bytes $tableFormatValidatorBytes -Needles $requiredTableFormatValidatorText)
Add-Check -Name "table format requirements validator boundaries present" -Passed ((Test-Path -LiteralPath $tableFormatValidatorPath) -and $missingTableFormatValidatorText.Count -eq 0) -Detail (($missingTableFormatValidatorText -join "; "))

$requiredTableFormatRegistrationDraftText = @(
  "StartRuleId",
  "ChangeDate",
  "OutputFormat",
  "Read-CsvText",
  "Parse-CsvRows",
  "Test-RequirementConfirmed",
  "ConvertFrom-RuleId",
  "ConvertTo-RuleId",
  "Get-NextRuleIdFromReadme",
  "ConvertTo-RegistrationDraftMarkdown",
  "ready_to_register",
  "needs_fix",
  "needs_input",
  "candidate_count",
  "rules_readme_path",
  "change_date",
  "start_rule_id_source",
  "rules_readme",
  "candidates",
  "registry_rows",
  "output_rule_rows",
  "change_log_rows",
  "blocked_outputs",
  "readme_auto_edit",
  "workbook_formatting",
  "final_report_formatting",
  "RequirementConfirmed",
  "workbook_format_rule",
  "homepage_format_rule",
  "raw_data_sheet_format_rule",
  "processed_data_sheet_format_rule",
  "numeric_format_rule",
  "conditional_format_rule",
  "readability_format_rule",
  "print_export_format_rule",
  "protection_trace_format_rule",
  "R-0032",
  "Rule ID",
  "yyyy-MM-dd",
  "read-only",
  "workbook"
)
$missingTableFormatRegistrationDraftText = @(Find-MissingAscii -Bytes $tableFormatRegistrationDraftBytes -Needles $requiredTableFormatRegistrationDraftText)
$requiredTableFormatRegistrationDraftHexText = @(
  "e8a1a8e6a0bce6a0bce5bc8fe8a784e58899e799bbe8aeb0e88d89e7a8bf",
  "e8a784e58899e799bbe8aeb0e8a1a8e58099e98089e8a18c",
  "e8be93e587bae8a784e58899e8a1a5e58585e58099e98089",
  "e8a784e58899e58f98e69bb4e8aeb0e5bd95e58099e98089e8a18c",
  "e8a1a8e6a0bce6a0bce5bc8fe799bbe8aeb0e88d89e7a8bfe58faae8afbbefbc9be4b88de4bfaee694b920524541444d45efbc8ce4b88de5ba94e794a820776f726b626f6f6b20e6a0bce5bc8fe38082",
  "522d30303331"
)
$missingTableFormatRegistrationDraftHexText = @(Find-MissingAscii -Bytes $tableFormatRegistrationDraftBytes -Needles $requiredTableFormatRegistrationDraftHexText)
$missingTableFormatRegistrationDraft = @($missingTableFormatRegistrationDraftText + $missingTableFormatRegistrationDraftHexText)
Add-Check -Name "table format registration draft boundaries present" -Passed ((Test-Path -LiteralPath $tableFormatRegistrationDraftPath) -and $missingTableFormatRegistrationDraft.Count -eq 0) -Detail (($missingTableFormatRegistrationDraft -join "; "))

$requiredRulesSummaryText = @(
  "OutputFormat",
  "RecentChanges",
  "rule_count",
  "latest_rule_id",
  "next_rule_id",
  "status_counts",
  "scope_counts",
  "unresolved_count",
  "unresolved_questions",
  "key_question_count",
  "key_questions",
  "recent_change_count",
  "recent_change_selection",
  "latest_dates_then_change_log_order",
  "change_index",
  "Sort-Object",
  "recent_changes",
  "blocked_outputs",
  "rule_creation",
  "rule_revision",
  "rule_deprecation",
  "data_processing",
  "workbook_formatting",
  "Read-only summary",
  "does not create, revise, deprecate, or apply rules",
  "ConvertTo-RulesSummaryMarkdown",
  "ConvertTo-MarkdownSafe",
  "Get-SectionText",
  "ConvertTo-Json"
)
$missingRulesSummaryText = @(Find-MissingAscii -Bytes $rulesSummaryBytes -Needles $requiredRulesSummaryText)
Add-Check -Name "rules summary script boundaries present" -Passed ((Test-Path -LiteralPath $rulesSummaryPath) -and $missingRulesSummaryText.Count -eq 0) -Detail (($missingRulesSummaryText -join "; "))

$requiredRecordDraftScriptText = @(
  "DesignMappingPreset",
  "DesignMappingPath",
  "case-20260609110536",
  "MappingConfirmed",
  "Test-MappingConfirmed",
  "ProjectNumber",
  "SignalPosition",
  "NoSignalPosition",
  "work\generated",
  "sheet_order",
  "blocked_outputs",
  "signal_position_decision",
  "processed_rows",
  "processed_columns",
  "New-Case20260609110536Mapping",
  "Get-PositionSignalValue"
)
$missingRecordDraftScriptText = @(Find-MissingAscii -Bytes $recordDraftScriptBytes -Needles $requiredRecordDraftScriptText)
$requiredRecordDraftScriptUtf8 = @(
  @{ label = "home sheet in record draft script"; hex = "e4b8bbe9a1b5" },
  @{ label = "raw data sheet in record draft script"; hex = "e58e9fe5a78be695b0e68dae" },
  @{ label = "processed data sheet in record draft script"; hex = "e5a484e79086e5a5bde79a84e695b0e68dae" },
  @{ label = "position signal script text"; hex = "e4bd8de7bdaee58589e4bfa1e58fb7e580bc" }
)
$missingRecordDraftScriptUtf8 = @(Find-MissingUtf8Hex -Bytes $recordDraftScriptBytes -Needles $requiredRecordDraftScriptUtf8)
$missingRecordDraftScript = @($missingRecordDraftScriptText + $missingRecordDraftScriptUtf8)
Add-Check -Name "reader CSV draft record script boundaries present" -Passed ((Test-Path -LiteralPath $recordDraftScriptPath) -and $missingRecordDraftScript.Count -eq 0) -Detail (($missingRecordDraftScript -join "; "))

$requiredWorkbookValidatorText = @(
  "ExpectedSheetNames",
  "ExpectedProcessedHeader",
  "PreviewProcessedRows",
  "SourceCsvPath",
  "raw_data_comparison",
  "raw data sheet matches source CSV exactly",
  "Compare-WorksheetXmlToRows",
  "Read-CsvText",
  "Parse-CsvRows",
  "FileShare",
  "ReadWrite",
  "processed_header",
  "processed_preview",
  "sheet_dimensions",
  "Test-ContainsAllInOrder",
  "status",
  "pass",
  "fail"
)
$missingWorkbookValidatorText = @(Find-MissingAscii -Bytes $recordWorkbookValidatorBytes -Needles $requiredWorkbookValidatorText)
$requiredWorkbookValidatorUtf8 = @(
  @{ label = "home sheet in workbook validator"; hex = "e4b8bbe9a1b5" },
  @{ label = "raw data sheet in workbook validator"; hex = "e58e9fe5a78be695b0e68dae" },
  @{ label = "processed data sheet in workbook validator"; hex = "e5a484e79086e5a5bde79a84e695b0e68dae" }
)
$missingWorkbookValidatorUtf8 = @(Find-MissingUtf8Hex -Bytes $recordWorkbookValidatorBytes -Needles $requiredWorkbookValidatorUtf8)
$missingWorkbookValidator = @($missingWorkbookValidatorText + $missingWorkbookValidatorUtf8)
Add-Check -Name "experiment record workbook validator boundaries present" -Passed ((Test-Path -LiteralPath $recordWorkbookValidatorPath) -and $missingWorkbookValidator.Count -eq 0) -Detail (($missingWorkbookValidator -join "; "))

$requiredOpenaiYamlAscii = @(
  'display_name: "IVD QD-LFIA Data"',
  "short_description:",
  "default_prompt:",
  '$ivd-qdot-lfia-data',
  "QD-LFIA",
  "table-formatting requirements",
  "allow_implicit_invocation: true"
)
$missingOpenaiYamlAscii = @(Find-MissingAscii -Bytes $openaiYamlBytes -Needles $requiredOpenaiYamlAscii)
$requiredOpenaiYamlUtf8 = @(
  @{ label = "electronic experiment record"; hex = "e794b5e5ad90e5ae9ee9aa8ce8aeb0e5bd95" },
  @{ label = "experimental design"; hex = "e5ae9ee9aa8ce8aebee8aea1" },
  @{ label = "table format"; hex = "e8a1a8e6a0bce6a0bce5bc8f" }
)
$missingOpenaiYamlUtf8 = @(Find-MissingUtf8Hex -Bytes $openaiYamlBytes -Needles $requiredOpenaiYamlUtf8)
$missingOpenaiYaml = @($missingOpenaiYamlAscii + $missingOpenaiYamlUtf8)
Add-Check -Name "agents openai.yaml metadata aligned" -Passed ((Test-Path -LiteralPath $openaiYamlPath) -and $missingOpenaiYaml.Count -eq 0) -Detail (($missingOpenaiYaml -join "; "))

$bannedTerms = @(
  @{ label = "same page reference"; hex = "e5908c20585820e9a1b5" },
  @{ label = "page number"; hex = "e9a1b5e7a081" },
  @{ label = "notebook"; hex = "e8aeb0e5bd95e69cac" },
  @{ label = "record paper"; hex = "e8aeb0e5bd95e7bab8" },
  @{ label = "fountain pen"; hex = "e992a2e7ac94" },
  @{ label = "gel pen"; hex = "e4b8ade680a7e7ac94" },
  @{ label = "pencil"; hex = "e99385e7ac94" },
  @{ label = "ballpoint pen"; hex = "e59c86e78fa0e7ac94" },
  @{ label = "handwriting verb"; hex = "e4b9a6e58699" },
  @{ label = "paper record"; hex = "e7bab8e8b4a8" },
  @{ label = "dedicated unified"; hex = "e7bb9fe4b880e4b893e794a8" },
  @{ label = "missing pages"; hex = "e7bcbae6bc8fe9a1b5" },
  @{ label = "missing page"; hex = "e7bcbae9a1b5" },
  @{ label = "lost page"; hex = "e6bc8fe9a1b5" },
  @{ label = "tear paper"; hex = "e69295e7bab8" },
  @{ label = "patch record"; hex = "e68c96e8a1a5" },
  @{ label = "handwrite"; hex = "e6898be58699" },
  @{ label = "handwriting traces"; hex = "e5ad97e8bfb9" },
  @{ label = "diagonal line"; hex = "e58892e4b880e6969ce7babf" },
  @{ label = "blacken"; hex = "e6b682e9bb91" },
  @{ label = "water soak"; hex = "e6b0b4e6b5b8" },
  @{ label = "ink stain"; hex = "e5a2a8e6b1a1" },
  @{ label = "curled edge"; hex = "e58db7e8beb9" },
  @{ label = "damage"; hex = "e7a0b4e68d9f" }
)
$bannedHits = @()
foreach ($term in $bannedTerms) {
  if ((Test-ContainsUtf8Hex -Bytes $readmeBytes -Hex $term.hex) -or (Test-ContainsUtf8Hex -Bytes $skillBytes -Hex $term.hex)) {
    $bannedHits += $term.label
  }
}
Add-Check -Name "no non-electronic record terms" -Passed ($bannedHits.Count -eq 0) -Detail (($bannedHits -join "; "))

$tableFormatScopeText = ConvertTo-TextFromHex "e8be93e587bae68aa5e5918a2de8a1a8e6a0bce6a0bce5bc8f"
$ruleRegistryHeading = ConvertTo-TextFromHex "232320e8a784e58899e799bbe8aeb0e8a1a8"
$outputRulesHeading = ConvertTo-TextFromHex "232320e8be93e587bae8a784e58899"
$changeLogHeading = ConvertTo-TextFromHex "232320e8a784e58899e58f98e69bb4e8aeb0e5bd95"
$ruleRegistrySection = Get-MarkdownSection -Text $readmeText -Heading $ruleRegistryHeading
$outputRulesSection = Get-MarkdownSection -Text $readmeText -Heading $outputRulesHeading
$changeLogSection = Get-MarkdownSection -Text $readmeText -Heading $changeLogHeading
$tableFormatRegistrationIssues = @()
$tableFormatRegistryMatches = [regex]::Matches($ruleRegistrySection, "(?m)^\|\s*(R-\d{4})\s*\|\s*confirmed\s*\|\s*([^|]*?)\s*\|")
foreach ($match in $tableFormatRegistryMatches) {
  $ruleId = $match.Groups[1].Value
  $scope = $match.Groups[2].Value.Trim()
  if ($scope -ne $tableFormatScopeText) { continue }

  if ($outputRulesSection -notmatch [regex]::Escape($ruleId)) {
    $tableFormatRegistrationIssues += ("{0} missing in output rules section" -f $ruleId)
  }
  if ($changeLogSection -notmatch [regex]::Escape($ruleId)) {
    $tableFormatRegistrationIssues += ("{0} missing in change log section" -f $ruleId)
  }
}
Add-Check -Name "table format registered rules have output and change-log rows" -Passed ($tableFormatRegistrationIssues.Count -eq 0) -Detail (($tableFormatRegistrationIssues -join "; "))

$ruleMatches = [regex]::Matches($readmeText, "\|\s*(R-\d{4})\s*\|")
$ruleNumbers = @()
foreach ($match in $ruleMatches) {
  $ruleNumbers += [int]$match.Groups[1].Value.Substring(2)
}
$uniqueRuleNumbers = @($ruleNumbers | Sort-Object -Unique)
$maxRuleNumber = if ($uniqueRuleNumbers.Count -gt 0) { ($uniqueRuleNumbers | Measure-Object -Maximum).Maximum } else { 0 }
$expectedRuleNumbers = if ($maxRuleNumber -gt 0) { 1..$maxRuleNumber } else { @() }
$missingRuleNumbers = @()
foreach ($num in $expectedRuleNumbers) {
  if ($uniqueRuleNumbers -notcontains $num) {
    $missingRuleNumbers += ("R-{0:0000}" -f $num)
  }
}
$ruleRangeDetail = if ($maxRuleNumber -gt 0) {
  "R-0001 through R-{0:0000}" -f $maxRuleNumber
} else {
  "no R rules found"
}
Add-Check -Name "rule IDs are continuous" -Passed ($missingRuleNumbers.Count -eq 0 -and $maxRuleNumber -gt 0) -Detail (($missingRuleNumbers + $ruleRangeDetail) -join "; ")

$draftNeedles = @(
  "draft-raw-recognition",
  "draft-processing",
  "draft-qc",
  "draft-output"
)
$missingDraftNeedles = @(Find-MissingAscii -Bytes $readmeBytes -Needles $draftNeedles)
Add-Check -Name "draft rule placeholders retained" -Passed ($missingDraftNeedles.Count -eq 0) -Detail (($missingDraftNeedles -join "; "))

$failed = @($checks | Where-Object { -not $_.passed })
foreach ($check in $checks) {
  $status = if ($check.passed) { "PASS" } else { "FAIL" }
  if ($check.detail) {
    "{0}: {1} - {2}" -f $status, $check.name, $check.detail
  } else {
    "{0}: {1}" -f $status, $check.name
  }
}

if ($failed.Count -gt 0) {
  exit 1
}

exit 0
