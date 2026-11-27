# alarme_selfie.ps1 — alarme sonoro ALTO p/ chamar o usuario (verificacao de selfie).
# Sobe o volume ao maximo e toca uma sirene de beeps piercing por ~15s.
param([int]$ciclos = 12)

try {
    $ws = New-Object -ComObject WScript.Shell
    1..50 | ForEach-Object { $ws.SendKeys([char]175); Start-Sleep -Milliseconds 5 }  # Volume Up -> max
} catch {}

# sirene: beeps alternados agudos/graves, bem chamativos (tocam no alto-falante padrao)
for ($i = 0; $i -lt $ciclos; $i++) {
    [console]::beep(2300, 300)
    [console]::beep(1600, 300)
    [console]::beep(2800, 300)
    [console]::beep(1900, 300)
}

# reforco: som critico do Windows algumas vezes
try {
    Add-Type -AssemblyName System.Windows.Forms
    for ($i = 0; $i -lt 4; $i++) { [System.Media.SystemSounds]::Hand.Play(); Start-Sleep -Milliseconds 500 }
} catch {}
