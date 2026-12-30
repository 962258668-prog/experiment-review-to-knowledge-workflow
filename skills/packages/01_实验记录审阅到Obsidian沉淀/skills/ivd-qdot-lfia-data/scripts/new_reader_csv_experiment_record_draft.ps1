param(
  [Parameter(Mandatory = $true)]
  [string]$Path,

  [Parameter(Mandatory = $true)]
  [ValidateRange(1, 5)]
  [int]$ProjectNumber,

  [AllowEmptyCollection()]
  [int[]]$SignalPosition,

  [string]$DesignMappingPreset = "",

  [string]$DesignMappingPath = "",

  [switch]$NoSignalPosition,

  [string]$OutPath = "",

  [string]$ExperimentName = "",

  [string]$ExperimentDate = "",

  [string]$Purpose = "",

  [string]$Principle = "",

  [string]$Materials = "",

  [string]$DesignText = "",

  [string]$SummaryPlan = "",

  [string]$PrincipleInference = "",

  [string]$ResultText = "",

  [string]$DraftAssumptions = ""
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

if ($null -eq $SignalPosition) {
  $SignalPosition = @()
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

function Find-HeaderIndex {
  param(
    [Parameter(Mandatory = $true)][object[]]$Header,
    [Parameter(Mandatory = $true)][string]$Name,
    [int]$Start = 0
  )

  for ($i = $Start; $i -lt $Header.Count; $i++) {
    if ($Header[$i] -eq $Name) { return $i }
  }
  return -1
}

function Get-RequiredHeaderIndex {
  param(
    [Parameter(Mandatory = $true)][object[]]$Header,
    [Parameter(Mandatory = $true)][string]$Name,
    [int]$Start = 0
  )

  $index = Find-HeaderIndex -Header $Header -Name $Name -Start $Start
  if ($index -lt 0) { throw "CSV 缺少必要列：$Name" }
  return $index
}

function Get-RequiredHeaderIndexAny {
  param(
    [Parameter(Mandatory = $true)][object[]]$Header,
    [Parameter(Mandatory = $true)][string[]]$Names,
    [int]$Start = 0
  )

  foreach ($name in $Names) {
    $index = Find-HeaderIndex -Header $Header -Name $name -Start $Start
    if ($index -ge 0) { return $index }
  }
  throw "CSV 缺少必要列：" + ($Names -join " 或 ")
}

function Get-RawProfileStartIndex {
  param([Parameter(Mandatory = $true)][object[]]$Header)

  $index = Find-HeaderIndex -Header $Header -Name "数据"
  if ($index -ge 0) { return $index }

  $index = Find-HeaderIndex -Header $Header -Name "Data"
  if ($index -ge 0) { return $index }

  throw "CSV 缺少峰图起始列：第一行表头中必须存在 Data 或 数据。"
}

function Get-NoHeaderIndex {
  param([Parameter(Mandatory = $true)][object[]]$Header)

  for ($i = 0; $i -lt $Header.Count; $i++) {
    if ($Header[$i] -eq "NO" -or $Header[$i] -eq "NO.") { return $i }
  }
  throw "CSV 缺少必要列：NO 或 NO."
}

function ConvertTo-NumberIfPossible {
  param([object]$Value)

  if ($null -eq $Value) { return "" }
  if ($Value -is [int] -or $Value -is [double] -or $Value -is [decimal]) { return $Value }

  $text = ([string]$Value).Trim()
  if ($text -eq "") { return "" }

  $number = 0.0
  $style = [System.Globalization.NumberStyles]::Float
  $culture = [System.Globalization.CultureInfo]::InvariantCulture
  if ([double]::TryParse($text, $style, $culture, [ref]$number)) {
    return $number
  }
  return $Value
}

function Get-EffectiveProfileLength {
  param(
    [AllowEmptyString()]
    [Parameter(Mandatory = $true)][string[]]$Row,
    [Parameter(Mandatory = $true)][int]$ProfileIndex
  )

  $numericCount = 0
  for ($i = $ProfileIndex; $i -lt $Row.Count; $i++) {
    $rawValue = $Row[$i].Trim()
    if ($rawValue.Length -eq 0) { continue }
    $numericCount += 1
    if ($rawValue -eq "0" -or $rawValue -eq "0.0" -or $rawValue -eq "0.00") {
      return ($i - $ProfileIndex)
    }
  }
  return $numericCount
}

function Get-PositionSignalValue {
  param(
    [AllowEmptyString()]
    [Parameter(Mandatory = $true)][string[]]$Row,
    [Parameter(Mandatory = $true)][int]$ProfileIndex,
    [Parameter(Mandatory = $true)][int]$Position,
    [Parameter(Mandatory = $true)][int]$No
  )

  if ($Position -lt 1) { throw "位置光信号值位置必须大于等于 1：$Position" }
  $effectiveLength = Get-EffectiveProfileLength -Row $Row -ProfileIndex $ProfileIndex
  if ($Position -gt $effectiveLength) {
    throw "NO=$No 的有效峰图长度为 $effectiveLength，无法提取位置 $Position"
  }
  return ConvertTo-NumberIfPossible -Value $Row[$ProfileIndex + $Position - 1]
}

function New-Case20260609110536Mapping {
  $columns = @("实验条件", "样本浓度", "反应温度(℃)", "工艺", "组别", "重复编号")
  $map = @{}
  $temperatures = @(17, 20, 23, 27, 30)

  for ($no = 1; $no -le 60; $no++) {
    $concentration = if ($no -le 30) { "低值" } else { "高值" }
    $withinConcentration = (($no - 1) % 30) + 1
    $temperature = $temperatures[[math]::Floor(($withinConcentration - 1) / 6)]
    $withinTemperature = (($withinConcentration - 1) % 6) + 1
    $processIndex = [math]::Floor(($withinTemperature - 1) / 2) + 1
    $repeat = (($withinTemperature - 1) % 2) + 1
    $group = if ($processIndex -eq 1) { "对照组" } else { "实验组" }
    $condition = "$concentration / $temperature℃ / 工艺$processIndex / $group / 重复$repeat"

    $map[$no] = [ordered]@{
      "实验条件" = $condition
      "样本浓度" = $concentration
      "反应温度(℃)" = $temperature
      "工艺" = "工艺$processIndex"
      "组别" = $group
      "重复编号" = $repeat
    }
  }

  return [pscustomobject]@{
    source = "case-20260609110536"
    columns = $columns
    map = $map
  }
}

function Test-MappingConfirmed {
  param([AllowEmptyString()][string]$Value)

  $normalized = $Value.Trim().ToLowerInvariant()
  return @("true", "yes", "y", "1", "confirmed", "已确认", "确认") -contains $normalized
}

function Read-DesignMappingCsv {
  param([Parameter(Mandatory = $true)][string]$LiteralPath)

  $decoded = Read-CsvText -LiteralPath $LiteralPath -RequiredHeaders @("NO")
  $rows = Parse-CsvRows -Text $decoded.text
  if ($rows.Count -lt 2) { throw "设计映射 CSV 至少需要表头和一行数据：$LiteralPath" }

  $header = [string[]]($rows[0])
  $noIndex = Get-NoHeaderIndex -Header $header
  $confirmationIndex = [array]::IndexOf($header, "MappingConfirmed")
  if ($confirmationIndex -lt 0) {
    throw "设计映射 CSV 缺少 MappingConfirmed 列；研发人员填写并确认每个 NO 后，才能作为 DesignMappingPath 使用。"
  }
  $columns = @()
  for ($i = 0; $i -lt $header.Count; $i++) {
    if ($i -ne $noIndex -and $i -ne $confirmationIndex -and $header[$i] -ne "") {
      $columns += $header[$i]
    }
  }
  if ($columns.Count -eq 0) { throw "设计映射 CSV 需要至少一个 NO 之外的条件列" }

  $map = @{}
  for ($i = 1; $i -lt $rows.Count; $i++) {
    $row = [string[]]($rows[$i])
    if ($row.Count -le $noIndex -or $row[$noIndex].Trim() -eq "") { continue }
    $no = [int](ConvertTo-NumberIfPossible -Value $row[$noIndex])
    if ($map.ContainsKey($no)) { throw "设计映射 CSV 存在重复 NO：$no" }
    $confirmationValue = if ($confirmationIndex -lt $row.Count) { $row[$confirmationIndex].Trim() } else { "" }
    if (-not (Test-MappingConfirmed -Value $confirmationValue)) {
      throw "设计映射 CSV 中 NO=$no 尚未确认；请填写实验条件并将 MappingConfirmed 设为 TRUE/YES/1/已确认 后再作为 DesignMappingPath 使用。"
    }
    $condition = [ordered]@{}
    foreach ($column in $columns) {
      $columnIndex = [array]::IndexOf($header, $column)
      $condition[$column] = if ($columnIndex -ge 0 -and $columnIndex -lt $row.Count) { ConvertTo-NumberIfPossible -Value $row[$columnIndex] } else { "" }
    }
    $map[$no] = $condition
  }

  return [pscustomobject]@{
    source = $LiteralPath
    columns = $columns
    map = $map
  }
}

function Get-ColName {
  param([int]$Index)

  $name = ""
  while ($Index -gt 0) {
    $m = ($Index - 1) % 26
    $name = ([char](65 + $m)) + $name
    $Index = [math]::Floor(($Index - 1) / 26)
  }
  return $name
}

function Escape-XmlText {
  param([object]$Value)

  if ($null -eq $Value) { $Value = "" }
  return ([string]$Value).Replace("&", "&amp;").Replace("<", "&lt;").Replace(">", "&gt;")
}

function New-FormulaValue {
  param(
    [Parameter(Mandatory = $true)][string]$Formula
  )

  return [pscustomobject]@{
    __formula = $true
    formula = $Formula
  }
}

function Test-FormulaValue {
  param([object]$Value)

  if ($null -eq $Value) { return $false }
  $formulaProperty = $Value.PSObject.Properties["__formula"]
  return ($null -ne $formulaProperty -and $formulaProperty.Value -eq $true)
}

function New-CellXml {
  param(
    [object]$Value,
    [int]$Row,
    [int]$Column,
    [int]$StyleId = 0,
    [switch]$ForceText
  )

  $ref = "$(Get-ColName $Column)$Row"
  $style = if ($StyleId -gt 0) { " s=`"$StyleId`"" } else { "" }
  if ($null -eq $Value -or [string]$Value -eq "") { return "<c r=`"$ref`"$style/>" }
  if (Test-FormulaValue -Value $Value) {
    return "<c r=`"$ref`"$style><f>$(Escape-XmlText $Value.formula)</f></c>"
  }
  if (-not $ForceText -and ($Value -is [int] -or $Value -is [double] -or $Value -is [decimal])) {
    $numberText = ([string]$Value).Replace(",", ".")
    return "<c r=`"$ref`"$style><v>$numberText</v></c>"
  }
  return "<c r=`"$ref`" t=`"inlineStr`"$style><is><t>$(Escape-XmlText $Value)</t></is></c>"
}

function New-WorksheetXml {
  param(
    [System.Collections.Generic.List[object]]$Rows,
    [object[]]$Widths = @(),
    [object[]]$Merges = @(),
    [scriptblock]$Style = $null,
    [string]$AutoFilter = "",
    [string]$ConditionalFormattingXml = "",
    [string]$DrawingRelId = "",
    [switch]$FreezeTop,
    [switch]$ForceText
  )

  $maxCols = 0
  foreach ($row in $Rows) {
    if ($row.Count -gt $maxCols) { $maxCols = $row.Count }
  }
  $dimension = if ($maxCols -gt 0) { "A1:$(Get-ColName $maxCols)$($Rows.Count)" } else { "A1" }
  $sheetViews = if ($FreezeTop) {
    '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
  } else {
    '<sheetViews><sheetView workbookViewId="0"/></sheetViews>'
  }

  $cols = [System.Text.StringBuilder]::new()
  if ($Widths.Count -gt 0) {
    if ($Widths.Count -ge 3 -and -not ($Widths[0] -is [array])) {
      $Widths = ,$Widths
    }
    [void]$cols.Append("<cols>")
    foreach ($width in $Widths) {
      [void]$cols.Append("<col min=`"$($width[0])`" max=`"$($width[1])`" width=`"$($width[2])`" customWidth=`"1`"/>")
    }
    [void]$cols.Append("</cols>")
  }

  $sheetData = [System.Text.StringBuilder]::new()
  for ($i = 0; $i -lt $Rows.Count; $i++) {
    $r = $i + 1
    $row = [object[]]$Rows[$i]
    [void]$sheetData.Append("<row r=`"$r`">")
    for ($j = 0; $j -lt $row.Count; $j++) {
      $styleId = if ($null -ne $Style) { & $Style $r ($j + 1) $row[$j] } else { 0 }
      [void]$sheetData.Append((New-CellXml -Value $row[$j] -Row $r -Column ($j + 1) -StyleId $styleId -ForceText:$ForceText))
    }
    [void]$sheetData.Append("</row>")
  }

  $filterXml = if ($AutoFilter -ne "") { "<autoFilter ref=`"$AutoFilter`"/>" } else { "" }
  $mergeXml = ""
  if ($Merges.Count -gt 0) {
    $mergeBuilder = [System.Text.StringBuilder]::new()
    [void]$mergeBuilder.Append("<mergeCells count=`"$($Merges.Count)`">")
    foreach ($mergeRef in $Merges) {
      [void]$mergeBuilder.Append("<mergeCell ref=`"$mergeRef`"/>")
    }
    [void]$mergeBuilder.Append("</mergeCells>")
    $mergeXml = $mergeBuilder.ToString()
  }
  $drawingXml = if ($DrawingRelId -ne "") { "<drawing r:id=`"$DrawingRelId`"/>" } else { "" }
  return "<?xml version=`"1.0`" encoding=`"UTF-8`" standalone=`"yes`"?><worksheet xmlns=`"http://schemas.openxmlformats.org/spreadsheetml/2006/main`" xmlns:r=`"http://schemas.openxmlformats.org/officeDocument/2006/relationships`"><dimension ref=`"$dimension`"/>$sheetViews<sheetFormatPr/>$cols<sheetData>$sheetData</sheetData>$filterXml$mergeXml$ConditionalFormattingXml$drawingXml</worksheet>"
}

function Add-ZipText {
  param(
    [System.IO.Compression.ZipArchive]$Zip,
    [string]$Name,
    [string]$Text
  )

  if ($Name -eq "xl/styles.xml") {
    $Text = $Text.Replace('<patternFill><bgColor rgb="FFC6EFCE"/></patternFill>', '<patternFill patternType="solid"><fgColor rgb="FFC6EFCE"/><bgColor indexed="64"/></patternFill>')
    $Text = $Text.Replace('<patternFill><bgColor rgb="FFBDD7EE"/></patternFill>', '<patternFill patternType="solid"><fgColor rgb="FFBDD7EE"/><bgColor indexed="64"/></patternFill>')
    $Text = $Text.Replace('<patternFill><bgColor rgb="FFFFEB9C"/></patternFill>', '<patternFill patternType="solid"><fgColor rgb="FFFFEB9C"/><bgColor indexed="64"/></patternFill>')
    $Text = $Text.Replace('<patternFill><bgColor rgb="FFFFC7CE"/></patternFill>', '<patternFill patternType="solid"><fgColor rgb="FFFFC7CE"/><bgColor indexed="64"/></patternFill>')
  }
  if ($Name -eq "[Content_Types].xml" -and $null -ne $script:homeChartInfo) {
    $Text = $Text.Replace('</Types>', '<Override PartName="/xl/drawings/drawing1.xml" ContentType="application/vnd.openxmlformats-officedocument.drawing+xml"/><Override PartName="/xl/charts/chart1.xml" ContentType="application/vnd.openxmlformats-officedocument.drawingml.chart+xml"/></Types>')
  }

  $entry = $Zip.CreateEntry($Name, [System.IO.Compression.CompressionLevel]::Optimal)
  $stream = $entry.Open()
  $writer = [System.IO.StreamWriter]::new($stream, [System.Text.UTF8Encoding]::new($false))
  try {
    $writer.Write($Text)
  } finally {
    $writer.Dispose()
    $stream.Dispose()
  }
}

function New-WorksheetDrawingRelsXml {
  return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/drawing" Target="../drawings/drawing1.xml"/></Relationships>'
}

function New-DrawingRelsXml {
  return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart" Target="../charts/chart1.xml"/></Relationships>'
}

function New-DrawingXml {
  param(
    [Parameter(Mandatory = $true)][object]$ChartInfo
  )

  $fromCol = [int]$ChartInfo.from_col
  $fromRow = [int]$ChartInfo.from_row - 1
  $toCol = [int]$ChartInfo.to_col
  $toRow = [int]$ChartInfo.to_row - 1
  return "<?xml version=`"1.0`" encoding=`"UTF-8`" standalone=`"yes`"?><xdr:wsDr xmlns:xdr=`"http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing`" xmlns:a=`"http://schemas.openxmlformats.org/drawingml/2006/main`"><xdr:twoCellAnchor editAs=`"oneCell`"><xdr:from><xdr:col>$fromCol</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>$fromRow</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from><xdr:to><xdr:col>$toCol</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>$toRow</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to><xdr:graphicFrame macro=`"`"><xdr:nvGraphicFramePr><xdr:cNvPr id=`"2`" name=`"Chart 1`"/><xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr><xdr:xfrm><a:off x=`"0`" y=`"0`"/><a:ext cx=`"0`" cy=`"0`"/></xdr:xfrm><a:graphic><a:graphicData uri=`"http://schemas.openxmlformats.org/drawingml/2006/chart`"><c:chart xmlns:c=`"http://schemas.openxmlformats.org/drawingml/2006/chart`" xmlns:r=`"http://schemas.openxmlformats.org/officeDocument/2006/relationships`" r:id=`"rId1`"/></a:graphicData></a:graphic></xdr:graphicFrame><xdr:clientData/></xdr:twoCellAnchor></xdr:wsDr>"
}

function New-ChartTextXml {
  param([string]$Text)

  $escaped = Escape-XmlText $Text
  return "<c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang=`"zh-CN`"/><a:t>$escaped</a:t></a:r></a:p></c:rich></c:tx>"
}

function New-ScatterChartXml {
  param(
    [Parameter(Mandatory = $true)][object]$ChartInfo
  )

  $titleXml = New-ChartTextXml -Text ([string]$ChartInfo.title)
  $xTitleXml = New-ChartTextXml -Text ([string]$ChartInfo.x_axis_title)
  $yTitleXml = New-ChartTextXml -Text ([string]$ChartInfo.y_axis_title)
  $xFormula = Escape-XmlText $ChartInfo.x_formula
  $yFormula = Escape-XmlText $ChartInfo.y_formula
  return "<?xml version=`"1.0`" encoding=`"UTF-8`" standalone=`"yes`"?><c:chartSpace xmlns:c=`"http://schemas.openxmlformats.org/drawingml/2006/chart`" xmlns:a=`"http://schemas.openxmlformats.org/drawingml/2006/main`" xmlns:r=`"http://schemas.openxmlformats.org/officeDocument/2006/relationships`"><c:lang val=`"zh-CN`"/><c:chart><c:title>$titleXml<c:layout/><c:overlay val=`"0`"/></c:title><c:plotArea><c:layout/><c:scatterChart><c:scatterStyle val=`"marker`"/><c:ser><c:idx val=`"0`"/><c:order val=`"0`"/><c:tx><c:v>T/C</c:v></c:tx><c:spPr><a:ln w=`"25400`"><a:solidFill><a:srgbClr val=`"5B9BD5`"/></a:solidFill></a:ln></c:spPr><c:marker><c:symbol val=`"circle`"/><c:size val=`"5`"/><c:spPr><a:solidFill><a:srgbClr val=`"5B9BD5`"/></a:solidFill><a:ln><a:solidFill><a:srgbClr val=`"5B9BD5`"/></a:solidFill></a:ln></c:spPr></c:marker><c:trendline><c:name>线性</c:name><c:spPr><a:ln w=`"19050`"><a:solidFill><a:srgbClr val=`"5B9BD5`"/></a:solidFill><a:prstDash val=`"dash`"/></a:ln></c:spPr><c:trendlineType val=`"linear`"/><c:dispRSqr val=`"1`"/><c:dispEq val=`"1`"/></c:trendline><c:xVal><c:numRef><c:f>$xFormula</c:f></c:numRef></c:xVal><c:yVal><c:numRef><c:f>$yFormula</c:f></c:numRef></c:yVal></c:ser><c:axId val=`"102401`"/><c:axId val=`"102402`"/></c:scatterChart><c:valAx><c:axId val=`"102401`"/><c:scaling><c:orientation val=`"minMax`"/></c:scaling><c:delete val=`"0`"/><c:axPos val=`"b`"/><c:title>$xTitleXml<c:layout/><c:overlay val=`"0`"/></c:title><c:numFmt formatCode=`"General`" sourceLinked=`"1`"/><c:majorTickMark val=`"out`"/><c:minorTickMark val=`"none`"/><c:tickLblPos val=`"nextTo`"/><c:crossAx val=`"102402`"/><c:crosses val=`"autoZero`"/><c:crossBetween val=`"midCat`"/></c:valAx><c:valAx><c:axId val=`"102402`"/><c:scaling><c:orientation val=`"minMax`"/></c:scaling><c:delete val=`"0`"/><c:axPos val=`"l`"/><c:title>$yTitleXml<c:layout/><c:overlay val=`"0`"/></c:title><c:numFmt formatCode=`"0.00`" sourceLinked=`"0`"/><c:majorTickMark val=`"out`"/><c:minorTickMark val=`"none`"/><c:tickLblPos val=`"nextTo`"/><c:crossAx val=`"102401`"/><c:crosses val=`"autoZero`"/><c:crossBetween val=`"midCat`"/></c:valAx></c:plotArea><c:legend><c:legendPos val=`"r`"/><c:layout/><c:overlay val=`"0`"/></c:legend><c:plotVisOnly val=`"1`"/><c:dispBlanksAs val=`"gap`"/></c:chart><c:printSettings><c:headerFooter/><c:pageMargins b=`"0.75`" l=`"0.7`" r=`"0.7`" t=`"0.75`" header=`"0.3`" footer=`"0.3`"/><c:pageSetup/></c:printSettings></c:chartSpace>"
}

function New-CaseDesignText {
  return "实验对象为量子点免疫层析试剂卡及低值/高值样本。实验因素包括反应温度（17、20、23、27、30℃）、样本浓度（低值、高值）和试剂卡工艺（工艺1、工艺2、工艺3）。实验效应采用仪器输出的 T、C、T/C，以及本次确认纳入分析的 Data/数据 起始峰图指定位置原始光信号值。分组：工艺1为对照组，工艺2和工艺3为实验组。重复：每个浓度、温度、工艺组合测试 2 个重复。测试顺序：先测低值样本，再测高值样本；每个浓度内从 17℃ 到 30℃；每个温度内按工艺1、工艺2、工艺3；每个工艺连续测试 2 个重复。随机原则：本次按固定低温到高温和工艺顺序测试，未随机，草稿中标注该顺序以便复核。对照原则：工艺1作为对照，工艺2和工艺3与工艺1比较。重复原则：每组合 2 个重复，重复评价方式未填写。平衡原则：两个浓度、五个温度、三个工艺均为 2 个重复，设计保持均衡。经济原则：共 60 张卡，覆盖主要因素组合。弹性原则：材料余量、失败重测预案未填写。"
}

function New-FixedWidthRow {
  param(
    [Parameter(Mandatory = $true)][int]$Columns,
    [object[]]$Values = @()
  )

  $row = New-Object object[] $Columns
  for ($i = 0; $i -lt $Columns; $i++) {
    $row[$i] = ""
  }
  for ($i = 0; $i -lt $Values.Count -and $i -lt $Columns; $i++) {
    $row[$i] = $Values[$i]
  }
  return ,$row
}

function New-HomeRows {
  param(
    [Parameter(Mandatory = $true)][string]$SourceCsvName,
    [Parameter(Mandatory = $true)][int]$ProjectNumber,
    [AllowEmptyCollection()]
    [Parameter(Mandatory = $true)][int[]]$SignalPosition,
    [Parameter(Mandatory = $true)][string]$MappingSource,
    [object[]]$MappingColumns = @()
  )

  $signalText = if ($SignalPosition.Count -gt 0) {
    "已确认加入位置" + (($SignalPosition | ForEach-Object { [string]$_ }) -join "、") + "信号值"
  } else {
    "未加入位置光信号值列"
  }

  $isPresetCase = ($MappingSource -eq "case-20260609110536")
  $mappingColumnText = if ($MappingColumns.Count -gt 0) {
    ($MappingColumns | ForEach-Object { [string]$_ }) -join "、"
  } else {
    "未提供额外映射列"
  }
  $defaultDesign = if ($isPresetCase) { New-CaseDesignText } else { "完整实验设计未填写；草稿只根据已确认的 NO 映射生成附表数据。" }
  $homeMaxColumns = 14
  $homeRows = [System.Collections.Generic.List[object]]::new()
  $titleRows = [System.Collections.Generic.List[int]]::new()
  $labelRows = [System.Collections.Generic.List[int]]::new()
  $tableRanges = [System.Collections.Generic.List[object]]::new()
  $merges = [System.Collections.Generic.List[string]]::new()
  $resultChartInfo = $null

  function Add-HomeRow {
    param([object[]]$Values = @())
    $homeRows.Add((New-FixedWidthRow -Columns $homeMaxColumns -Values $Values))
    return $homeRows.Count
  }

  function Add-VariableHomeRow {
    param([object[]]$Values = @())
    $homeRows.Add([object[]]$Values)
    return $homeRows.Count
  }

  function Add-SectionTitle {
    param([string]$Title)
    $rowNumber = Add-HomeRow -Values @($Title)
    $titleRows.Add($rowNumber)
  }

  function Add-ContentLabel {
    param([string]$Label)
    if ($Label.Trim() -notmatch "[:：]$") {
      $Label = "$Label："
    }
    $rowNumber = Add-HomeRow -Values @("", $Label.Trim())
    $labelRows.Add($rowNumber)
  }

  function Add-IndentedSentenceLine {
    param(
      [string]$Text,
      [int]$StartColumn = 3
    )
    if ($null -eq $Text -or $Text.Trim() -eq "") { $Text = "未填写" }
    $values = New-Object object[] $StartColumn
    for ($i = 0; $i -lt $StartColumn; $i++) { $values[$i] = "" }
    $values[$StartColumn - 1] = $Text.Trim()
    Add-VariableHomeRow -Values $values | Out-Null
  }

  function Add-SentenceLine {
    param([string]$Text)
    if ($null -eq $Text -or $Text.Trim() -eq "") { $Text = "未填写" }
    Add-VariableHomeRow -Values @("", $Text.Trim()) | Out-Null
  }

  function Add-SentenceBlock {
    param([string]$Text)
    if ($null -eq $Text -or $Text.Trim() -eq "") {
      Add-SentenceLine -Text "未填写"
      return
    }
    $parts = [regex]::Split($Text.Trim(), "(?<=[。！？!?])")
    $hasPart = $false
    foreach ($part in $parts) {
      $sentence = $part.Trim()
      if ($sentence -eq "") { continue }
      $hasPart = $true
      Add-SentenceLine -Text $sentence
    }
    if (-not $hasPart) {
      Add-SentenceLine -Text $Text.Trim()
    }
  }

  function Add-IndentedSentenceBlock {
    param([string]$Text)
    if ($null -eq $Text -or $Text.Trim() -eq "") {
      Add-IndentedSentenceLine -Text "未填写"
      return
    }
    $parts = [regex]::Split($Text.Trim(), "(?<=[。！？!?])")
    $hasPart = $false
    foreach ($part in $parts) {
      $sentence = $part.Trim()
      if ($sentence -eq "") { continue }
      $hasPart = $true
      Add-IndentedSentenceLine -Text $sentence
    }
    if (-not $hasPart) {
      Add-IndentedSentenceLine -Text $Text.Trim()
    }
  }

  function Add-LabelledText {
    param(
      [string]$Label,
      [string]$Text
    )
    Add-ContentLabel -Label $Label
    Add-IndentedSentenceBlock -Text $Text
  }

  function Add-MergedContent {
    param(
      [string]$Text,
      [int]$StartColumn = 2,
      [int]$EndColumn = 9
    )
    $values = New-Object object[] $EndColumn
    for ($i = 0; $i -lt $EndColumn; $i++) { $values[$i] = "" }
    $values[$StartColumn - 1] = $Text
    $rowNumber = Add-HomeRow -Values $values
    $merges.Add("$(Get-ColName $StartColumn)$($rowNumber):$(Get-ColName $EndColumn)$($rowNumber)")
  }

  function Convert-HomeTableRowValues {
    param(
      [object[]]$Header,
      [object[]]$BodyRow
    )

    $numericHeaders = @("NO", "编号", "物料使用", "实验组编号", "重复编号")
    $values = @()
    for ($i = 0; $i -lt $Header.Count; $i++) {
      $value = if ($i -lt $BodyRow.Count) { $BodyRow[$i] } else { "" }
      if ($numericHeaders -contains ([string]$Header[$i])) {
        $values += ConvertTo-NumberIfPossible -Value $value
      } else {
        $values += $value
      }
    }
    return ,$values
  }

  function Get-NormalizedColumnSpans {
    param(
      [int]$ColumnCount,
      [int[]]$ColumnSpans = @()
    )
    $spans = @()
    for ($i = 0; $i -lt $ColumnCount; $i++) {
      $span = if ($i -lt $ColumnSpans.Count -and $ColumnSpans[$i] -gt 0) { $ColumnSpans[$i] } else { 1 }
      $spans += $span
    }
    return ,$spans
  }

  function Convert-LogicalRowToPhysicalValues {
    param(
      [object[]]$Values,
      [int[]]$ColumnSpans
    )
    $physicalValues = @()
    for ($i = 0; $i -lt $ColumnSpans.Count; $i++) {
      $value = if ($i -lt $Values.Count) { $Values[$i] } else { "" }
      $physicalValues += $value
      for ($spanIndex = 2; $spanIndex -le $ColumnSpans[$i]; $spanIndex++) {
        $physicalValues += ""
      }
    }
    return ,$physicalValues
  }

  function Add-ColumnSpanMerges {
    param(
      [int]$RowNumber,
      [int]$StartColumn,
      [int[]]$ColumnSpans
    )
    $currentColumn = $StartColumn
    foreach ($span in $ColumnSpans) {
      if ($span -gt 1) {
        $endColumn = $currentColumn + $span - 1
        $merges.Add("$(Get-ColName $currentColumn)$($RowNumber):$(Get-ColName $endColumn)$($RowNumber)")
      }
      $currentColumn += $span
    }
  }

  function Add-HomeTable {
    param(
      [object[]]$Header,
      [object[]]$BodyRows,
      [int]$StartColumn = 2,
      [int[]]$ColumnSpans = @(),
      [int[]]$ColumnStyleIds = @()
    )
    $spans = Get-NormalizedColumnSpans -ColumnCount $Header.Count -ColumnSpans $ColumnSpans
    $prefix = @()
    for ($i = 1; $i -lt $StartColumn; $i++) { $prefix += "" }
    $tableStart = Add-HomeRow -Values ($prefix + (Convert-LogicalRowToPhysicalValues -Values $Header -ColumnSpans $spans))
    Add-ColumnSpanMerges -RowNumber $tableStart -StartColumn $StartColumn -ColumnSpans $spans
    foreach ($bodyRow in $BodyRows) {
      $rowValues = Convert-HomeTableRowValues -Header $Header -BodyRow ([object[]]$bodyRow)
      $rowNumber = Add-HomeRow -Values ($prefix + (Convert-LogicalRowToPhysicalValues -Values $rowValues -ColumnSpans $spans))
      Add-ColumnSpanMerges -RowNumber $rowNumber -StartColumn $StartColumn -ColumnSpans $spans
    }
    $physicalColumnCount = 0
    foreach ($span in $spans) { $physicalColumnCount += $span }
    $columnStyles = @{}
    $currentColumn = $StartColumn
    for ($i = 0; $i -lt $spans.Count; $i++) {
      $styleId = if ($i -lt $ColumnStyleIds.Count) { $ColumnStyleIds[$i] } else { 0 }
      if ($styleId -gt 0) {
        for ($spanIndex = 0; $spanIndex -lt $spans[$i]; $spanIndex++) {
          $columnStyles[$currentColumn + $spanIndex] = $styleId
        }
      }
      $currentColumn += $spans[$i]
    }
    $tableRanges.Add([pscustomobject]@{
      top = $tableStart
      bottom = $homeRows.Count
      left = $StartColumn
      right = $StartColumn + $physicalColumnCount - 1
      column_styles = $columnStyles
    })
  }

  function Add-HomeMergedTable {
    param(
      [object[]]$Header,
      [object[]]$BodyRows,
      [int]$StartColumn = 2,
      [int]$ValueStartColumn = 3,
      [int]$ValueEndColumn = 9
    )
    function Get-MergeEndColumn {
      param([object]$Value)
      $textLength = ([string]$Value).Length
      if ($textLength -le 18) {
        return [Math]::Min($ValueStartColumn + 2, $ValueEndColumn)
      }
      if ($textLength -le 35) {
        return [Math]::Min($ValueStartColumn + 4, $ValueEndColumn)
      }
      return $ValueEndColumn
    }

    $prefix = @()
    for ($i = 1; $i -lt $StartColumn; $i++) { $prefix += "" }
    $headerValues = $prefix + $Header
    while ($headerValues.Count -lt $ValueEndColumn) { $headerValues += "" }
    $tableStart = Add-HomeRow -Values $headerValues
    if ($ValueEndColumn -gt $ValueStartColumn) {
      $merges.Add("$(Get-ColName $ValueStartColumn)$($tableStart):$(Get-ColName $ValueEndColumn)$($tableStart)")
    }
    foreach ($bodyRow in $BodyRows) {
      $values = New-Object object[] $ValueEndColumn
      for ($i = 0; $i -lt $ValueEndColumn; $i++) { $values[$i] = "" }
      $values[$StartColumn - 1] = $bodyRow[0]
      $values[$ValueStartColumn - 1] = $bodyRow[1]
      $rowNumber = Add-HomeRow -Values $values
      $rowValueEndColumn = Get-MergeEndColumn -Value $bodyRow[1]
      if ($rowValueEndColumn -gt $ValueStartColumn) {
        $merges.Add("$(Get-ColName $ValueStartColumn)$($rowNumber):$(Get-ColName $rowValueEndColumn)$($rowNumber)")
      }
    }
    $tableRanges.Add([pscustomobject]@{
      top = $tableStart
      bottom = $homeRows.Count
      left = $StartColumn
      right = $ValueEndColumn
    })
  }

  function Add-LabelledTable {
    param(
      [string]$Label,
      [object[]]$Header,
      [object[]]$BodyRows,
      [int[]]$ColumnSpans = @(),
      [int[]]$ColumnStyleIds = @()
    )
    Add-ContentLabel -Label $Label
    Add-HomeTable -Header $Header -BodyRows $BodyRows -StartColumn 3 -ColumnSpans $ColumnSpans -ColumnStyleIds $ColumnStyleIds
  }

  function Add-DirectTable {
    param(
      [object[]]$Header,
      [object[]]$BodyRows,
      [int[]]$ColumnSpans = @(),
      [int[]]$ColumnStyleIds = @()
    )
    Add-HomeTable -Header $Header -BodyRows $BodyRows -StartColumn 2 -ColumnSpans $ColumnSpans -ColumnStyleIds $ColumnStyleIds
  }

  function Add-LabelledMergedTable {
    param(
      [string]$Label,
      [object[]]$Header,
      [object[]]$BodyRows
    )
    Add-ContentLabel -Label $Label
    Add-HomeMergedTable -Header $Header -BodyRows $BodyRows -StartColumn 3 -ValueStartColumn 4 -ValueEndColumn 9
  }

  Add-SectionTitle -Title "1.试验名称"
  Add-SentenceBlock -Text $(if ($ExperimentName) { $ExperimentName } else { "量子点免疫层析读数仪数据整理（草稿）" })
  Add-SectionTitle -Title "2.实验时间"
  Add-SentenceBlock -Text $(if ($ExperimentDate) { $ExperimentDate } else { "未填写" })
  Add-LabelledText -Label "原始数据文件" -Text $SourceCsvName

  Add-SectionTitle -Title "3.试验背景和目的"
  if ($Purpose) {
    Add-SentenceBlock -Text $Purpose
  } else {
    Add-LabelledText -Label "试验背景" -Text "未填写"
    Add-LabelledText -Label "试验目的" -Text "按已确认的 NO 映射整理读数仪数据，记录 T、C、T/C 和已确认的位置光信号值。"
  }

  Add-SectionTitle -Title "4.试验原理"
  Add-SentenceBlock -Text $(if ($Principle) { $Principle } else { "未填写。" })
  Add-LabelledText -Label "数据来源" -Text "仪器已输出 T、C 和 T/C；本次按已确认规则提取 Data/数据 起始峰图指定位置原始光信号值。"

  Add-SectionTitle -Title "5.实验材料"
  if ($Materials) {
    Add-LabelledMergedTable -Label "用户输入材料说明" -Header @("项目", "内容") -BodyRows @(@("用户输入材料说明", $Materials))
  }
  if ($isPresetCase) {
    Add-DirectTable -Header @("物料使用", "名称", "批号") -ColumnSpans @(1, 4, 2) -BodyRows @(
      @("1", "量子点免疫层析试剂卡-工艺1", "未填写"),
      @("2", "量子点免疫层析试剂卡-工艺2", "未填写"),
      @("3", "量子点免疫层析试剂卡-工艺3", "未填写"),
      @("4", "低值样本", "未填写"),
      @("5", "高值样本", "未填写"),
      @("6", "量子点免疫荧光读数仪", "未填写"),
      @("7", "其他实验材料", "未填写")
    )
  } else {
    Add-DirectTable -Header @("物料使用", "名称", "批号") -ColumnSpans @(1, 4, 2) -BodyRows @(
      @("1", "量子点免疫层析试剂卡", "未填写"),
      @("2", "被测样本", "未填写"),
      @("3", "样本处理试剂或稀释液", "未填写"),
      @("4", "量子点免疫荧光读数仪", "未填写"),
      @("5", "其他实验材料", "未填写")
    )
  }

  Add-SectionTitle -Title "6.实验设计"
  if ($DesignText) {
    Add-LabelledText -Label "实验设计说明" -Text $DesignText
  }
  if ($isPresetCase) {
    Add-LabelledText -Label "实验对象" -Text "量子点免疫层析试剂卡及低值/高值样本。"
    Add-LabelledTable -Label "实验因素和水平" -Header @("实验因素", "水平1", "水平2", "水平3", "水平4", "水平5") -ColumnSpans @(2, 1, 1, 1, 1, 1) -BodyRows @(
      @("反应温度（℃）", 17, 20, 23, 27, 30),
      @("样本浓度", "低值", "高值", "\", "\", "\"),
      @("试剂卡工艺", "工艺1", "工艺2", "工艺3", "\", "\")
    )
    Add-IndentedSentenceLine -Text "每个条件测试2个重复，实验体积为5*2*3*2=60，一共60个测试。"
    Add-LabelledText -Label "实验效应" -Text "采用仪器输出的 T、C、T/C，以及本次确认纳入分析的 Data/数据 起始峰图指定位置原始光信号值。"
    Add-LabelledText -Label "分组" -Text "工艺1为对照组，工艺2和工艺3为实验组。"

    Add-LabelledTable -Label "测试顺序和实验组" -Header @("实验组编号", "样本浓度", "反应温度", "工艺顺序", "重复", "NO范围", "补充说明") -ColumnSpans @(1, 1, 1, 2, 2, 1, 4) -BodyRows @(
      @("1", "低值", "17℃", "工艺1→工艺2→工艺3", "每工艺2个重复", "NO.1-6", "工艺1为对照；工艺2/3为实验组"),
      @("2", "低值", "20℃", "工艺1→工艺2→工艺3", "每工艺2个重复", "NO.7-12", "低温到高温测试"),
      @("3", "低值", "23℃", "工艺1→工艺2→工艺3", "每工艺2个重复", "NO.13-18", "低值样本先测完"),
      @("4", "低值", "27℃", "工艺1→工艺2→工艺3", "每工艺2个重复", "NO.19-24", "与原始数据按NO匹配"),
      @("5", "低值", "30℃", "工艺1→工艺2→工艺3", "每工艺2个重复", "NO.25-30", "与原始数据按NO匹配"),
      @("6", "高值", "17℃", "工艺1→工艺2→工艺3", "每工艺2个重复", "NO.31-36", "高值样本后测试"),
      @("7", "高值", "20℃", "工艺1→工艺2→工艺3", "每工艺2个重复", "NO.37-42", "低温到高温测试"),
      @("8", "高值", "23℃", "工艺1→工艺2→工艺3", "每工艺2个重复", "NO.43-48", "与原始数据按NO匹配"),
      @("9", "高值", "27℃", "工艺1→工艺2→工艺3", "每工艺2个重复", "NO.49-54", "与原始数据按NO匹配"),
      @("10", "高值", "30℃", "工艺1→工艺2→工艺3", "每工艺2个重复", "NO.55-60", "NO.60为最后一次测试")
    )
  } else {
    Add-LabelledText -Label "映射字段" -Text $mappingColumnText
    Add-LabelledText -Label "实验效应" -Text "采用仪器输出的 T、C、T/C，以及本次确认纳入分析的 Data/数据 起始峰图指定位置原始光信号值。"
    Add-LabelledText -Label "实验分组" -Text "按 DesignMappingPath 中已确认的映射列记录；未在映射中出现的分组信息不擅自推断。"
    Add-LabelledText -Label "测试顺序和实验组" -Text "按 DesignMappingPath 中 NO 升序和已确认映射列记录；详细逐卡条件见处理好的数据。"
  }

  Add-LabelledTable -Label "记录和分析的实验效应" -Header @("编号", "实验效应", "数据来源", "是否纳入本次分析", "说明") -ColumnSpans @(1, 2, 2, 2, 4) -BodyRows @(
    @("1", "T", "仪器输出 T$ProjectNumber", "是", "直接取用，不额外处理"),
    @("2", "C", "仪器输出 C$ProjectNumber", "是", "直接取用，不额外处理"),
    @("3", "T/C", "仪器输出 T/C", "是", "直接取用，不额外处理"),
    @("4", "位置光信号值", "Data/数据起始峰图已确认位置", $(if ($SignalPosition.Count -gt 0) { "是" } else { "否" }), $signalText),
    @("5", "结果值", "仪器结果字段", "否", "本例一般不纳入分析")
  )

  if ($isPresetCase) {
    Add-LabelledMergedTable -Label "实验设计六原则" -Header @("实验设计原则", "本次记录") -BodyRows @(
      @("随机原则", "本次按低值到高值、低温到高温、工艺1到工艺3的固定顺序测试，未随机；该顺序已记录用于复核。"),
      @("对照原则", "工艺1为对照组，工艺2和工艺3为实验组。"),
      @("重复原则", "每个浓度/温度/工艺组合测试2个重复。"),
      @("平衡原则", "两个样本浓度、五个温度、三种工艺均保持2个重复。"),
      @("经济原则", "共60张卡覆盖主要因素组合。"),
      @("弹性原则", "失败重测预案、材料余量和异常处理未填写。")
    )
  } else {
    Add-LabelledText -Label "实验设计原则说明" -Text "本次草稿不自动套用温度/工艺样例的六原则内容；如需完整结构化设计记录，请补充实验组、对照组、随机/重复/平衡等设计信息。"
  }

  Add-SectionTitle -Title "7.实验汇总与下一步计划"
  if ($SummaryPlan) {
    Add-LabelledText -Label "结果汇总和下一步计划" -Text $SummaryPlan
  } else {
    Add-LabelledText -Label "最终结果" -Text "未填写。"
    Add-LabelledText -Label "最重要结论性数据" -Text "未填写。"
    Add-LabelledText -Label "下一步计划" -Text "未填写。"
  }

  Add-SectionTitle -Title "8.实验原理引证或推测"
  Add-LabelledText -Label "实验原理引证" -Text $(if ($PrincipleInference) { $PrincipleInference } else { "未填写" })
  Add-LabelledText -Label "本次推测或规律" -Text $(if ($PrincipleInference) { $PrincipleInference } else { "未填写" })

  Add-SectionTitle -Title "9.实验结果"
  Add-LabelledText -Label "实验结果说明" -Text $(if ($ResultText) { $ResultText } else { "详见附表：处理好的数据。重复测试平均值和精密性详见附表统计区。组别汇总：未填写。质控判定：未填写。结论性分析：未填写。" })
  if ($isPresetCase) {
    Add-SentenceLine -Text "数据描述：高值样本、工艺2条件下，反应温度与T/C平均值之间的关系。实验因素为反应温度，实验效应为T/C，数据来源为处理好的数据中重复测试平均值。"
    $resultTableTop = $homeRows.Count + 1
    Add-DirectTable -Header @("反应温度", "样本浓度", "工艺", "T/C") -ColumnStyleIds @(6, 0, 0, 7) -BodyRows @(
      @((New-FormulaValue -Formula "'处理好的数据'!D35"), "高值", "工艺2", (New-FormulaValue -Formula "'处理好的数据'!N35")),
      @((New-FormulaValue -Formula "'处理好的数据'!D41"), "高值", "工艺2", (New-FormulaValue -Formula "'处理好的数据'!N41")),
      @((New-FormulaValue -Formula "'处理好的数据'!D47"), "高值", "工艺2", (New-FormulaValue -Formula "'处理好的数据'!N47")),
      @((New-FormulaValue -Formula "'处理好的数据'!D53"), "高值", "工艺2", (New-FormulaValue -Formula "'处理好的数据'!N53")),
      @((New-FormulaValue -Formula "'处理好的数据'!D59"), "高值", "工艺2", (New-FormulaValue -Formula "'处理好的数据'!N59"))
    )
    $resultTableBottom = $homeRows.Count
    $xStart = $resultTableTop + 1
    $xFormula = "'主页'!" + '$B$' + $xStart + ':$B$' + $resultTableBottom
    $yFormula = "'主页'!" + '$E$' + $xStart + ':$E$' + $resultTableBottom
    $resultChartInfo = [pscustomobject]@{
      title = "工艺2高值T/C与反应温度之间的关系"
      x_axis_title = "反应温度"
      y_axis_title = "T/C"
      x_formula = $xFormula
      y_formula = $yFormula
      from_col = 1
      from_row = $homeRows.Count + 2
      to_col = 8
      to_row = $homeRows.Count + 20
    }
    for ($blankIndex = 0; $blankIndex -lt 18; $blankIndex++) {
      Add-HomeRow -Values @() | Out-Null
    }
  }
  Add-LabelledTable -Label "附表说明" -Header @("附表", "内容", "边界") -ColumnSpans @(2, 4, 5) -BodyRows @(
    @("原始数据", "被分析的读数仪CSV完整导出", "保持与原始数据完全一致"),
    @("处理好的数据", "NO、实验条件、T、C、T/C、已确认位置光信号值、重复平均值和精密性", "只做字段提取、NO匹配和已确认重复描述性统计")
  )

  if ($DraftAssumptions) {
    Add-LabelledText -Label "草稿说明" -Text $DraftAssumptions
  } else {
    Add-LabelledText -Label "草稿说明" -Text "本草稿使用项目$ProjectNumber 的 T、C 和 T/C 字段；T、C、T/C 直接取仪器写明数据，不额外处理；$signalText；设计映射来源：$MappingSource。"
    Add-LabelledText -Label "仍需填写" -Text "实验时间、实验人员、仪器编号、试剂批号、样本编号、下一步计划等。"
  }

  return [pscustomobject]@{
    rows = $homeRows
    merges = @($merges)
    title_rows = @($titleRows)
    label_rows = @($labelRows)
    table_ranges = @($tableRanges)
    chart_info = $resultChartInfo
  }
}

if (($DesignMappingPreset -eq "") -and ($DesignMappingPath -eq "")) {
  throw "必须提供 DesignMappingPreset 或 DesignMappingPath，确保 NO 与实验设计完全匹配。"
}
if ($DesignMappingPreset -ne "" -and $DesignMappingPreset -ne "case-20260609110536") {
  throw "未知 DesignMappingPreset：$DesignMappingPreset"
}
if ($SignalPosition.Count -gt 0 -and $NoSignalPosition) {
  throw "SignalPosition 和 NoSignalPosition 只能二选一：需要位置光信号值时传入 -SignalPosition；已确认不需要时传入 -NoSignalPosition。"
}
if ($SignalPosition.Count -eq 0 -and -not $NoSignalPosition) {
  throw "必须明确位置光信号值决策：需要时传入 -SignalPosition；已确认不需要时传入 -NoSignalPosition。"
}

$resolvedCsvPath = (Resolve-Path -LiteralPath $Path).Path
if ($OutPath -eq "") {
  $outDir = Join-Path (Get-Location).Path "work\generated"
  [System.IO.Directory]::CreateDirectory($outDir) | Out-Null
  $sourceBase = [System.IO.Path]::GetFileNameWithoutExtension($resolvedCsvPath)
  $OutPath = Join-Path $outDir ("experiment_record_{0}_draft.xlsx" -f $sourceBase)
} else {
  $outDir = Split-Path -Parent $OutPath
  if ($outDir -ne "") { [System.IO.Directory]::CreateDirectory($outDir) | Out-Null }
}

$decoded = Read-CsvText -LiteralPath $resolvedCsvPath -RequiredHeaders @("NO")
$rawRows = Parse-CsvRows -Text $decoded.text
if ($rawRows.Count -lt 2) { throw "读数仪 CSV 至少需要表头和一行数据。" }

$header = [string[]]($rawRows[0])
$noIndex = Get-NoHeaderIndex -Header $header
$tIndex = Get-RequiredHeaderIndex -Header $header -Name ("T$ProjectNumber")
$cIndex = Get-RequiredHeaderIndex -Header $header -Name ("C$ProjectNumber")
$resultIndex = Get-RequiredHeaderIndexAny -Header $header -Names @(("结果$ProjectNumber"), ("Result$ProjectNumber"))
$tcIndex = Get-RequiredHeaderIndex -Header $header -Name "T/C" -Start ($resultIndex + 1)
$profileIndex = Get-RawProfileStartIndex -Header $header

$dataRows = [System.Collections.Generic.List[object]]::new()
for ($i = 1; $i -lt $rawRows.Count; $i++) {
  $dataRows.Add($rawRows[$i])
}

$rowByNo = @{}
foreach ($rowObject in $dataRows) {
  $row = [string[]]($rowObject)
  $no = [int](ConvertTo-NumberIfPossible -Value $row[$noIndex])
  if ($rowByNo.ContainsKey($no)) { throw "原始数据存在重复 NO：$no" }
  $rowByNo[$no] = $row
}

$mapping = if ($DesignMappingPreset -eq "case-20260609110536") {
  New-Case20260609110536Mapping
} else {
  $resolvedMappingPath = (Resolve-Path -LiteralPath $DesignMappingPath).Path
  Read-DesignMappingCsv -LiteralPath $resolvedMappingPath
}

$missingNos = @()
foreach ($no in @($rowByNo.Keys | Sort-Object)) {
  if (-not $mapping.map.ContainsKey([int]$no)) { $missingNos += $no }
}
if ($missingNos.Count -gt 0) {
  throw "设计映射缺少以下原始数据 NO：$($missingNos -join ', ')"
}

$extraNos = @()
foreach ($no in @($mapping.map.Keys | Sort-Object)) {
  if (-not $rowByNo.ContainsKey([int]$no)) { $extraNos += $no }
}
if ($extraNos.Count -gt 0) {
  throw "设计映射包含原始数据中不存在的 NO：$($extraNos -join ', ')"
}

$processedRows = [System.Collections.Generic.List[object]]::new()
$processedDataRows = [System.Collections.Generic.List[object]]::new()
$baseProcessedHeader = @("NO") + @($mapping.columns) + @("T", "C", "T/C")
foreach ($position in $SignalPosition) {
  $baseProcessedHeader += "位置$position" + "信号值"
}

foreach ($no in @($rowByNo.Keys | Sort-Object)) {
  $intNo = [int]$no
  $row = [string[]]($rowByNo[$intNo])
  $condition = $mapping.map[$intNo]
  $values = @($intNo)
  foreach ($column in $mapping.columns) {
    $values += $condition[$column]
  }
  $values += ConvertTo-NumberIfPossible -Value $row[$tIndex]
  $values += ConvertTo-NumberIfPossible -Value $row[$cIndex]
  $values += ConvertTo-NumberIfPossible -Value $row[$tcIndex]
  foreach ($position in $SignalPosition) {
    $values += Get-PositionSignalValue -Row $row -ProfileIndex $profileIndex -Position $position -No $intNo
  }
  $processedDataRows.Add([object[]]$values)
}

$metricNames = @("T", "C", "T/C")
foreach ($position in $SignalPosition) {
  $metricNames += "位置$position" + "信号值"
}
$metricCount = $metricNames.Count
$averageStartColumn = $baseProcessedHeader.Count + 1
$precisionStartColumn = $averageStartColumn + $metricCount
$processedColumnCount = $baseProcessedHeader.Count + ($metricCount * 2)

$processedHeader = @($baseProcessedHeader)
for ($i = 0; $i -lt $metricCount; $i++) {
  $processedHeader += if ($i -eq 0) { "平均值" } else { "" }
}
for ($i = 0; $i -lt $metricCount; $i++) {
  $processedHeader += if ($i -eq 0) { "精密性" } else { "" }
}
$processedRows.Add([object[]]$processedHeader)

$processedSubHeader = @()
for ($i = 0; $i -lt $baseProcessedHeader.Count; $i++) {
  $processedSubHeader += $baseProcessedHeader[$i]
}
foreach ($metricName in $metricNames) { $processedSubHeader += $metricName }
foreach ($metricName in $metricNames) { $processedSubHeader += $metricName }
$processedRows.Add([object[]]$processedSubHeader)

$baseMetricColumnByName = @{}
for ($i = 0; $i -lt $baseProcessedHeader.Count; $i++) {
  $baseMetricColumnByName[[string]$baseProcessedHeader[$i]] = $i + 1
}

$groupColumnNames = @($mapping.columns | Where-Object { $_ -notmatch "重复" -and $_ -ne "实验条件" })
if ($groupColumnNames.Count -eq 0) {
  $groupColumnNames = @($mapping.columns | Where-Object { $_ -notmatch "重复" })
}
$hasRepeatColumn = @($mapping.columns | Where-Object { $_ -match "重复" }).Count -gt 0
$dataGroupByKey = @{}
$groupKeySeparator = [string]([char]0x001F)
for ($i = 0; $i -lt $processedDataRows.Count; $i++) {
  $dataRow = [object[]]$processedDataRows[$i]
  $keyParts = @()
  foreach ($groupColumnName in $groupColumnNames) {
    $columnOffset = [array]::IndexOf($mapping.columns, $groupColumnName)
    if ($columnOffset -ge 0) {
      $keyParts += [string]$dataRow[$columnOffset + 1]
    }
  }
  $key = $keyParts -join $groupKeySeparator
  if (-not $dataGroupByKey.ContainsKey($key)) {
    $dataGroupByKey[$key] = [System.Collections.Generic.List[int]]::new()
  }
  $dataGroupByKey[$key].Add($i)
}

$groupIndexesByFirstDataIndex = @{}
if ($hasRepeatColumn) {
  foreach ($key in $dataGroupByKey.Keys) {
    $indexes = @($dataGroupByKey[$key])
    if ($indexes.Count -gt 1) {
      $groupIndexesByFirstDataIndex[[int]$indexes[0]] = $indexes
    }
  }
}

function Get-FormulaArgument {
  param(
    [int[]]$DataIndexes,
    [int]$ColumnNumber,
    [int]$DataStartRow = 3
  )

  $rows = @($DataIndexes | Sort-Object)
  $columnName = Get-ColName $ColumnNumber
  $firstWorksheetRow = $DataStartRow + [int]$rows[0]
  $lastWorksheetRow = $DataStartRow + [int]$rows[$rows.Count - 1]
  $isContiguous = $true
  for ($i = 1; $i -lt $rows.Count; $i++) {
    if (($rows[$i] - $rows[$i - 1]) -ne 1) {
      $isContiguous = $false
      break
    }
  }
  if ($isContiguous) {
    return "$columnName$firstWorksheetRow`:$columnName$lastWorksheetRow"
  }
  return (($rows | ForEach-Object { "$columnName$($DataStartRow + [int]$_)" }) -join ",")
}

for ($i = 0; $i -lt $processedDataRows.Count; $i++) {
  $outputRow = @([object[]]$processedDataRows[$i])
  if ($groupIndexesByFirstDataIndex.ContainsKey([int]$i)) {
    $groupIndexes = [int[]]@($groupIndexesByFirstDataIndex[[int]$i])
    foreach ($metricName in $metricNames) {
      $formulaArgument = Get-FormulaArgument -DataIndexes $groupIndexes -ColumnNumber ([int]$baseMetricColumnByName[$metricName])
      $outputRow += New-FormulaValue -Formula "AVERAGE($formulaArgument)"
    }
    foreach ($metricName in $metricNames) {
      $formulaArgument = Get-FormulaArgument -DataIndexes $groupIndexes -ColumnNumber ([int]$baseMetricColumnByName[$metricName])
      $outputRow += New-FormulaValue -Formula "IFERROR(STDEV.S($formulaArgument)/AVERAGE($formulaArgument),`"`")"
    }
  } else {
    for ($blankIndex = 0; $blankIndex -lt ($metricCount * 2); $blankIndex++) {
      $outputRow += ""
    }
  }
  $processedRows.Add([object[]]$outputRow)
}

$homeSheet = New-HomeRows -SourceCsvName ([System.IO.Path]::GetFileName($resolvedCsvPath)) -ProjectNumber $ProjectNumber -SignalPosition $SignalPosition -MappingSource $mapping.source -MappingColumns $mapping.columns
$homeTitleRows = @{}
foreach ($titleRow in $homeSheet.title_rows) {
  $homeTitleRows[[int]$titleRow] = $true
}
$homeLabelRows = @{}
foreach ($labelRow in $homeSheet.label_rows) {
  $homeLabelRows[[int]$labelRow] = $true
}
$homeTableRanges = @($homeSheet.table_ranges)
$homeChartInfo = $homeSheet.chart_info
$script:homeChartInfo = $homeChartInfo

$rawMaxColumn = 0
foreach ($row in $rawRows) {
  if ($row.Count -gt $rawMaxColumn) { $rawMaxColumn = $row.Count }
}

$processedMerges = @()
if ($metricCount -gt 1) {
  $processedMerges += "$(Get-ColName $averageStartColumn)1:$(Get-ColName ($averageStartColumn + $metricCount - 1))1"
  $processedMerges += "$(Get-ColName $precisionStartColumn)1:$(Get-ColName ($precisionStartColumn + $metricCount - 1))1"
}

$processedStyleByColumn = @{}
foreach ($metricName in $metricNames) {
  $baseColumnNumber = [int]$baseMetricColumnByName[$metricName]
  if ($metricName -eq "T/C") {
    $processedStyleByColumn[$baseColumnNumber] = 7
  } else {
    $processedStyleByColumn[$baseColumnNumber] = 6
  }
}
for ($i = 0; $i -lt $metricCount; $i++) {
  $averageColumnNumber = $averageStartColumn + $i
  $precisionColumnNumber = $precisionStartColumn + $i
  if ($metricNames[$i] -eq "T/C") {
    $processedStyleByColumn[$averageColumnNumber] = 7
  } else {
    $processedStyleByColumn[$averageColumnNumber] = 6
  }
  $processedStyleByColumn[$precisionColumnNumber] = 8
}

$processedConditionalFormattingXml = ""
if ($hasRepeatColumn -and $metricCount -gt 0 -and $processedDataRows.Count -gt 0) {
  $precisionRange = "$(Get-ColName $precisionStartColumn)3:$(Get-ColName ($precisionStartColumn + $metricCount - 1))$($processedRows.Count)"
  $precisionTopLeft = "$(Get-ColName $precisionStartColumn)3"
  $conditionalBuilder = [System.Text.StringBuilder]::new()
  [void]$conditionalBuilder.Append("<conditionalFormatting sqref=`"$precisionRange`">")
  $precisionRules = @(
    [pscustomobject]@{ dxfId = 0; priority = 1; formula = "AND($precisionTopLeft<>`"`",$precisionTopLeft<0.05)" },
    [pscustomobject]@{ dxfId = 1; priority = 2; formula = "AND($precisionTopLeft>=0.05,$precisionTopLeft<0.1)" },
    [pscustomobject]@{ dxfId = 2; priority = 3; formula = "AND($precisionTopLeft>=0.1,$precisionTopLeft<=0.15)" },
    [pscustomobject]@{ dxfId = 3; priority = 4; formula = "$precisionTopLeft>0.15" }
  )
  foreach ($precisionRule in $precisionRules) {
    [void]$conditionalBuilder.Append("<cfRule type=`"expression`" dxfId=`"$($precisionRule.dxfId)`" priority=`"$($precisionRule.priority)`"><formula>$(Escape-XmlText $precisionRule.formula)</formula></cfRule>")
  }
  [void]$conditionalBuilder.Append("</conditionalFormatting>")
  $processedConditionalFormattingXml = $conditionalBuilder.ToString()
}

Add-Type -AssemblyName System.IO.Compression
$created = [DateTime]::UtcNow.ToString("s") + "Z"
$fileStream = [System.IO.File]::Open($OutPath, [System.IO.FileMode]::Create, [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::None)
$zip = [System.IO.Compression.ZipArchive]::new($fileStream, [System.IO.Compression.ZipArchiveMode]::Create)
try {
  Add-ZipText $zip "[Content_Types].xml" '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/><Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/><Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/worksheets/sheet3.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>'
  Add-ZipText $zip "_rels/.rels" '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/><Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/></Relationships>'
  Add-ZipText $zip "docProps/core.xml" "<?xml version=`"1.0`" encoding=`"UTF-8`" standalone=`"yes`"?><cp:coreProperties xmlns:cp=`"http://schemas.openxmlformats.org/package/2006/metadata/core-properties`" xmlns:dc=`"http://purl.org/dc/elements/1.1/`" xmlns:dcterms=`"http://purl.org/dc/terms/`" xmlns:xsi=`"http://www.w3.org/2001/XMLSchema-instance`"><dc:creator>Codex</dc:creator><cp:lastModifiedBy>Codex</cp:lastModifiedBy><dcterms:created xsi:type=`"dcterms:W3CDTF`">$created</dcterms:created><dcterms:modified xsi:type=`"dcterms:W3CDTF`">$created</dcterms:modified></cp:coreProperties>"
  Add-ZipText $zip "docProps/app.xml" '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Application>Codex</Application></Properties>'
  Add-ZipText $zip "xl/workbook.xml" '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="主页" sheetId="1" r:id="rId1"/><sheet name="原始数据" sheetId="2" r:id="rId2"/><sheet name="处理好的数据" sheetId="3" r:id="rId3"/></sheets><calcPr calcMode="auto" fullCalcOnLoad="1" forceFullCalc="1"/></workbook>'
  Add-ZipText $zip "xl/_rels/workbook.xml.rels" '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/><Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet3.xml"/><Relationship Id="rId4" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>'
  Add-ZipText $zip "xl/styles.xml" '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><numFmts count="1"><numFmt numFmtId="164" formatCode="0.0%"/></numFmts><fonts count="3"><font><name val="Microsoft YaHei"/><charset val="134"/><color rgb="FF000000"/><sz val="10"/></font><font><b/><name val="Microsoft YaHei"/><charset val="134"/><color rgb="FF0188FB"/><sz val="11"/></font><font><b/><name val="Microsoft YaHei"/><charset val="134"/><color rgb="FF000000"/><sz val="10"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border><border><left style="thin"><color rgb="FF000000"/></left><right style="thin"><color rgb="FF000000"/></right><top style="thin"><color rgb="FF000000"/></top><bottom style="thin"><color rgb="FF000000"/></bottom><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="9"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyFont="1"><alignment vertical="center"/></xf><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"><alignment vertical="center"/></xf><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyFont="1" applyAlignment="1"><alignment vertical="center"/></xf><xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf><xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center"/></xf><xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1" applyAlignment="1"><alignment vertical="center"/></xf><xf numFmtId="1" fontId="0" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1" applyNumberFormat="1"><alignment horizontal="center" vertical="center"/></xf><xf numFmtId="2" fontId="0" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1" applyNumberFormat="1"><alignment horizontal="center" vertical="center"/></xf><xf numFmtId="164" fontId="0" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1" applyNumberFormat="1"><alignment horizontal="center" vertical="center"/></xf></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles><dxfs count="4"><dxf><font><color rgb="FF006100"/></font><fill><patternFill><bgColor rgb="FFC6EFCE"/></patternFill></fill></dxf><dxf><font><color rgb="FF1F4E79"/></font><fill><patternFill><bgColor rgb="FFBDD7EE"/></patternFill></fill></dxf><dxf><font><color rgb="FF9C6500"/></font><fill><patternFill><bgColor rgb="FFFFEB9C"/></patternFill></fill></dxf><dxf><font><color rgb="FF9C0006"/></font><fill><patternFill><bgColor rgb="FFFFC7CE"/></patternFill></fill></dxf></dxfs></styleSheet>'
  Add-ZipText $zip "xl/worksheets/sheet1.xml" (New-WorksheetXml -Rows $homeSheet.rows -Widths @(@(1, 1, 10.7109)) -Merges $homeSheet.merges -Style {
    param($r, $c, $v)
    if ($c -eq 1 -and $homeTitleRows.ContainsKey([int]$r)) { return 1 }
    if ($c -eq 2 -and $homeLabelRows.ContainsKey([int]$r)) { return 5 }
    foreach ($range in $homeTableRanges) {
      if ($r -ge $range.top -and $r -le $range.bottom -and $c -ge $range.left -and $c -le $range.right) {
        $columnStylesProperty = $range.PSObject.Properties["column_styles"]
        if ($r -gt $range.top -and $null -ne $columnStylesProperty -and $null -ne $columnStylesProperty.Value -and $columnStylesProperty.Value.ContainsKey([int]$c)) {
          return $columnStylesProperty.Value[[int]$c]
        }
        if ($c -eq $range.left) { return 3 }
        return 4
      }
    }
    if ($c -ge 2) { return 2 }
    return 0
  } -DrawingRelId $(if ($null -ne $homeChartInfo) { "rId1" } else { "" }))
  if ($null -ne $homeChartInfo) {
    Add-ZipText $zip "xl/worksheets/_rels/sheet1.xml.rels" (New-WorksheetDrawingRelsXml)
    Add-ZipText $zip "xl/drawings/drawing1.xml" (New-DrawingXml -ChartInfo $homeChartInfo)
    Add-ZipText $zip "xl/drawings/_rels/drawing1.xml.rels" (New-DrawingRelsXml)
    Add-ZipText $zip "xl/charts/chart1.xml" (New-ScatterChartXml -ChartInfo $homeChartInfo)
  }
  Add-ZipText $zip "xl/worksheets/sheet2.xml" (New-WorksheetXml -Rows $rawRows -ForceText)
  Add-ZipText $zip "xl/worksheets/sheet3.xml" (New-WorksheetXml -Rows $processedRows -Widths @(@(1, 1, 8), @(2, 2, 42), @(3, $processedColumnCount, 14)) -Merges $processedMerges -Style {
    param($r, $c, $v)
    if ($r -le 2) { return 3 }
    if ($processedStyleByColumn.ContainsKey([int]$c)) { return $processedStyleByColumn[[int]$c] }
    return 4
  } -AutoFilter "A2:$(Get-ColName $processedRows[0].Count)2" -ConditionalFormattingXml $processedConditionalFormattingXml -FreezeTop)
} finally {
  $zip.Dispose()
  $fileStream.Dispose()
}

[pscustomobject]@{
  status = "draft"
  outPath = (Resolve-Path -LiteralPath $OutPath).Path
  project_number = $ProjectNumber
  design_mapping_source = $mapping.source
  signal_position_decision = if ($SignalPosition.Count -gt 0) { "include" } else { "exclude" }
  signal_positions = $SignalPosition
  raw_rows = $rawRows.Count
  raw_columns = $rawMaxColumn
  processed_rows = $processedRows.Count
  processed_columns = $processedRows[0].Count
  section9_chart = if ($null -ne $homeChartInfo) {
    [pscustomobject]@{
      title = $homeChartInfo.title
      x_formula = $homeChartInfo.x_formula
      y_formula = $homeChartInfo.y_formula
    }
  } else {
    $null
  }
  sheet_order = @("主页", "原始数据", "处理好的数据")
  blocked_outputs = @("组别汇总", "标准曲线", "浓度反算", "质控判定", "第7节最终结论")
} | ConvertTo-Json -Depth 5
