"""S1 — Pacote e protocolo MCP.

O servidor importa, registra todas as ferramentas com descrição e responde
pelo stdio como um cliente MCP real (Claude Code/Desktop) o chamaria."""

from __future__ import annotations

import ast
import os
import sys
from pathlib import Path

from conftest import TEST_ENV
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SRC = Path(__file__).parents[1] / "src" / "sigaa_mcp"


def test_s1_1_todos_os_modulos_compilam():
    for path in SRC.glob("*.py"):
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


async def test_s1_2_ferramentas_registradas_com_descricao():
    from sigaa_mcp import server

    tools = await server.mcp.list_tools()
    names = {t.name for t in tools}
    assert len(tools) >= 60
    assert {"status", "login_navegador", "grade_horarios", "moodle_status", "moodle_enviar_tarefa"} <= names
    sem_descricao = [t.name for t in tools if not (t.description or "").strip()]
    assert sem_descricao == []


async def test_s1_3_acoes_de_escrita_exigem_confirmar():
    from sigaa_mcp import server

    escrita = {"enviar_formulario", "enviar_tarefa", "moodle_enviar_tarefa", "moodle_postar_forum",
               "moodle_responder_forum", "moodle_enviar_mensagem"}
    for t in await server.mcp.list_tools():
        if t.name in escrita:
            props = t.inputSchema.get("properties", {})
            assert "confirmar" in props, t.name
            assert props["confirmar"].get("default") is False, t.name


def _params() -> StdioServerParameters:
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "SYSTEMROOT", "TEMP", "TMP", "HOME", "USERPROFILE")}
    env.update(TEST_ENV)
    return StdioServerParameters(
        command=sys.executable, args=["-c", "from sigaa_mcp.server import main; main()"], env=env
    )


async def test_s1_4_stdio_sem_sessao_responde_sem_abrir_navegador(fake_sigaa):
    async with stdio_client(_params()) as (read, write), ClientSession(read, write) as session:
        init = await session.initialize()
        # O cliente MCP põe estas instruções no contexto do agente.
        assert "login_navegador" in init.instructions and "Radware" in init.instructions
        result = await session.call_tool("status", {})
        text = result.content[0].text
        assert "Nenhum cookie" in text and "login_navegador" in text


async def test_s1_5_stdio_cookie_valido_e_perfil(fake_sigaa):
    async with stdio_client(_params()) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        r = await session.call_tool("definir_cookie", {"cookie": "JSESSIONID=SESSAO-OK; Path=/sigaa"})
        assert "FULANA DE TAL" in r.content[0].text
        r = await session.call_tool("perfil", {})
        assert "2026000001" in r.content[0].text
        r = await session.call_tool("esquecer_sessao", {})
        assert "apagado" in r.content[0].text


async def test_s1_6_stdio_moodle_sem_token_explica_o_login(fake_sigaa):
    async with stdio_client(_params()) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        r = await session.call_tool("moodle_status", {})
        assert "moodle-login" in r.content[0].text
