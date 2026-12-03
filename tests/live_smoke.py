"""S6 — Teste de fumaça com a sessão real, headless.

Sobe o servidor MCP por stdio, como o Claude faria, e chama todas as
ferramentas de LEITURA contra o SIGAA e o Moodle de verdade, usando a sessão
já salva (`sigaa-mcp login` / `sigaa-mcp moodle-login`). Nada é enviado:
ferramentas de escrita só rodam sem `confirmar` (prévia).

    uv run python tests/live_smoke.py              # tudo
    uv run python tests/live_smoke.py sigaa        # só SIGAA
    uv run python tests/live_smoke.py moodle       # só Moodle

Saídas em tests/live/ (no .gitignore: têm dados pessoais):
  relatorio.md       ok / vazio / erro por ferramenta, com tempo e trecho
  saidas/<tool>.txt  resposta completa de cada ferramenta
  html/              HTML bruto de cada página do SIGAA (para fixtures)
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

OUT = Path(__file__).parent / "live"

ERROR_PATTERNS = re.compile(
    r"^(Erro|Moodle:|SIGAA|Nenhum|Não |Login|A sessão|O token|O SIGAA|Item de menu|Esta página|Curso \"|\".*\" não|"
    r"Traceback|Error executing tool)",
)


def classify(text: str, is_error: bool) -> str:
    if is_error or ERROR_PATTERNS.match(text.strip()):
        return "erro"
    try:
        data = json.loads(text)
    except ValueError:
        return "ok" if text.strip() else "vazio"

    def empty(v) -> bool:
        if isinstance(v, (list, str)):
            return not v
        if isinstance(v, dict):
            return all(empty(x) for k, x in v.items() if k not in ("turma", "curso", "mes"))
        return v is None

    return "vazio" if empty(data) else "ok"


def first(text: str, *keys: str) -> str | None:
    """Primeiro valor de uma das chaves numa lista JSON (para encadear chamadas)."""
    try:
        data = json.loads(text)
    except ValueError:
        return None
    items = data if isinstance(data, list) else next((v for v in data.values() if isinstance(v, list)), [])
    for item in items:
        for k in keys:
            if isinstance(item, dict) and item.get(k):
                return str(item[k])
    return None


async def run(which: str) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    env = dict(os.environ)
    env.update(
        SIGAA_AUTO_LOGIN="0",  # sem janela no meio do teste
        SIGAA_KEEPALIVE_MIN="0",
        SIGAA_RECORD_DIR=str(OUT / "html"),
        SIGAA_DOWNLOAD_DIR=str(OUT / "downloads"),
    )
    params = StdioServerParameters(
        command=sys.executable, args=["-c", "from sigaa_mcp.server import main; main()"], env=env
    )
    shutil.rmtree(OUT / "saidas", ignore_errors=True)
    (OUT / "saidas").mkdir(parents=True, exist_ok=True)
    rows: list[tuple[str, str, float, str]] = []

    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()

        async def call(name: str, **args) -> str:
            t0 = time.perf_counter()
            try:
                r = await asyncio.wait_for(session.call_tool(name, args), timeout=120)
                text = "\n".join(c.text for c in r.content if hasattr(c, "text"))
                status = classify(text, r.isError)
            except Exception as e:  # noqa: BLE001
                text, status = f"{type(e).__name__}: {e}", "erro"
            dt = time.perf_counter() - t0
            label = name + (f"({', '.join(f'{k}={v!r}' for k, v in args.items())})" if args else "")
            rows.append((label, status, dt, re.sub(r"\s+", " ", text)[:160]))
            (OUT / "saidas" / f"{len(rows):02d}_{name}.txt").write_text(f"{label}\n\n{text}", encoding="utf-8")
            print(f"{status:5} {dt:5.1f}s  {label}", flush=True)
            return text

        if which in ("tudo", "sigaa"):
            if "Sessão válida" not in await call("status"):
                print("\nSem sessão do SIGAA. Rode `sigaa-mcp login` e repita.")
            else:
                for name in ("perfil", "atividades", "menu_portal", "grade_horarios", "calendario_academico",
                             "boletim", "historico", "atestado_matricula", "declaracao_vinculo"):
                    await call(name)
                turmas = await call("turmas")
                await call("turmas", todos_periodos=True)
                turma = first(turmas, "codigo", "nome")
                if turma:
                    for name in ("notas", "frequencia", "tarefas", "avaliacoes", "noticias", "topicos", "arquivos"):
                        await call(name, turma=turma)
                    await call("secao_turma", turma=turma, secao="Participantes")
                    await call("secao_turma", turma=turma, secao="Plano de Ensino")
                busca = await call("buscar_turmas", disciplina="CALCULO")
                turma_id = first(busca, "id")
                if turma_id:
                    await call("detalhes_turma", id=turma_id)
                await call("buscar_componentes", nome="CALCULO")
                await call("pagina_atual")
                await call("links_pagina")
                await call("formularios_pagina")

        if which in ("tudo", "moodle"):
            if "Moodle OK" not in await call("moodle_status"):
                print("\nSem token do Moodle. Rode `sigaa-mcp moodle-login` e repita.")
            else:
                cursos = await call("moodle_cursos")
                await call("moodle_cursos", classificacao="em_andamento")
                for name in ("moodle_prazos", "moodle_calendario", "moodle_notas", "moodle_emblemas",
                             "moodle_avisos", "moodle_mensagens", "moodle_notificacoes", "moodle_tarefas"):
                    await call(name)
                await call("moodle_buscar_cursos", texto="calculo")
                curso = first(cursos, "id")
                if curso:
                    for name in ("moodle_conteudo", "moodle_materiais", "moodle_progresso", "moodle_questionarios",
                                 "moodle_foruns"):
                        await call(name, curso=curso)
                    await call("moodle_conteudo", curso=curso, secao="1")
                    await call("moodle_materiais", curso=curso, pagina=2)
                    await call("moodle_progresso", curso=curso, somente_pendentes=True)
                    await call("moodle_notas", curso=curso)
                    await call("moodle_tarefas", curso=curso)
                    await call("moodle_buscar_material", texto="lista", curso=curso)
                await call("moodle_buscar_material", texto="video")
                await call("moodle_api", funcao="core_webservice_get_site_info")
            await call("moodle_status", site="antigo")

    counts = {s: sum(1 for r in rows if r[1] == s) for s in ("ok", "vazio", "erro")}
    lines = [
        f"# Fumaça ao vivo — {time.strftime('%d/%m/%Y %H:%M')}",
        "",
        f"ok: {counts['ok']} · vazio: {counts['vazio']} · erro: {counts['erro']}",
        "",
        "| # | ferramenta | resultado | tempo | início da resposta |",
        "|---|---|---|---|---|",
    ]
    for i, (label, status, dt, snippet) in enumerate(rows, 1):
        lines.append(f"| {i} | `{label}` | {status} | {dt:.1f}s | {snippet.replace('|', '/')} |")
    (OUT / "relatorio.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n{counts}  ->  {OUT / 'relatorio.md'}")
    return 1 if counts["erro"] else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(run(sys.argv[1] if len(sys.argv) > 1 else "tudo")))
