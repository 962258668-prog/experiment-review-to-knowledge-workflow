param(
  [Parameter(Mandatory=$true, Position=0)]
  [string]$ReportPath
)

if (-not (Test-Path -LiteralPath $ReportPath -PathType Leaf)) {
  Write-Error "Report not found: $ReportPath"
  exit 2
}

$html = Get-Content -LiteralPath $ReportPath -Raw -Encoding UTF8
$checks = [ordered]@{
  doctype = $html -match '<!doctype html>'
  html_pair = ([regex]::Matches($html, '<html\b').Count -eq [regex]::Matches($html, '</html>').Count)
  body_pair = ([regex]::Matches($html, '<body\b').Count -eq [regex]::Matches($html, '</body>').Count)
  section_pair = ([regex]::Matches($html, '<section>').Count -eq [regex]::Matches($html, '</section>').Count)
  table_pair = ([regex]::Matches($html, '<table>').Count -eq [regex]::Matches($html, '</table>').Count)
  heading_count = ([regex]::Matches($html, '<h2>').Count -ge 7)
  has_visual = $html -match '<svg\b'
  has_summary_callout = $html -match 'class="callout'
  has_source_footer = $html -match '<footer>'
  has_personal_grid = ([regex]::Matches($html, 'class="grid"').Count -ge 1)
}

$checks.GetEnumerator() | ForEach-Object {
  $status = if ($_.Value) { 'PASS' } else { 'FAIL' }
  "{0}`t{1}" -f $status, $_.Key
}

$failed = @($checks.GetEnumerator() | Where-Object { -not $_.Value }).Count
if ($failed -gt 0) {
  Write-Error "$failed report checks failed. See output above."
  exit 1
}
Write-Output "All report checks passed."
