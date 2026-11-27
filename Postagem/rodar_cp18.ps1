$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$log = "logs\cp18_$stamp.log"
Write-Host "LOG: $log"
python -u run_so_cp18.py 2>&1 | Tee-Object -FilePath $log
