# Stops the CareerLens AI application containers (backend + frontend) safely.
# Does NOT remove the PostgreSQL container (`ai-job-recommendation-db`) or any named volumes.

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

Write-Host "=== CareerLens AI: Stopping Application Services ===" -ForegroundColor Cyan

try {
    docker info --format "{{.ServerVersion}}" | Out-Null
} catch {
    Write-Error "Docker Desktop does not appear to be running."
    exit 1
}

$ComposeArgs = @("-f", "docker-compose.app.yml")
if (Test-Path (Join-Path $ProjectRoot ".env.deploy")) {
    $ComposeArgs += @("--env-file", ".env.deploy")
}
$ComposeArgs += "down"

# Intentionally omits `-v` so persistent volumes (`ai_job_uploads`, `ai_job_hf_cache`) are preserved.
docker compose @ComposeArgs
if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to stop application services."
    exit 1
}

Write-Host "Application services stopped. Existing PostgreSQL container and all persistent volumes were preserved." -ForegroundColor Green
