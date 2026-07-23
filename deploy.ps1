#!/usr/bin/env pwsh
#
# SmartBell - one-command development deployment (Windows / PowerShell).
#
#     .\deploy.ps1
#
# Sets up the Python backend, builds the React SPA, and serves the whole app at
#     http://localhost:8000/app
#
# Idempotent: safe to re-run. Override the port with:  $env:PORT=9000; .\deploy.ps1
#
# If script execution is blocked, run once:
#     Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

$Port = if ($env:PORT) { $env:PORT } else { "8000" }

Write-Host "==> SmartBell dev deploy  (root: $Root)"

# --- Prerequisites ---------------------------------------------------------
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
  throw "python not found. Install Python 3.10+ (https://python.org)."
}
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
  throw "Node.js/npm not found. Install Node.js 18+ (https://nodejs.org)."
}

# --- 1. Python virtualenv + backend dependencies ---------------------------
if (-not (Test-Path .venv)) {
  Write-Host "==> Creating virtualenv (.venv)"
  python -m venv .venv
}
& .\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip | Out-Null
Write-Host "==> Installing backend dependencies"
pip install -r backend/requirements.txt

# --- 2. Environment file (never overwrite an existing one) -----------------
if (-not (Test-Path backend/.env)) {
  Copy-Item backend/.env.example backend/.env
  Write-Host "==> Created backend/.env from the example"
}
if (Select-String -Path backend/.env -Pattern "change-me-in-production" -Quiet) {
  $key = python -c "import secrets; print(secrets.token_urlsafe(48))"
  (Get-Content backend/.env) -replace '^SECRET_KEY=.*', "SECRET_KEY=$key" | Set-Content backend/.env
  Write-Host "==> Generated a strong SECRET_KEY in backend/.env"
}

# --- 3. Build the React SPA (served by the backend at /app) ----------------
Write-Host "==> Building the React SPA (frontend/)"
Push-Location frontend
npm install
npm run build
Pop-Location

# --- 4. Database migrations (if Alembic is present) ------------------------
if (Test-Path backend/migrations) {
  Write-Host "==> Applying database migrations (alembic upgrade head)"
  Push-Location backend
  alembic upgrade head
  Pop-Location
}

# --- 5. Start the LLM router (keyless-capable) -----------------------------
# The router boots even with no provider key: add your LLM provider + key at
# runtime in the WebUI (Admin -> LLM). If scripts/router.env exists its values
# are used as the default provider; otherwise the router starts keyless.
$RouterPort = if ($env:ROUTER_PORT) { $env:ROUTER_PORT } else { "4000" }
$RouterLog  = if ($env:ROUTER_LOG)  { $env:ROUTER_LOG }  else { Join-Path $env:TEMP "smartbell-router.log" }
if (Test-Path scripts/router.env) {
  Get-Content scripts/router.env | ForEach-Object {
    if ($_ -match '^\s*([^#=][^=]*)=(.*)$') {
      [System.Environment]::SetEnvironmentVariable($matches[1].Trim(), $matches[2].Trim())
    }
  }
}
$env:PYTHONPATH = "src"
$env:ROUTER_PORT = $RouterPort
Write-Host "==> Starting LLM router on :$RouterPort  (add providers/keys in Admin -> LLM)"
$Router = Start-Process -FilePath ".\.venv\Scripts\python.exe" -ArgumentList "-m","llm_router" `
  -PassThru -NoNewWindow -RedirectStandardOutput $RouterLog -RedirectStandardError "$RouterLog.err"
Start-Sleep -Seconds 1

# --- 6. Run the backend (foreground) ---------------------------------------
Write-Host ""
Write-Host "==> SmartBell is starting on:  http://localhost:$Port/app"
Write-Host "    Default demo login: admin / smartbell123   (Ctrl+C to stop)"
Write-Host "    LLM router log:     $RouterLog"
Write-Host "    Configure in the WebUI: LLM provider keys (Admin -> LLM),"
Write-Host "    Telegram bot token + proxy/relay (Admin -> Messaging)."
Write-Host ""
try {
  Set-Location backend
  uvicorn app.main:app --host 0.0.0.0 --port $Port
} finally {
  if ($Router -and -not $Router.HasExited) {
    Stop-Process -Id $Router.Id -Force -ErrorAction SilentlyContinue
  }
}
