[CmdletBinding()]
param(
    [string]$Tag,
    [string]$Remote = "origin",
    [switch]$SkipVerify,
    [switch]$SkipWindowsBuild
)

$ErrorActionPreference = "Stop"

$projectDir = Split-Path -Parent $PSScriptRoot
$packageJsonPath = Join-Path $projectDir "package.json"
$packageJson = Get-Content $packageJsonPath -Raw | ConvertFrom-Json
$gitRoot = (git -C $projectDir rev-parse --show-toplevel).Trim()
$expectedRepoUrl = ([string]$packageJson.repository.url).Trim()
$expectedRepoUrlNormalized = ($expectedRepoUrl -replace '^git\+', '') -replace '\.git$', ''

if ([string]::IsNullOrWhiteSpace($gitRoot)) {
    throw "Unable to determine git repository root."
}

$normalizedProjectDir = [System.IO.Path]::GetFullPath($projectDir)
$normalizedGitRoot = [System.IO.Path]::GetFullPath($gitRoot)

if ($normalizedGitRoot -ne $normalizedProjectDir) {
    throw "release-cross-platform.ps1 expects this project to be the git repository root. Clone or open the dedicated repo https://github.com/lin-han-li/Refer-project_Rigister.git before using it."
}

if ([string]::IsNullOrWhiteSpace($expectedRepoUrl)) {
    throw "package.json repository.url is missing."
}

$remoteUrl = (git -C $projectDir remote get-url $Remote).Trim()
$remoteUrlNormalized = ($remoteUrl -replace '^git\+', '') -replace '\.git$', ''

if ($remoteUrlNormalized -ne $expectedRepoUrlNormalized) {
    throw "Remote '$Remote' points to '$remoteUrl', but this project is configured for '$expectedRepoUrl'. Run: git remote set-url $Remote $expectedRepoUrl"
}

if ([string]::IsNullOrWhiteSpace($Tag)) {
    $Tag = "v$($packageJson.version)"
}

$branch = (git -C $projectDir branch --show-current).Trim()

if ([string]::IsNullOrWhiteSpace($branch)) {
    throw "Unable to determine the current git branch."
}

$status = git -C $projectDir status --short
if (-not [string]::IsNullOrWhiteSpace($status)) {
    throw "Git working tree is not clean. Commit or stash changes before running release-cross-platform.ps1."
}

Push-Location $projectDir
try {
    if (-not $SkipVerify) {
        npm run verify:desktop
    }

    if (-not $SkipWindowsBuild) {
        npm run dist:win
    }
}
finally {
    Pop-Location
}

git -C $projectDir push $Remote $branch

$existingTag = git -C $projectDir tag --list $Tag
if (-not [string]::IsNullOrWhiteSpace($existingTag)) {
    throw "Tag $Tag already exists. Pick a new tag or delete the existing one first."
}

git -C $projectDir tag $Tag
git -C $projectDir push $Remote "refs/tags/$Tag"

Write-Host ""
Write-Host "Tag $Tag has been pushed."
Write-Host "GitHub Actions will now build Windows/Linux/macOS artifacts on native runners and publish them to the Release."
