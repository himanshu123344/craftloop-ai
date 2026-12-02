Write-Host "=== Craftloop AI: Home Laptop 1-Click Setup ===" -ForegroundColor Cyan

# 1. Required tools install karein (Git, Python 3.12, PostgreSQL 16, Ollama)
winget install --id Git.Git -e --source winget --accept-package-agreements --accept-source-agreements
winget install --id Python.Python.3.12 -e --source winget --accept-package-agreements --accept-source-agreements
winget install --id PostgreSQL.PostgreSQL.16 -e --source winget --accept-package-agreements --accept-source-agreements
winget install --id Ollama.Ollama -e --source winget --accept-package-agreements --accept-source-agreements

# 2. PATH refresh karein
$env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")

# 3. Ollama 8GB RAM optimization
[System.Environment]::SetEnvironmentVariable("OLLAMA_MAX_LOADED_MODELS", "1", "User")
[System.Environment]::SetEnvironmentVariable("OLLAMA_NUM_PARALLEL", "1", "User")
[System.Environment]::SetEnvironmentVariable("OLLAMA_KEEP_ALIVE", "5m", "User")

# 4. PostgreSQL password 'craftloop123' aur database 'craftloop_ai_db' set karein
$pgDir = (Get-ChildItem "C:\Program Files\PostgreSQL" -ErrorAction SilentlyContinue | Select-Object -First 1).FullName
if ($pgDir) {
    $hba = "$pgDir\data\pg_hba.conf"
    (Get-Content $hba) -replace 'scram-sha-256', 'trust' -replace 'md5', 'trust' | Set-Content $hba
    Restart-Service postgresql* -ErrorAction SilentlyContinue
    & "$pgDir\bin\psql.exe" -U postgres -c "ALTER USER postgres WITH PASSWORD 'craftloop123';"
    & "$pgDir\bin\psql.exe" -U postgres -c "CREATE DATABASE craftloop_ai_db;"
    (Get-Content $hba) -replace 'trust', 'scram-sha-256' | Set-Content $hba
    Restart-Service postgresql* -ErrorAction SilentlyContinue
}

# 5. Backend venv, packages, .env aur migrations setup karein
Set-Location "$PSScriptRoot\..\backend"
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt

$envContent = @"
APP_NAME="Craftloop AI - Business Command Center"
APP_ENV="development"
DEBUG=True
API_V1_PREFIX="/api/v1"

DATABASE_URL="postgresql+asyncpg://postgres:craftloop123@127.0.0.1:5432/craftloop_ai_db"
SYNC_DATABASE_URL="postgresql+psycopg://postgres:craftloop123@127.0.0.1:5432/craftloop_ai_db"

OLLAMA_BASE_URL="http://127.0.0.1:11434"
OLLAMA_MODEL="qwen3:1.7b"
OLLAMA_TIMEOUT=120

SECRET_KEY="change-this-to-a-strong-random-secret-key-in-production"
"@
[System.IO.File]::WriteAllText("$PWD\.env", $envContent)

alembic upgrade head
pytest -v

Write-Host "`nSetup Complete! Ab 'ollama pull qwen3:1.7b' run karke Phase 3 start karein." -ForegroundColor Green
