<#
.SYNOPSIS
    Start IntelliLearn locally in multi-user JWT mode with preflight config, DB, and schema checks.

.DESCRIPTION
    Resolves the repository root regardless of the caller's working directory, activates the
    project's .venv Python, loads LLM_KEY_ENCRYPTION_SECRET from the Windows User environment
    if not already present in the process, validates settings, PostgreSQL connectivity, Alembic
    schema head, and port availability, and then starts Uvicorn.

    Never prints secrets or modifies existing databases.

.EXAMPLE
    .\scripts\run-local.ps1

.EXAMPLE
    .\scripts\run-local.ps1 -Port 8011 -Reload
#>
[CmdletBinding()]
param(
    [ValidateSet("test", "development")]
    [string]$Environment = "test",

    [ValidateSet("jwt", "single_user")]
    [string]$AuthMode = "jwt",

    [ValidateRange(1, 65535)]
    [int]$Port = 8010,

    [string]$BindHost = "127.0.0.1",

    [switch]$Reload
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$BackendDir = Join-Path $RepoRoot "backend"
$VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$EnvFile = Join-Path $RepoRoot ".env"

if (-not (Test-Path $VenvPython)) {
    Write-Host "[ERROR] Virtual environment not found at: $VenvPython" -ForegroundColor Red
    Write-Host "        Create it from the repository root:" -ForegroundColor Yellow
    Write-Host "        python -m venv .venv" -ForegroundColor Yellow
    Write-Host "        .\.venv\Scripts\Activate.ps1" -ForegroundColor Yellow
    Write-Host "        pip install torch --index-url https://download.pytorch.org/whl/cpu" -ForegroundColor Yellow
    Write-Host "        pip install -r backend\requirements.txt -r backend\requirements-dev.txt" -ForegroundColor Yellow
    exit 1
}

if (-not (Test-Path $EnvFile)) {
    Write-Host "[ERROR] Missing .env file at: $EnvFile" -ForegroundColor Red
    Write-Host "        Copy .env.example to .env and configure your PostgreSQL URLs and JWT_SECRET_KEY." -ForegroundColor Yellow
    exit 1
}

# Load persistent Windows User LLM_KEY_ENCRYPTION_SECRET if not already in this shell
if ([string]::IsNullOrWhiteSpace($env:LLM_KEY_ENCRYPTION_SECRET)) {
    $userEncSecret = [Environment]::GetEnvironmentVariable("LLM_KEY_ENCRYPTION_SECRET", "User")
    if (-not [string]::IsNullOrWhiteSpace($userEncSecret)) {
        $env:LLM_KEY_ENCRYPTION_SECRET = $userEncSecret
    }
}

# Explicit local multi-user configuration (never silently fall back)
$env:ENVIRONMENT = $Environment
$env:AUTH_MODE = $AuthMode
$env:API_HOST = $BindHost
$env:API_PORT = "$Port"
$env:FRONTEND_BASE_URL = "http://$($BindHost):$($Port)"
$env:PYTHONPATH = $BackendDir

# Preflight: check port availability before heavy Python imports
$occupied = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($occupied) {
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId = $($occupied.OwningProcess)" -ErrorAction SilentlyContinue
    $procName = if ($proc) { $proc.Name } else { "unknown" }
    Write-Host "[ERROR] Port $Port is already in use by PID $($occupied.OwningProcess) ($procName)." -ForegroundColor Red
    Write-Host "        To stop the existing process:" -ForegroundColor Yellow
    Write-Host "          Stop-Process -Id $($occupied.OwningProcess) -Force" -ForegroundColor Yellow
    Write-Host "        Or run on another port:" -ForegroundColor Yellow
    Write-Host "          .\scripts\run-local.ps1 -Port $($Port + 1)" -ForegroundColor Yellow
    exit 1
}

# Preflight: validate Settings, encryption secret, DB connectivity, and Alembic schema head
$preflightScript = @'
import sys
from cryptography.fernet import Fernet
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from app.core.config import ConfigurationError, get_settings
from app.core.db import SchemaMismatchError, get_engine, get_expected_alembic_head, validate_database_schema

try:
    settings = get_settings()
    settings.validate_runtime()
except ConfigurationError as exc:
    print(f"PREFLIGHT_ERROR|CONFIG|{exc}")
    sys.exit(2)

jwt_warn = False
if settings.auth_mode == "jwt":
    jwt_val = settings.jwt_secret_key.get_secret_value().strip()
    if len(jwt_val) < 32:
        print("PREFLIGHT_ERROR|JWT|JWT_SECRET_KEY in .env is missing or shorter than 32 chars.")
        sys.exit(3)
    if jwt_val == "CHANGE_ME_ONLY_WHEN_AUTH_MODE_IS_JWT":
        jwt_warn = True

enc_val = settings.llm_key_encryption_secret.get_secret_value().strip()
if not enc_val or enc_val == "CHANGE_ME_GENERATE_FERNET_KEY":
    print("PREFLIGHT_ERROR|BYOK_SECRET|LLM_KEY_ENCRYPTION_SECRET is not configured in .env or Windows User environment.")
    sys.exit(4)

if enc_val == settings.jwt_secret_key.get_secret_value().strip():
    print("PREFLIGHT_ERROR|BYOK_SECRET|LLM_KEY_ENCRYPTION_SECRET must not reuse JWT_SECRET_KEY.")
    sys.exit(4)

try:
    Fernet(enc_val.encode("utf-8"))
except (ValueError, TypeError):
    print("PREFLIGHT_ERROR|BYOK_SECRET|LLM_KEY_ENCRYPTION_SECRET is not a valid Fernet key.")
    sys.exit(4)

engine = get_engine()
try:
    with engine.connect() as conn:
        db_name = conn.execute(text("SELECT current_database()")).scalar_one()
except OperationalError as exc:
    target_db = engine.url.database or "<unknown>"
    print(f"PREFLIGHT_ERROR|DB_CONNECT|Cannot connect to PostgreSQL database '{target_db}'. Ensure PostgreSQL is running and credentials in .env are valid.")
    sys.exit(5)

try:
    validate_database_schema(engine)
except SchemaMismatchError as exc:
    print(f"PREFLIGHT_ERROR|SCHEMA|{exc}")
    sys.exit(6)

head = get_expected_alembic_head() or "unknown"
print(f"PREFLIGHT_OK|{settings.environment}|{settings.auth_mode}|{db_name}|{head}|{settings.llm_provider}|{int(jwt_warn)}")
'@

$preflightOut = $preflightScript | & $VenvPython - 2>&1
$preflightExit = $LASTEXITCODE

$okLine = ($preflightOut | Where-Object { $_ -is [string] -and $_.StartsWith("PREFLIGHT_OK|") } | Select-Object -First 1)
$errLine = ($preflightOut | Where-Object { $_ -is [string] -and $_.StartsWith("PREFLIGHT_ERROR|") } | Select-Object -First 1)

if ($preflightExit -ne 0 -or -not $okLine) {
    if ($errLine) {
        $parts = $errLine.Split("|", 3)
        $kind = $parts[1]
        $msg = $parts[2]
        Write-Host "[ERROR] Startup preflight failed ($kind): $msg" -ForegroundColor Red
        if ($kind -eq "BYOK_SECRET") {
            Write-Host "        Generate and persist a dedicated Fernet key once (never printed or committed):" -ForegroundColor Yellow
            Write-Host '        $k = .\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"' -ForegroundColor Yellow
            Write-Host '        [Environment]::SetEnvironmentVariable("LLM_KEY_ENCRYPTION_SECRET", $k.Trim(), "User"); Remove-Variable k' -ForegroundColor Yellow
        } elseif ($kind -eq "SCHEMA") {
            Write-Host "        Verify the target database first, then run:" -ForegroundColor Yellow
            Write-Host "        `$env:ENVIRONMENT='$Environment'; .\.venv\Scripts\alembic.exe -c backend\alembic.ini upgrade head" -ForegroundColor Yellow
        }
    } else {
        Write-Host "[ERROR] Startup preflight failed (exit $preflightExit):" -ForegroundColor Red
        $preflightOut | ForEach-Object { Write-Host "        $_" -ForegroundColor DarkRed }
    }
    exit 1
}

$meta = $okLine.Split("|")
$activeEnv = $meta[1]
$activeAuth = $meta[2]
$activeDb = $meta[3]
$alembicHead = $meta[4]
$llmProvider = $meta[5]
$jwtPlaceholderWarn = ($meta[6] -eq "1")
$appUrl = "http://$($BindHost):$($Port)/"

Write-Host ""
Write-Host "IntelliLearn Local Server" -ForegroundColor Cyan
Write-Host "  URL:         $appUrl" -ForegroundColor Green
Write-Host "  Swagger:     $($appUrl)docs-api"
Write-Host "  Environment: $activeEnv"
Write-Host "  Auth Mode:   $activeAuth"
Write-Host "  Database:    $activeDb (Alembic head: $alembicHead)"
Write-Host "  LLM Mode:    $llmProvider (BYOK encryption secret: configured)"
if ($jwtPlaceholderWarn) {
    Write-Host "  [WARN]       JWT_SECRET_KEY is using the placeholder in .env (local test only; replace before staging/production)." -ForegroundColor Yellow
}
Write-Host "  Stop:        Press Ctrl+C"
Write-Host ""

$uvicornArgs = @(
    "-m", "uvicorn", "app.main:app",
    "--app-dir", $BackendDir,
    "--host", $BindHost,
    "--port", "$Port"
)
if ($Reload) {
    $uvicornArgs += "--reload"
}

& $VenvPython @uvicornArgs
exit $LASTEXITCODE
