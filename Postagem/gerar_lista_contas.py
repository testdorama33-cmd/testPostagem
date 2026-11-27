"""Gera arquivo HTML com todas as contas (confirmadas e pendentes) + URL
pro user clicar e conferir no Chrome 1 por 1."""
import re
from pathlib import Path

PASTA = Path(__file__).resolve().parent / "contas" / "Sarah_Medeiros"
OUT_HTML = Path(__file__).resolve().parent / "conferir_contas.html"
OUT_TXT = Path(__file__).resolve().parent / "conferir_contas.txt"

def parse_linha(linha, status):
    # Formato: "DATA | NOME | USERNAME | EMAIL | SENHA | nasc DD/MM/AAAA | PENDENTE(...)"
    partes = [p.strip() for p in linha.split("|")]
    if len(partes) < 5:
        return None
    return {
        "data": partes[0],
        "username": partes[2],
        "email": partes[3],
        "senha": partes[4],
        "nasc": partes[5].replace("nasc ", "") if len(partes) > 5 else "",
        "status": status,
    }

contas = []
for arq, status in [("contas.txt", "CONFIRMADA"), ("contas_pendentes.txt", "PENDENTE")]:
    p = PASTA / arq
    if not p.exists():
        continue
    for linha in p.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or "Medeiros" not in linha:
            continue
        c = parse_linha(linha, status)
        if c:
            contas.append(c)

# ordena por data desc
contas.sort(key=lambda c: c["data"], reverse=True)

# HTML
html = ["<!doctype html><html><head><meta charset='utf-8'><title>Conferir contas</title>",
        "<style>body{font-family:sans-serif;padding:20px}table{border-collapse:collapse;width:100%}",
        "th,td{border:1px solid #ccc;padding:6px 10px;text-align:left;font-size:13px}",
        "th{background:#333;color:#fff}.c{background:#c8f7c5}.p{background:#fff2b3}",
        "a{color:#06c;text-decoration:none}a:hover{text-decoration:underline}",
        "code{background:#eee;padding:2px 4px;border-radius:3px}</style></head><body>",
        f"<h2>Conferir contas Sarah Medeiros ({len(contas)} total)</h2>",
        f"<p>Confirmadas: {sum(1 for c in contas if c['status']=='CONFIRMADA')} · "
        f"Pendentes: {sum(1 for c in contas if c['status']=='PENDENTE')}</p>",
        "<table><tr><th>Data</th><th>Status</th><th>Username</th><th>URL</th>"
        "<th>Email</th><th>Senha</th><th>Nasc</th></tr>"]
for c in contas:
    css = "c" if c["status"] == "CONFIRMADA" else "p"
    u = c["username"]
    html.append(f"<tr class='{css}'><td>{c['data']}</td><td>{c['status']}</td>"
                f"<td><code>{u}</code></td>"
                f"<td><a target='_blank' href='https://instagram.com/{u}/'>instagram.com/{u}/</a></td>"
                f"<td>{c['email']}</td><td><code>{c['senha']}</code></td><td>{c['nasc']}</td></tr>")
html.append("</table></body></html>")
OUT_HTML.write_text("\n".join(html), encoding="utf-8")

# TXT simples
txt = [f"CONFERIR CONTAS ({len(contas)} total)\n" + "="*70]
for c in contas:
    txt.append(f"[{c['status']}] @{c['username']}")
    txt.append(f"  https://instagram.com/{c['username']}/")
    txt.append(f"  email: {c['email']}")
    txt.append(f"  senha: {c['senha']}")
    txt.append(f"  nasc:  {c['nasc']}   ({c['data']})")
    txt.append("")
OUT_TXT.write_text("\n".join(txt), encoding="utf-8")

print(f"gerado: {OUT_HTML}")
print(f"gerado: {OUT_TXT}")
print(f"total: {len(contas)} contas")
