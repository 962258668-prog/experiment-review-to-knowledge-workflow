param(
    [Parameter(Mandatory = $true)]
    [string]$HtmlPath,

    [string]$OutPath,

    [string]$AssetRoot,

    [string]$OnlyMatchingAlt,

    [int64]$MaxBytes = 10485760,

    [switch]$InPlace
)

$ErrorActionPreference = 'Stop'

function Get-MimeType {
    param([string]$Path)

    switch ([System.IO.Path]::GetExtension($Path).ToLowerInvariant()) {
        '.png'  { 'image/png'; break }
        '.jpg'  { 'image/jpeg'; break }
        '.jpeg' { 'image/jpeg'; break }
        '.gif'  { 'image/gif'; break }
        '.webp' { 'image/webp'; break }
        '.svg'  { 'image/svg+xml'; break }
        default { 'application/octet-stream' }
    }
}

function Get-Preview {
    param(
        [string]$Value,
        [int]$Length = 120
    )

    if ($null -eq $Value) { return '' }
    if ($Value.Length -le $Length) { return $Value }
    return $Value.Substring(0, $Length) + '...'
}

function Resolve-ImagePath {
    param(
        [string]$Source,
        [string]$HtmlDirectory,
        [string]$AssetRootDirectory
    )

    $decoded = [Uri]::UnescapeDataString($Source)
    if ($decoded.StartsWith('file://')) {
        return ([Uri]$decoded).LocalPath
    }

    if ([System.IO.Path]::IsPathRooted($decoded)) {
        return $decoded
    }

    if ($AssetRootDirectory) {
        $assetCandidate = Join-Path $AssetRootDirectory $decoded
        if (Test-Path -LiteralPath $assetCandidate) { return $assetCandidate }
    }

    return (Join-Path $HtmlDirectory $decoded)
}

$resolvedHtml = (Resolve-Path -LiteralPath $HtmlPath).Path
$htmlDirectory = Split-Path -Path $resolvedHtml -Parent
$assetRootResolved = $null
if ($AssetRoot) {
    $assetRootResolved = (Resolve-Path -LiteralPath $AssetRoot).Path
}

if ($InPlace) {
    $targetPath = $resolvedHtml
} elseif ($OutPath) {
    $targetPath = $OutPath
} else {
    $base = [System.IO.Path]::GetFileNameWithoutExtension($resolvedHtml)
    $targetPath = Join-Path $htmlDirectory ($base + '.embedded.html')
}

$html = Get-Content -LiteralPath $resolvedHtml -Raw -Encoding UTF8
$summary = New-Object System.Collections.Generic.List[object]
$pattern = '(<img\b[^>]*?\bsrc\s*=\s*["''])([^"'']+)(["''][^>]*>)'

$updated = [regex]::Replace(
    $html,
    $pattern,
    {
        param($match)

        $prefix = $match.Groups[1].Value
        $src = $match.Groups[2].Value
        $suffix = $match.Groups[3].Value
        $fullTag = $match.Value

        if ($src -match '^(data:|https?://)') {
            $summary.Add([pscustomobject]@{ Source = (Get-Preview -Value $src); Status = 'skipped_remote_or_data'; Bytes = 0; Output = (Get-Preview -Value $src) })
            return $match.Value
        }

        if ($OnlyMatchingAlt) {
            $altMatch = [regex]::Match($fullTag, '\balt\s*=\s*["'']([^"'']*)["'']')
            $alt = if ($altMatch.Success) { $altMatch.Groups[1].Value } else { '' }
            if ($alt -notmatch $OnlyMatchingAlt) {
                $summary.Add([pscustomobject]@{ Source = (Get-Preview -Value $src); Status = 'skipped_alt_filter'; Bytes = 0; Output = (Get-Preview -Value $src) })
                return $match.Value
            }
        }

        $imagePath = Resolve-ImagePath -Source $src -HtmlDirectory $htmlDirectory -AssetRootDirectory $assetRootResolved
        if (-not (Test-Path -LiteralPath $imagePath)) {
            $summary.Add([pscustomobject]@{ Source = (Get-Preview -Value $src); Status = 'missing'; Bytes = 0; Output = (Get-Preview -Value $src) })
            return $match.Value
        }

        $item = Get-Item -LiteralPath $imagePath
        if ($item.Length -gt $MaxBytes) {
            $summary.Add([pscustomobject]@{ Source = (Get-Preview -Value $src); Status = 'skipped_too_large'; Bytes = $item.Length; Output = (Get-Preview -Value $src) })
            return $match.Value
        }

        $bytes = [System.IO.File]::ReadAllBytes($item.FullName)
        $mime = Get-MimeType -Path $item.FullName
        $dataUri = 'data:' + $mime + ';base64,' + [Convert]::ToBase64String($bytes)
        $summary.Add([pscustomobject]@{ Source = (Get-Preview -Value $src); Status = 'embedded'; Bytes = $item.Length; Output = (Get-Preview -Value $dataUri) })
        return $prefix + $dataUri + $suffix
    },
    [System.Text.RegularExpressions.RegexOptions]::IgnoreCase -bor [System.Text.RegularExpressions.RegexOptions]::Singleline
)

Set-Content -LiteralPath $targetPath -Value $updated -Encoding UTF8

[pscustomobject]@{
    Input = $resolvedHtml
    Output = (Resolve-Path -LiteralPath $targetPath).Path
    EmbeddedCount = @($summary | Where-Object { $_.Status -eq 'embedded' }).Count
    MissingCount = @($summary | Where-Object { $_.Status -eq 'missing' }).Count
    SkippedCount = @($summary | Where-Object { $_.Status -like 'skipped*' }).Count
    Images = $summary
} | ConvertTo-Json -Depth 5
