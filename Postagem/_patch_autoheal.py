import io

p = "create_account.py"
s = io.open(p, encoding="utf-8").read()

# reconexao em processo (atualiza o MESMO objeto p/ nao invalidar referencias)
s = s.replace('''def _clicar_bounds(d, b, fy=0.5):''',
'''def _reconectar(d):
    """Reabre tunel e troca o estado do Device no lugar (auto-cura de 'offline')."""
    try:
        serial = getattr(d, "serial", None) or _serial_global
        if not serial:
            return False
        garantir_para_serial(serial, PASTA / "devices.json")
        novo = u2.connect(serial)
        try:
            d.__dict__.update(novo.__dict__)
        except Exception:
            pass
        return True
    except Exception:
        return False


def _com_retry(fn, d, *a, **kw):
    for tent in range(3):
        try:
            return fn(d, *a, **kw)
        except Exception:
            if tent == 2 or not _reconectar(d):
                raise
            time.sleep(1.0)


def _clicar_bounds(d, b, fy=0.5):''')

# dump com auto-cura
s = s.replace('''def dump_xml(d) -> str:
    try:
        return d.dump_hierarchy()
    except Exception:
        return ""''',
'''def dump_xml(d) -> str:
    try:
        return d.dump_hierarchy()
    except Exception:
        if _reconectar(d):
            try:
                return d.dump_hierarchy()
            except Exception:
                return ""
        return ""''')

# swipe das rodas com retry
s = s.replace('''    def arrasta(inicio, fim):
        for _ in range(3):
            try:
                d.swipe(cx, inicio, cx, fim, 0.16)
                return True
            except Exception:
                time.sleep(0.4)
        return False''',
'''    def arrasta(inicio, fim):
        for _ in range(3):
            try:
                d.swipe(cx, inicio, cx, fim, 0.16)
                return True
            except Exception:
                _reconectar(d)
                time.sleep(0.6)
        return False''')

io.open(p, "w", encoding="utf-8", newline="").write(s)
print("ok")
