# Makes filters\ from build\ (the output of convert_all.ps1) with the list in tools\filters.txt.
# The filters folder is output only: it is deleted and made again.
# Its layout is the filter IDs, so it can be copied as is into a user's EnhanceFilters folder.
#   make_filter_pack.ps1 [-Zip]   (-Zip also writes neeview-enhance-filters.zip: the license files
#                                  at the repository root and the filters folder)
param(
    [switch] $Zip
)
$ErrorActionPreference = 'Stop'
$ws = Split-Path $PSScriptRoot
$from = Join-Path $ws 'build'
$out = Join-Path $ws 'filters'
$list = Join-Path $PSScriptRoot 'filters.txt'

$entries = foreach ($line in [IO.File]::ReadAllLines($list)) {
    $t = $line.Trim()
    if (-not $t -or $t.StartsWith('#')) { continue }
    $parts = $t -split '\s*<-\s*'
    $target = $parts[0]
    $source = if ($parts.Count -gt 1) { $parts[1] } else { $parts[0] }
    $sourcePath = Join-Path $from $source
    if (-not (Test-Path -LiteralPath $sourcePath)) { throw "not found: $source" }
    [pscustomobject]@{ Target = $target; Source = $sourcePath }
}
$dup = $entries | Group-Object Target | Where-Object Count -gt 1
if ($dup) { throw "listed twice: $($dup.Name -join ', ')" }

if (Test-Path $out) { Remove-Item -LiteralPath $out -Recurse -Force }
foreach ($e in $entries) {
    $to = Join-Path $out $e.Target
    New-Item -ItemType Directory -Force (Split-Path $to) | Out-Null
    Copy-Item -LiteralPath $e.Source -Destination $to
}
$files = Get-ChildItem $out -Recurse -File
"{0} files, {1:N1} MB" -f $files.Count, (($files | Measure-Object Length -Sum).Sum / 1MB)

if ($Zip) {
    $zipPath = Join-Path $ws 'neeview-enhance-filters.zip'
    if (Test-Path $zipPath) { Remove-Item -LiteralPath $zipPath }
    $stage = Join-Path ([IO.Path]::GetTempPath()) ('nv-pack-' + [guid]::NewGuid())
    New-Item -ItemType Directory $stage | Out-Null
    try {
        foreach ($name in 'LICENSE', 'THIRD-PARTY-NOTICES.md', 'LICENSES', 'filters') {
            Copy-Item -LiteralPath (Join-Path $ws $name) -Destination $stage -Recurse
        }
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [IO.Compression.ZipFile]::CreateFromDirectory($stage, $zipPath, [IO.Compression.CompressionLevel]::Optimal, $false)
    }
    finally {
        Remove-Item -LiteralPath $stage -Recurse -Force
    }
    "{0}: {1:N1} MB" -f $zipPath, ((Get-Item $zipPath).Length / 1MB)
}
