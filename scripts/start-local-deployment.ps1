# Starts the CareerLens AI local Docker deployment (backend + frontend) safely.
# Preserves the existing PostgreSQL container (`ai-job-recommendation-db`) and all volumes.

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

Write-Host "=== CareerLens AI: Starting Local Deployment ===" -ForegroundColor Cyan

# 1. Verify Docker Desktop daemon is running
try {
    docker info --format "{{.ServerVersion}}" | Out-Null
} catch {
    Write-Error "Docker Desktop does not appear to be running. Please start Docker Desktop and retry."
    exit 1
}

# 2. Verify required deployment environment file exists
$EnvDeploy = Join-Path $ProjectRoot ".env.deploy"
if (-not (Test-Path $EnvDeploy)) {
    Write-Error "Missing .env.deploy. Run: Copy-Item .env.deploy.example .env.deploy, then configure DATABASE_URL."
    exit 1
}

# 3. Verify existing PostgreSQL + pgvector container is running
$DbStatus = docker inspect ai-job-recommendation-db --format "{{.State.Status}}" 2>$null
if ($LASTEXITCODE -ne 0 -or $DbStatus -ne "running") {
    Write-Error "Existing database container 'ai-job-recommendation-db' is not running. Start it with: docker compose up -d"
    exit 1
}

# Read configured host ports (never print DATABASE_URL or secrets)
$BackendPort = "8001"
$FrontendPort = "8080"
foreach ($line in Get-Content $EnvDeploy) {
    if ($line -match "^BACKEND_HOST_PORT=(\d+)\s*$") { $BackendPort = $Matches[1] }
    if ($line -match "^FRONTEND_HOST_PORT=(\d+)\s*$") { $FrontendPort = $Matches[1] }
}

Write-Host "Building and starting backend and frontend containers..." -ForegroundColor Yellow
docker compose -f docker-compose.app.yml --env-file .env.deploy up -d --build
if ($LASTEXITCODE -ne 0) {
    Write-Error "Docker Compose failed to start the application services."
    exit 1
}

Write-Host ""
Write-Host "=== Deployment Started ===" -ForegroundColor Green
Write-Host "Frontend URL:     http://127.0.0.1:$FrontendPort"
Write-Host "Backend API URL:  http://127.0.0.1:$BackendPort"
Write-Host "Swagger Docs URL: http://127.0.0.1:$BackendPort/docs"
Write-Host "DB Health URL:    http://127.0.0.1:$BackendPort/api/v1/database/health"
Write-Host ""
docker compose -f docker-compose.app.yml --env-file .env.deploy ps
