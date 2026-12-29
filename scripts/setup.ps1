$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
if (-not (Test-Path -LiteralPath .env)) {
    $sample = [System.IO.File]::ReadAllText((Join-Path $PWD ".env.example"))
    $password = [guid]::NewGuid().ToString("N")
    $contents = $sample.Replace("POSTGRES_PASSWORD=", "POSTGRES_PASSWORD=$password")
    [System.IO.File]::WriteAllText((Join-Path $PWD ".env"), $contents)
    Write-Output "Created a private .env for the local database."
} else {
    Write-Output "Keeping the existing .env."
}
docker compose up -d --build --wait
if ($LASTEXITCODE -ne 0) { throw "Inspect docker compose logs api and docker compose ps." }
docker compose ps
Write-Output "Dashboard http://127.0.0.1:8501   |   API http://127.0.0.1:8000/docs"
