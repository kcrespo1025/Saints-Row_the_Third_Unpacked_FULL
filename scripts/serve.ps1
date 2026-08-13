param(
  [int]$Port = 8891
)

Write-Host "Starting simple static server for play/ on http://127.0.0.1:$Port/"
Push-Location (Join-Path $PSScriptRoot "..")
python -m http.server $Port --directory "$(Resolve-Path .\play)"
Pop-Location
