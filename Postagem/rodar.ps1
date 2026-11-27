$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$log = "logs\rodada_manha_$stamp.log"
if (-not (Test-Path logs)) { New-Item -ItemType Directory -Path logs | Out-Null }
Write-Host "LOG: $log"
python -u run_rodada_noite.py 2>&1 | Tee-Object -FilePath $log
