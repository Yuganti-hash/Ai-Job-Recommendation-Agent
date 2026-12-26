# Displays status of CareerLens AI containers, volumes, and health endpoints.

Set-StrictMode -Version Latest
$ErrorActionPreference = "Continue"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

Write-Host "=== CareerLens AI: Local Deployment Status ===" -ForegroundColor Cyan

docker info --format "Docker Engine: {{.ServerVersion}}" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Docker Desktop is not running." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "--- Database Container ---" -ForegroundColor Yellow
docker ps -a --filter "name=ai-job-recommendation-db" --format "table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}"

Write-Host ""
Write-Host "--- Application Containers ---" -ForegroundColor Yellow
if (Test-Path (Join-Path $ProjectRoot ".env.deploy")) {
    docker compose -f docker-compose.app.yml --env-file .env.deploy ps
} else {
    docker ps -a --filter "name=careerlens-" --format "table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}"
}

Write-Host ""
Write-Host "--- Persistent Volumes ---" -ForegroundColor Yellow
docker volume ls --filter "name=ai_job_"

$BackendPort = "8001"
$FrontendPort = "8080"
$EnvDeploy = Join-Path $ProjectRoot ".env.deploy"
if (Test-Path $EnvDeploy) {
    foreach ($line in Get-Content $EnvDeploy) {
        if ($line -match "^BACKEND_HOST_PORT=(\d+)\s*$") { $BackendPort = $Matches[1] }
        if ($line -match "^FRONTEND_HOST_PORT=(\d+)\s*$") { $FrontendPort = $Matches[1] }
    }
}

Write-Host ""
Write-Host "--- Endpoint Probes ---" -ForegroundColor Yellow
foreach ($url in @(
    "http://127.0.0.1:$FrontendPort/nginx-health",
    "http://127.0.0.1:$BackendPort/health",
    "http://127.0.0.1:$BackendPort/api/v1/database/health"
)) {
    try {
        $resp = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 3
        Write-Host "[OK]   $url -> HTTP $($resp.StatusCode)" -ForegroundColor Green
    } catch {
        Write-Host "[DOWN] $url" -ForegroundColor DarkYellow
    }
}
