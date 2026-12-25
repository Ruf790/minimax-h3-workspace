[CmdletBinding()]
param([switch]$Push, [switch]$Open, [switch]$CheckOnly)

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
function ReleaseGit {
    $result = & git @args
    if ($LASTEXITCODE -ne 0) { throw "Git failed: $($args -join ' ')" }
    return $result
}
$versionText = Get-Content -LiteralPath 'app/version.py' -Raw
if ($versionText -notmatch 'APP_VERSION\s*=\s*"([0-9]+\.[0-9]+(?:\.[0-9]+)?)"') { throw 'APP_VERSION is missing.' }
$version = $Matches[1]
$tag = "v$version"
$repo = 'https://github.com/Yuliya1310/minimax-h3-workspace'
if ((ReleaseGit remote get-url --push origin) -ne "$repo.git") { throw 'Unexpected origin URL.' }
if ((ReleaseGit branch --show-current) -ne 'main') { throw 'Prepare this release from main.' }
if (ReleaseGit diff HEAD --name-only -- app docs) { throw 'Commit app/docs changes before preparing a release.' }
$committed = ReleaseGit show 'HEAD:app/version.py'
if (($committed -join "`n") -notmatch ('APP_VERSION\s*=\s*"' + [regex]::Escape($version) + '"')) { throw 'Version is not committed.' }
$installer = Get-Item -LiteralPath 'app/build/output/Minimax.H3.Workspace-Setup.exe'
if ($installer.VersionInfo.ProductVersion.Trim() -ne $version) { throw 'Installer version does not match APP_VERSION.' }
$checksum = (Get-Content -LiteralPath "docs/release-$version.sha256" -Raw).Trim().Split(' ')[0]
if ((Get-FileHash -LiteralPath $installer.FullName -Algorithm SHA256).Hash -ne $checksum) { throw 'Installer checksum mismatch.' }
$body = (Get-Content -LiteralPath "docs/release-$version-form.md" -Raw -Encoding UTF8).Trim()
$title = "Minimax H3 Workspace $version"
$fields = [ordered]@{tag=$tag; target='main'; title=$title; body=$body}
$query = ($fields.GetEnumerator() | ForEach-Object { $_.Key + '=' + [uri]::EscapeDataString($_.Value) }) -join '&'
$url = "$repo/releases/new?$query"
if ($url.Length -gt 8000) { throw 'Release form description is too long; shorten the -form.md file.' }
if ($CheckOnly) {
    Write-Output "Verified release $version; installer $($installer.Length) bytes; prefilled URL $($url.Length) characters."
    return
}
$existingTag = ReleaseGit ls-remote origin "refs/tags/$tag"
if ($existingTag) { throw "Tag $tag already exists. Open the existing release instead of creating a duplicate." }
if ($Push) { ReleaseGit push origin 'HEAD:refs/heads/main' }
$remote = ReleaseGit ls-remote origin refs/heads/main
$remoteCommit = ($remote -split '\s+')[0]
if ($remoteCommit -ne (ReleaseGit rev-parse HEAD)) { throw 'Remote main differs from HEAD. Run with -Push after reviewing the commit.' }
$shortcut = Join-Path $installer.DirectoryName "release-$version.url"
Set-Content -LiteralPath $shortcut -Value "[InternetShortcut]`r`nURL=$url" -Encoding ascii
Write-Output "Release form: $shortcut"
Write-Output "Attach installer: $($installer.FullName)"
if ($Open) { Start-Process -FilePath $url }

# This script never uploads assets or publishes the release.
