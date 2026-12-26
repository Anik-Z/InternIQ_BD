param([Parameter(Mandatory=$true)][string]$BackupFile)
$ErrorActionPreference = 'Stop'
if (!(Test-Path $BackupFile)) { throw "Backup file not found: $BackupFile" }
$answer = Read-Host 'This replaces database contents. Type RESTORE to continue'
if ($answer -cne 'RESTORE') { throw 'Restore cancelled.' }
Get-Content -Raw $BackupFile | docker compose exec -T db psql -v ON_ERROR_STOP=1 -U interniq -d interniq
if ($LASTEXITCODE -ne 0) { throw 'Database restore failed.' }
Write-Host 'Restore completed.'
