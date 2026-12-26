$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force -Path backups | Out-Null
$stamp = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
$file = "backups/interniq-$stamp.sql"
docker compose exec -T db pg_dump -U interniq -d interniq | Out-File -FilePath $file -Encoding utf8
if ($LASTEXITCODE -ne 0) { throw 'Database backup failed.' }
Write-Host "Backup created: $file"
