<#
Creates a local `gh-pages` branch containing the contents of `play/`.
By default the script only creates the branch locally. To push to `origin`, pass `-Push`.

Usage:
  .\publish-gh-pages.ps1            # create local gh-pages branch
  .\publish-gh-pages.ps1 -Push     # push gh-pages to remote 'origin' (if configured)
#>
param(
  [switch]$Push
)

Write-Host "Preparing gh-pages branch from play/"
Push-Location (Join-Path $PSScriptRoot "..")

if (git status --porcelain) {
  Write-Warning "Working tree is not clean. Commit or stash changes first."
}

$tmp = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
mkdir $tmp | Out-Null
Copy-Item -Recurse -Force -Path .\play\* -Destination $tmp

if (git show-ref --verify --quiet refs/heads/gh-pages) {
  git branch -D gh-pages
}

git checkout --orphan gh-pages
git rm -rf .
git clean -fdx
Copy-Item -Recurse -Force -Path (Join-Path $tmp '*') -Destination .
git add -A
git commit -m "Publish site (play/)"

Remove-Item -Recurse -Force $tmp

if ($Push) {
  if ((git remote) -contains 'origin') {
    git push -u origin gh-pages --force
    Write-Host "Pushed gh-pages to origin"
  } else { Write-Warning "No remote named 'origin' configured. Add a remote and push manually." }
}

Write-Host "Created local gh-pages branch containing play/ contents. To return: git checkout master"
Pop-Location
