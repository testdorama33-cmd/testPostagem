"""
phonegrid.py — Cliente HTTP da API local do PhoneGrid.

Base: http://127.0.0.1:30000
Todas as funções retornam o campo "data" do JSON de resposta.
Se o PhoneGrid não estiver aberto, requests propaga ConnectionError — esperado.
Sem retry interno: quem chama decide.
Nenhuma credencial hardcoded.
"""

from __future__ import annotations

import time

import requests

BASE_URL = "http://127.0.0.1:30000"


class PhoneGrid:
    def __init__(self, base_url: str = BASE_URL):
        self.base_url = base_url.rstrip("/")
        self.sessao = requests.Session()

    def _post(self, path: str, payload: dict, timeout: float = 90):
        url = f"{self.base_url}{path}"
        ultimo_exc: Exception | None = None
        for tentativa in range(2):
            try:
                resp = self.sessao.post(url, json=payload, timeout=timeout)
                break
            except requests.ConnectionError as exc:
                # 10054/keep-alive: o servidor local derruba conexoes ociosas
                # (principalmente durante boot de instancia). Transporte only:
                # reabre a conexao e tenta 1x. Erros de LOGICA sao quem chama
                # que decide.
                ultimo_exc = exc
                try:
                    self.sessao.close()
                except Exception:
                    pass
                time.sleep(0.5)
        else:
            raise ConnectionError(
                f"PhoneGrid inacessivel em {url} — o app esta aberto? ({ultimo_exc!r})"
            )
        try:
            corpo = resp.json()
        except ValueError:
            raise RuntimeError(
                f"[{path}] resposta nao-JSON (HTTP {resp.status_code}): {resp.text[:500]}"
            )
        if corpo.get("code") != 0:
            raise RuntimeError(f"[{path}] corpo completo da resposta: {corpo}")
        return corpo.get("data")

    # ------------------------------------------------------------------ #
    # Instâncias                                                         #
    # ------------------------------------------------------------------ #
    def listar(self, timeout: float = 90):
        """POST /api/cloudphone/page — lista de perfis."""
        return self._post("/api/cloudphone/page", {"page": 1, "pageSize": 100}, timeout)

    def info(self, cid, timeout: float = 90):
        """POST /api/cloudphone/info — detalhe de uma instância."""
        return self._post("/api/cloudphone/info", {"id": cid}, timeout)

    def adb(self, ids, ligar: bool, timeout: float = 90):
        """POST /api/cloudphone/updateAdb — liga/desliga ADB em lote.
        Nota de schema: o campo esperado e 'enableAdb' (nao 'enable')."""
        return self._post("/api/cloudphone/updateAdb", {"ids": ids, "enableAdb": ligar}, timeout)

    def shell(self, cid, cmd: str, timeout: float = 90):
        """POST /api/cloudphone/exeCommand — comando arbitrário na instância."""
        return self._post("/api/cloudphone/exeCommand", {"id": cid, "command": cmd}, timeout)

    # ------------------------------------------------------------------ #
    # Apps                                                               #
    # ------------------------------------------------------------------ #
    def apps_instalados(self, cid, timeout: float = 90):
        """POST /api/cloudphone/app/installedList."""
        return self._post("/api/cloudphone/app/installedList", {"id": cid}, timeout)

    def instalar(self, cid, pkg: str, timeout: float = 120):
        """POST /api/cloudphone/app/install."""
        return self._post("/api/cloudphone/app/install", {"id": cid, "packageName": pkg}, timeout)

    def start_app(self, cid, pkg: str, timeout: float = 90):
        """POST /api/cloudphone/app/start."""
        return self._post("/api/cloudphone/app/start", {"id": cid, "packageName": pkg}, timeout)

    def stop_app(self, cid, pkg: str, timeout: float = 90):
        """POST /api/cloudphone/app/stop."""
        return self._post("/api/cloudphone/app/stop", {"id": cid, "packageName": pkg}, timeout)

    # ------------------------------------------------------------------ #
    # Energia / máquina                                                  #
    # ------------------------------------------------------------------ #
    def power(self, cid, on: bool, timeout: float = 90):
        """POST /api/cloudphone/powerOn ou /api/cloudphone/powerOff."""
        path = "/api/cloudphone/powerOn" if on else "/api/cloudphone/powerOff"
        return self._post(path, {"id": cid}, timeout)

    def resetar(self, cid, timeout: float = 120):
        """POST /api/cloudphone/newMachine — reset/factory da instância."""
        return self._post("/api/cloudphone/newMachine", {"id": cid}, timeout)

    # ------------------------------------------------------------------ #
    # Proxy                                                              #
    # ------------------------------------------------------------------ #
    def proxy_listar(self, timeout: float = 90):
        """POST /api/proxyInfo/page."""
        return self._post("/api/proxyInfo/page", {"page": 1, "pageSize": 100}, timeout)


def criar_cliente(base_url: str = BASE_URL) -> PhoneGrid:
    """Atalho: retorna uma instância pronta do cliente."""
    return PhoneGrid(base_url)
