[CmdletBinding()]
param(
    [switch]$Release,
    [ValidatePattern('^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$')]
    [string]$Version
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$root = Split-Path -Parent $PSScriptRoot
$versionFile = Join-Path $root 'VERSION'
if (-not (Test-Path -LiteralPath $versionFile -PathType Leaf)) {
    throw 'VERSION is required for package naming.'
}
$sourceVersion = (Get-Content -LiteralPath $versionFile -Raw).Trim()
if ($sourceVersion -notmatch '^\d+\.\d+\.\d+$') {
    throw "VERSION must be stable SemVer: $sourceVersion"
}
$version = if ([string]::IsNullOrWhiteSpace($Version)) { $sourceVersion } else { $Version }
if ($Release -and $version -ne $sourceVersion) {
    throw "Release package version $version must match VERSION $sourceVersion."
}
$dist = Join-Path $root 'dist'
$stage = Join-Path $dist 'stage'
$skillName = "icarus-open-source-governance.skill"
$zipName = "icarus-open-source-governance-$version.zip"

$gitRoot = git -C $root rev-parse --show-toplevel
if ($LASTEXITCODE -ne 0 -or [IO.Path]::GetFullPath($gitRoot.Trim()) -ne [IO.Path]::GetFullPath($root)) {
    throw 'Packaging requires the actual Git repository root, never a plain copied directory.'
}
$isDirty = [bool](git -C $root status --porcelain --untracked-files=all)
if ($LASTEXITCODE -ne 0) { throw 'Could not verify package Git status.' }
if ($Release -and $isDirty) {
    throw 'Release packaging requires a clean tracked working tree.'
}

# Resolve every cleanup target before recursive deletion; reject reparse points.
$rootPrefix = [IO.Path]::GetFullPath($root) + [IO.Path]::DirectorySeparatorChar
foreach ($cleanupTarget in @($dist, $stage)) {
    $absoluteTarget = [IO.Path]::GetFullPath($cleanupTarget)
    if (-not $absoluteTarget.StartsWith($rootPrefix, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Package cleanup target must stay inside the verified repository.'
    }
    if (Test-Path -LiteralPath $cleanupTarget) {
        $targetItem = Get-Item -LiteralPath $cleanupTarget -Force
        if ($targetItem.Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw 'Linked package directories are forbidden.'
        }
    }
}
New-Item -ItemType Directory -Force -Path $dist | Out-Null
Get-ChildItem -LiteralPath $dist -Filter 'icarus-open-source-governance-*.zip' -File -Force |
    Remove-Item -Force
if (Test-Path -LiteralPath $stage) {
    Remove-Item -LiteralPath $stage -Recurse -Force
}
$exportArguments = @('-B', (Join-Path $PSScriptRoot 'package_sources.py'), '--root', $root, '--stage', $stage)
if ($Release) { $exportArguments += '--release' }
$exportJson = & python @exportArguments
if ($LASTEXITCODE -ne 0) { throw 'Fixed source export failed; no archive was created.' }
$sourceManifest = $exportJson | ConvertFrom-Json
# Fixed timestamps make the reviewed commit produce the same upload bytes.
Get-ChildItem -LiteralPath $stage -File -Recurse -Force | ForEach-Object {
    $_.LastWriteTimeUtc = [DateTime]::SpecifyKind([DateTime]'2000-01-01T00:00:00', [DateTimeKind]::Utc)
}

$skillPath = Join-Path $dist $skillName
$zipPath = Join-Path $dist $zipName
Remove-Item -LiteralPath $skillPath, $zipPath -Force -ErrorAction SilentlyContinue
Add-Type -AssemblyName System.IO.Compression.FileSystem
[IO.Compression.ZipFile]::CreateFromDirectory(
    $stage,
    $skillPath,
    [IO.Compression.CompressionLevel]::Optimal,
    $false
)
[IO.Compression.ZipFile]::CreateFromDirectory(
    $stage,
    $zipPath,
    [IO.Compression.CompressionLevel]::Optimal,
    $false
)

$artifacts = @($skillPath, $zipPath) | ForEach-Object {
    [ordered]@{
        name = [IO.Path]::GetFileName($_)
        sha256 = (Get-FileHash -LiteralPath $_ -Algorithm SHA256).Hash.ToLowerInvariant()
    }
}
$stagedFiles = $sourceManifest.stagedFiles
$sourceCommit = $sourceManifest.sourceCommit
$manifest = [ordered]@{
    schemaVersion = 1
    version = $version
    sourceCommit = $sourceCommit
    sourceTree = $sourceManifest.sourceTree
    sourceMode = $sourceManifest.sourceMode
    artifacts = $artifacts
    stagedFiles = $stagedFiles
}
$manifestPath = Join-Path $dist 'manifest.json'
$manifest | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $manifestPath -Encoding utf8NoBOM
($artifacts | ForEach-Object { "{0}  {1}" -f $_.sha256, $_.name }) | Set-Content -LiteralPath (Join-Path $dist 'SHA256SUMS.txt') -Encoding utf8NoBOM
Write-Output "PASS: staged $($stagedFiles.Count) file(s) once"
Write-Output "PASS: created $skillName and $zipName from the same staged tree"
Write-Output "PASS: wrote manifest.json and SHA256SUMS.txt"
