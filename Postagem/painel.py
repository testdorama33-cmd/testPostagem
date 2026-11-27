"""
painel.py — Painel local de campanha (localhost) + executor.

Uso:
    python painel.py            # abre http://127.0.0.1:8530

Arquivo-fonte de configuração: campanha.json (editável tanto pelo painel
quanto à mão). O botão Iniciar dispara `campanha.py` como subprocesso e o
status fica em campanha_estado.json (lido pelo painel a cada 2s).
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import midias

PASTA = Path(__file__).resolve().parent
CFG = PASTA / "campanha.json"
ESTADO = PASTA / "campanha_estado.json"
HTML = PASTA / "painel.html"

CFG_PADRAO = {
    "emails": [
        {"endereco": "fcarreta986@gmail.com", "token": "token_fcarreta.json", "limite_diario": 5},
        {"endereco": "carretafuracao994@gmail.com", "token": "token.json", "limite_diario": 5}
    ],
    "email_selecionado": "fcarreta986@gmail.com",
    "quantidade": 1,
    "device": "CP-18",
    "intervalo_entre_contas_min": 3,
    "personas": [
        {"nome": "Sarah Medeiros", "nascimento": "17/02/2001", "senhas": "Sarh2026#ok", "bio": "", "cta_titulo": "", "cta_link": "", "destaque_titulo": "", "foto_perfil": "", "foto_cta": ""},
        {"nome": "Jack Oliveira",  "nascimento": "08/09/1999", "senhas": "Jk992026#zz",  "bio": "", "cta_titulo": "", "cta_link": "", "destaque_titulo": "", "foto_perfil": "", "foto_cta": ""}
    ],
    "usa_alias_com_tag": True,
    "uma_conta_por_proxy": False
}

_processo = None


def _pid_windows_vivo(pid) -> bool:
    try:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"],
                             capture_output=True, text=True, timeout=10).stdout or ""
        return str(pid) in out
    except Exception:
        return False


def ler_cfg():
    if CFG.exists():
        try:
            return json.loads(CFG.read_text(encoding="utf-8"))
        except Exception:
            pass
    return dict(CFG_PADRAO)


def gravar_cfg(cfg):
    CFG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # silencia console
        pass

    def _json(self, obj, code=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            body = HTML.read_bytes()
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path.startswith("/midias/"):
            nome = self.path.split("?")[0][len("/midias/"):]
            alvo = (PASTA / "midias").rglob(nome)
            arquivo = next((a for a in alvo if a.is_file()), None)
            if not arquivo:
                return self._json({"erro": "arquivo"}, 404)
            dados = arquivo.read_bytes()
            tipo = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
                    "webp": "image/webp"}.get(arquivo.suffix.lstrip(".").lower(), "application/octet-stream")
            self.send_response(200)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(dados)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(dados)
        elif self.path == "/api/config":
            cfg = ler_cfg()
            # injeta uso de hoje por email (histórico da campanha)
            hist_path = PASTA / "campanha_historico.json"
            import time as _t
            hoje = _t.strftime("%Y-%m-%d")
            uso = {}
            if hist_path.exists():
                try:
                    for item in json.loads(hist_path.read_text(encoding="utf-8")).get(hoje, []):
                        base = item["email"].split("@")[0]
                        uso.setdefault(base, {"ok": 0, "tentativas": 0})
                        uso[base]["tentativas"] += 1
                        if item["status"] == "ok":
                            uso[base]["ok"] += 1
                except Exception:
                    pass
            for e in cfg.get("emails", []):
                base = e["endereco"].split("@")[0]
                u = uso.get(base, {"ok": 0, "tentativas": 0})
                e["usado_hoje"] = u["ok"]
                e["tentativas_hoje"] = u["tentativas"]
            cfg["_total_hoje"] = sum(u["ok"] for u in uso.values())
            self._json(cfg)
        elif self.path == "/api/estado":
            est = {}
            if ESTADO.exists():
                try:
                    est = json.loads(ESTADO.read_text(encoding="utf-8"))
                except Exception:
                    est = {}
            # reconcilia: 'rodando' só se o PID registrado está vivo
            pid = est.get("pid")
            if est.get("rodando"):
                vivo = False
                if pid:
                    try:
                        import psutil  # opcional
                        vivo = psutil.pid_exists(pid)
                    except Exception:
                        vivo = Path(f"/proc/{pid}").exists() or _pid_windows_vivo(pid)
                if not vivo and _processo and _processo.poll() is None:
                    vivo = True
                if not vivo:
                    est["rodando"] = False
                    est["mensagem"] = est.get("mensagem", "") + " (processo encerrou)"
            self._json(est)
        elif self.path == "/api/emails_disponiveis":
            # lista tokens *_*.json presentes + config
            cfg = ler_cfg()
            self._json(cfg.get("emails", []))
        else:
            self._json({"erro": "rota"}, 404)

    def _upload(self, bruto: bytes):
        """Corpo binario; persona/tipo/arquivo vem nos headers X-*."""
        persona = (self.headers.get("X-Persona") or "").strip()
        tipo = (self.headers.get("X-Tipo") or "").strip()
        arquivo = (self.headers.get("X-Arquivo") or "").strip()
        if not persona:
            return self._json({"ok": False, "msg": "informe a persona no header X-Persona"}, 400)
        try:
            caminho = midias.salvar_midia(persona, tipo, arquivo, bruto)
        except ValueError as exc:
            return self._json({"ok": False, "msg": str(exc)}, 400)
        except Exception as exc:
            return self._json({"ok": False, "msg": f"{type(exc).__name__}: {exc}"}, 500)
        nome = Path(caminho).name
        # guarda o nome do arquivo no perfil da persona para o fluxo achar
        cfg = ler_cfg()
        for p in cfg.get("personas", []):
            if p.get("nome") == persona:
                p["foto_perfil" if tipo == "perfil" else "foto_cta"] = nome
        gravar_cfg(cfg)
        self._json({"ok": True, "arquivo": nome})

    def _remover_arquivo(self, bruto: bytes):
        try:
            corpo = json.loads(bruto or b"{}")
        except ValueError:
            return self._json({"ok": False, "msg": "json invalido"}, 400)
        nome, tipo = corpo.get("nome", ""), corpo.get("tipo", "")
        try:
            ok = midias.remover_midia(nome, tipo)
        except ValueError as exc:
            return self._json({"ok": False, "msg": str(exc)}, 400)
        self._json({"ok": ok})

    def do_POST(self):
        global _processo
        tam = int(self.headers.get("Content-Length", 0))
        bruto = self.rfile.read(tam) if tam else b""
        if self.path == "/api/upload":
            return self._upload(bruto)
        if self.path == "/api/perfil/arquivo":
            return self._remover_arquivo(bruto)
        corpo = json.loads(bruto or b"{}")
        if self.path == "/api/config":
            gravar_cfg(corpo)
            self._json({"ok": True})
        elif self.path == "/api/iniciar":
            if _processo and _processo.poll() is None:
                self._json({"ok": False, "msg": "campanha ja rodando"})
                return
            try:
                (PASTA / "logs").mkdir(exist_ok=True)
                _processo = subprocess.Popen(
                    [sys.executable, "-u", str(PASTA / "campanha.py")],
                    cwd=str(PASTA),
                    stdout=open(PASTA / "logs" / "campanha_stdout.log", "ab"),
                    stderr=subprocess.STDOUT)
            except Exception as exc:
                self._json({"ok": False, "msg": f"spawn falhou: {type(exc).__name__}"})
                return
            ESTADO.write_text(json.dumps(
                {"rodando": True, "pid": _processo.pid, "iniciou": time.time(),
                 "itens": [], "mensagem": "campanha subindo...",
                 "log": []}, ensure_ascii=False), encoding="utf-8")
            self._json({"ok": True})
        elif self.path == "/api/parar":
            if _processo and _processo.poll() is None:
                _processo.terminate()
                est = json.loads(ESTADO.read_text(encoding="utf-8") or "{}")
                est["rodando"] = False
                est["mensagem"] = "interrompida pelo painel"
                ESTADO.write_text(json.dumps(est, ensure_ascii=False), encoding="utf-8")
                self._json({"ok": True})
            else:
                self._json({"ok": False, "msg": "não rodando"})
        else:
            self._json({"erro": "rota"}, 404)


def _servidor_de_teste():
    """Sobe o painel numa porta livre (thread daemon) e devolve a base URL."""
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    host, porta = servidor.server_address[:2]
    return f"http://{host}:{porta}"


if __name__ == "__main__":
    (PASTA / "logs").mkdir(exist_ok=True)
    if not CFG.exists():
        gravar_cfg(dict(CFG_PADRAO))
    print("painel em http://127.0.0.1:8530")
    ThreadingHTTPServer(("127.0.0.1", 8530), Handler).serve_forever()
