"""abrir_ig.py — liga a instancia e ABRE o IG SEM pm clear (mantem a sessao da
conta criada hoje). Se aparecer logado, a conta existe. Tira screenshots."""
import sys, json, time, subprocess
from phonegrid import criar_cliente
import prepare as pp

ADB = r"C:\Users\Matheus\platform-tools-dl\platform-tools\adb.exe"

def shot(serial, nome):
    for _ in range(4):
        try:
            r = subprocess.run([ADB, "-s", serial, "exec-out", "screencap", "-p"],
                               capture_output=True, timeout=25)
            if r.returncode == 0 and len(r.stdout) > 2000:
                open(f"monitor_shots/{nome}.png", "wb").write(r.stdout)
                print(f"  shot {nome}.png ({len(r.stdout)//1024}KB)", flush=True)
                return True
        except Exception as e:
            print("  shot retry:", e, flush=True)
        time.sleep(4)
    return False

def main():
    nome = sys.argv[1]
    pg = criar_cliente()
    devs = json.load(open("devices.json", encoding="utf-8"))
    dev = [d for d in devs if d["nome"] == nome][0]
    print(f"preparando {nome}...", flush=True)
    ok, msg = pp.preparar_dispositivo(pg, dev)
    print("prepare:", ok, msg, flush=True)
    if not ok:
        return 1
    serial = dev["adb_serial"]
    # abre o IG SEM limpar (mantem a conta logada)
    subprocess.run([ADB, "-s", serial, "shell", "monkey", "-p", "com.instagram.android",
                    "-c", "android.intent.category.LAUNCHER", "1"], capture_output=True, timeout=20)
    time.sleep(15)
    shot(serial, f"ABRIR_{nome}_1")
    time.sleep(8)
    shot(serial, f"ABRIR_{nome}_2")
    print("FIM", flush=True)
    return 0

if __name__ == "__main__":
    sys.exit(main())
