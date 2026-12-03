"""SIGAA falso, local, para testar sessão e login sem rede e sem CAPTCHA.

Imita só o que o cliente usa para autenticar: tela de login, portal do
discente com sessão válida, redirecionamento para expirada.jsp e as páginas
de bloqueio (Turnstile e Radware). As páginas reais ficam em fixtures
gravadas pelo live_smoke.py.
"""

from __future__ import annotations

import threading
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VALID_SESSION = "SESSAO-OK"

PORTAL_HTML = """<html><head><meta charset="iso-8859-1"></head><body>
<div id="info-usuario">
  <p class="usuario"><span>FULANA DE TAL</span></p>
  <p class="periodo-atual">Semestre atual: <strong>2026.2</strong></p>
</div>
<div id="perfil-docente"><table>
  <tr><td>Matrícula:</td><td>2026000001</td></tr>
  <tr><td>Curso:</td><td>ENGENHARIA</td></tr>
</table></div>
</body></html>"""

LOGIN_HTML = """<html><body>
<form action="/sigaa/logar.do" method="post">
  <input name="user.login"><input type="password" name="user.senha">
</form>
<script>
  // O "usuário" deste teste entra sozinho depois de meio segundo.
  setTimeout(function () { location.href = "/sigaa/logar.do?dispatch=logOn"; }, 500);
</script>
</body></html>"""


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # silencioso nos testes
        pass

    def _cookie(self) -> str | None:
        jar = SimpleCookie(self.headers.get("Cookie", ""))
        return jar["JSESSIONID"].value if "JSESSIONID" in jar else None

    def _send(self, status: int, body: str = "", headers: dict | None = None, charset: str = "iso-8859-1"):
        data = body.encode(charset)
        self.send_response(status)
        self.send_header("Content-Type", f"text/html; charset={charset}")
        self.send_header("Content-Length", str(len(data)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):  # noqa: N802
        path = self.path.split("?")[0]
        self.server.requests.append((path, self._cookie(), self.headers.get("User-Agent")))
        if path == "/sigaa/verTelaLogin.do":
            self._send(200, LOGIN_HTML)
        elif path == "/sigaa/logar.do":
            self._send(
                302,
                headers={
                    "Set-Cookie": f"JSESSIONID={VALID_SESSION}; Path=/sigaa; HttpOnly",
                    "Location": "/sigaa/portais/discente/discente.jsf",
                },
            )
        elif path == "/sigaa/portais/discente/discente.jsf":
            if self._cookie() == VALID_SESSION:
                self._send(200, PORTAL_HTML)
            else:
                self._send(302, headers={"Location": "/sigaa/expirada.jsp"})
        elif path == "/sigaa/expirada.jsp":
            self._send(200, "<html><body>Sua sessão expirou.</body></html>")
        elif path == "/sigaa/bloqueio-radware":
            self._send(302, headers={"Location": "/validate.perfdrive.com/abc/"})
        elif path.startswith("/validate.perfdrive.com"):
            self._send(200, "<html><title>Radware Bot Manager Captcha</title></html>")
        elif path == "/sigaa/bloqueio-turnstile":
            self._send(200, '<html><div class="cf-turnstile" data-sitekey="x"></div></html>')
        elif path == "/sigaa/erro-jsf":
            self._send(200, "<html><body>Comportamento Inesperado!</body></html>")
        else:
            self._send(404, "não encontrado")


class FakeSigaa:
    def __init__(self) -> None:
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.httpd.requests = []
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    @property
    def requests(self) -> list[tuple[str, str | None, str | None]]:
        return self.httpd.requests

    def close(self) -> None:
        self.httpd.shutdown()
