<#
.SYNOPSIS
Checks origin/main for incoming commits and overlapping files before starting work or pushing.

.DESCRIPTION
Read-only check: runs `git fetch origin`, compares local committed and uncommitted changes
against commits on `origin/main`, and reports any overlapping files.
Exit codes:
  0 = up to date with origin/main (or no incoming commits)
  1 = incoming commits on origin/main, no overlapping files
  2 = overlapping files detected between local work and origin/main
  3 = git command failed
#>

$ErrorActionPreference = "Continue"

Write-Host "== Fetching origin =="
git fetch origin
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: git fetch origin failed." -ForegroundColor Red
    exit 3
}

$incoming = @(git log HEAD..origin/main --oneline)
$outgoing = @(git log origin/main..HEAD --oneline)

if ($incoming.Count -eq 0) {
    Write-Host "OK: Local branch is up to date with origin/main." -ForegroundColor Green
    if ($outgoing.Count -gt 0) {
        Write-Host "Outgoing local commits ($($outgoing.Count)):"
        $outgoing | ForEach-Object { Write-Host "  $_" }
    }
    exit 0
}

Write-Host ""
Write-Host "INCOMING commits on origin/main ($($incoming.Count)):" -ForegroundColor Yellow
$incoming | ForEach-Object { Write-Host "  $_" }

$mergeBase = (git merge-base HEAD origin/main).Trim()
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($mergeBase)) {
    Write-Host "ERROR: Could not compute merge-base with origin/main." -ForegroundColor Red
    exit 3
}

$remoteFiles = @(git diff --name-only "$mergeBase..origin/main" | Where-Object { $_ -ne "" })
$localCommittedFiles = @(git diff --name-only "$mergeBase..HEAD" | Where-Object { $_ -ne "" })
$localStagedFiles = @(git diff --cached --name-only | Where-Object { $_ -ne "" })
$localUnstagedFiles = @(git diff --name-only | Where-Object { $_ -ne "" })
$localUntrackedFiles = @(git ls-files --others --exclude-standard | Where-Object { $_ -ne "" })

$localFiles = @(
    $localCommittedFiles + $localStagedFiles + $localUnstagedFiles + $localUntrackedFiles |
    Sort-Object -Unique
)

$overlaps = @($remoteFiles | Where-Object { $localFiles -contains $_ } | Sort-Object -Unique)

if ($overlaps.Count -gt 0) {
    Write-Host ""
    Write-Host "OVERLAPPING FILES ($($overlaps.Count)) - compare both versions before merging or pushing:" -ForegroundColor Red
    $overlaps | ForEach-Object { Write-Host "  $_" }
    Write-Host ""
    Write-Host "Next step: inspect diffs (git diff HEAD..origin/main -- <file>), preserve useful work from both sides, run tests, and review before pushing."
    exit 2
}

Write-Host ""
Write-Host "No overlapping files detected. Run 'git pull' (and install any updated dependencies) before continuing." -ForegroundColor Cyan
exit 1
