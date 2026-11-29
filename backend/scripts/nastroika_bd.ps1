# Однократная настройка базы данных PostgreSQL для программы (Docker не нужен).
# Создаёт пользователя БД "reliability" со случайным паролем, базы "reliability" и "reliability_test"
# и записывает подключение в файл .env в папке проекта. Пароль postgres нужен только на время настройки.
$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$svc = Get-Service -Name "postgresql*" | Where-Object { $_.Status -eq "Running" } | Select-Object -First 1
if (-not $svc) { Write-Host "Не найдена запущенная служба PostgreSQL. Установите PostgreSQL 15 или новее."; exit 1 }
$ver = $svc.Name -replace '^postgresql-x64-', ''
$psql = "C:\Program Files\PostgreSQL\$ver\bin\psql.exe"
if (-not (Test-Path $psql)) { Write-Host "Не найден $psql"; exit 1 }
$port = 5432
$conf = "C:\Program Files\PostgreSQL\$ver\data\postgresql.conf"
if (Test-Path $conf) {
    $line = Select-String -Path $conf -Pattern '^\s*port\s*=\s*(\d+)' | Select-Object -First 1
    if ($line) { $port = [int]$line.Matches[0].Groups[1].Value }
}
Write-Host "PostgreSQL $ver, порт $port"
if ($env:PGPASSWORD) {
    Write-Host "Пароль postgres взят из переменной окружения PGPASSWORD"
} else {
    $sec = Read-Host "Пароль пользователя postgres (задавался при установке PostgreSQL)" -AsSecureString
    $env:PGPASSWORD = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
}
$env:PGCLIENTENCODING = "UTF8"
$chars = 'abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789'.ToCharArray()
$bytes = New-Object byte[] 24
[Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
$pass = -join ($bytes | ForEach-Object { $chars[$_ % $chars.Length] })

function Invoke-Psql([string]$sql) {
    & $psql -h localhost -p $port -U postgres -d postgres -v ON_ERROR_STOP=1 -tAc $sql
    if ($LASTEXITCODE -ne 0) { throw "Ошибка psql (проверьте пароль postgres)" }
}
$role = 'DO $b$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = ''reliability'') THEN ' +
        'CREATE ROLE reliability LOGIN PASSWORD ''PWD''; ELSE ALTER ROLE reliability WITH LOGIN PASSWORD ''PWD''; ' +
        'END IF; END $b$;'
Invoke-Psql ($role -replace 'PWD', $pass) | Out-Null
foreach ($db in "reliability", "reliability_test") {
    $exists = Invoke-Psql "SELECT 1 FROM pg_database WHERE datname = '$db'"
    if (-not $exists) {
        Invoke-Psql "CREATE DATABASE $db OWNER reliability ENCODING 'UTF8' TEMPLATE template0" | Out-Null
        Write-Host "Создана база $db"
    } else {
        Invoke-Psql "ALTER DATABASE $db OWNER TO reliability" | Out-Null
        Write-Host "База $db уже есть"
    }
}
$env:PGPASSWORD = ""
$envFile = Join-Path $root ".env"
if (Test-Path $envFile) { Copy-Item $envFile "$envFile.bak" -Force; Write-Host "Старый .env сохранён как .env.bak" }
$text = "DATABASE_URL=postgresql+psycopg://reliability:$pass@localhost:$port/reliability`r`n" +
        "TEST_DATABASE_URL=postgresql+psycopg://reliability:$pass@localhost:$port/reliability_test`r`n" +
        "WORKERS=2`r`n"
[IO.File]::WriteAllText($envFile, $text, (New-Object Text.UTF8Encoding $false))
Write-Host "Готово: подключение записано в $envFile. Теперь можно запускать start.bat."
