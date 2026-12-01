# Start the production-mode stack from Windows PowerShell.
$ErrorActionPreference = 'Stop'
$composeFile = Join-Path $PSScriptRoot '..\infra\docker-compose.prd-local.yml'
$originalDatabaseUrl = $env:DATABASE_URL

try {
    if (-not $env:DATABASE_URL) {
        $databaseHost = if ($env:POSTGRES_HOST) { $env:POSTGRES_HOST } else { '64.181.185.118' }
        $databasePort = if ($env:POSTGRES_PORT) { $env:POSTGRES_PORT } else { '30432' }
        $databaseUser = if ($env:POSTGRES_USER) { $env:POSTGRES_USER } else { 'livrusp' }
        $databaseName = if ($env:POSTGRES_DB) { $env:POSTGRES_DB } else { 'livrusp' }

        Write-Host "LivrUSP connects to PostgreSQL at ${databaseHost}:${databasePort} (database: ${databaseName}, user: ${databaseUser})."
        $databasePassword = Read-Host 'Database password'
        if (-not $databasePassword) {
            throw 'A database password is required.'
        }
        $encodedPassword = [Uri]::EscapeDataString($databasePassword)
        $databasePassword = $null
        $env:DATABASE_URL = "postgresql+psycopg2://${databaseUser}:${encodedPassword}@${databaseHost}:${databasePort}/${databaseName}"
    }

    & docker compose -f $composeFile up --build -d
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
}
finally {
    $env:DATABASE_URL = $originalDatabaseUrl
}
