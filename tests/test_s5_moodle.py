"""S5 — Moodle: cliente da API e ferramentas, contra um Moodle falso.

Login troca usuário/senha por token e guarda só o token; erros viram
mensagens úteis; materiais acham links escondidos em páginas; a entrega de
tarefa valida as regras, mostra prévia e só envia com confirmar=true."""

from __future__ import annotations

import json

import pytest
from fake_moodle import TOKEN, FakeMoodle
from sigaa_mcp import moodle as moodle_mod
from sigaa_mcp.moodle import MoodleAuthError, MoodleClient, _flatten


def test_s5_1_parametros_no_formato_do_moodle():
    assert _flatten({"courseids": [1, 2], "plugindata": {"onlinetext_editor": {"text": "oi", "format": 1}}, "x": True}) == {
        "courseids[0]": "1",
        "courseids[1]": "2",
        "plugindata[onlinetext_editor][text]": "oi",
        "plugindata[onlinetext_editor][format]": "1",
        "x": "1",
    }


async def test_s5_2_login_guarda_so_o_token():
    fake = FakeMoodle()
    c = MoodleClient("https://moodle.test")
    fake.install(c)
    c.token = None
    with pytest.raises(MoodleAuthError, match="senha errados"):
        await c.login("fulana", "errada")
    info = await c.login("fulana", "certa")
    assert info["fullname"] == "Fulana de Tal"
    saved = moodle_mod.TOKEN_FILE.read_text(encoding="utf-8")
    assert TOKEN in saved and "certa" not in saved


async def test_s5_3_token_invalido_explica_como_logar(fake_moodle):
    from sigaa_mcp import moodle_tools

    moodle_tools.moodle("atual").token = "vencido"
    text = await moodle_tools.moodle_status()
    assert "inválido" in text and "moodle-login" in text


async def test_s5_4_cursos_com_ligacao_ao_sigaa(fake_moodle):
    from sigaa_mcp import moodle_tools

    cursos = json.loads(await moodle_tools.moodle_cursos())
    calc = next(c for c in cursos if c["id"] == 1191)
    assert calc["id_turma_sigaa"] == "57443" and calc["codigo_componente"] == "CAB22402"


@pytest.mark.parametrize("query", ["1146", "57001", "ALG22402 - ÁLGEBRA LINEAR", "algebra"])
async def test_s5_5_acha_curso_por_id_turma_nome(fake_moodle, query):
    from sigaa_mcp import moodle_tools

    assert (await moodle_tools.find_course("atual", query))["id"] == 1146


async def test_s5_6_materiais_incluem_links_de_paginas(fake_moodle):
    from sigaa_mcp import moodle_tools

    data = json.loads(await moodle_tools.moodle_materiais("algebra"))
    tipos = {(m.get("item"), m["tipo"]) for m in data["itens"]}
    assert ("Lista 1", "arquivo") in tipos
    assert ("(resumo da seção)", "youtube") in tipos
    assert ("Vídeos da unidade", "youtube") in tipos  # só aparece no conteúdo da página
    assert not any(m.get("arquivo") == "index.html" for m in data["itens"])


async def test_s5_7_prazos(fake_moodle):
    from sigaa_mcp import moodle_tools

    (evento,) = json.loads(await moodle_tools.moodle_prazos())
    assert evento["tipo"] == "assign" and evento["curso"].startswith("ÁLGEBRA")


async def test_s5_8_entrega_sem_confirmar_e_so_previa(fake_moodle, tmp_path):
    from sigaa_mcp import moodle_tools

    pdf = tmp_path / "trabalho.pdf"
    pdf.write_bytes(b"%PDF-1.4 pequeno")
    data = json.loads(await moodle_tools.moodle_enviar_tarefa("algebra", "Trabalho 1", arquivos=[str(pdf)], finalizar=True))
    assert data["previa"] is True and data["declaracao"] == "Este trabalho é meu."
    assert fake_moodle.uploads == []
    assert "mod_assign_save_submission" not in fake_moodle.names()


async def test_s5_9_entrega_valida_regras_da_tarefa(fake_moodle, tmp_path):
    from sigaa_mcp import moodle_tools

    docx = tmp_path / "trabalho.docx"
    docx.write_bytes(b"x" * 2000)
    text = await moodle_tools.moodle_enviar_tarefa("algebra", "Trabalho 1", arquivos=[str(docx)], texto="oi")
    assert "não aceita texto online" in text
    assert "passa do limite" in text
    assert "formato não aceito" in text


async def test_s5_10_entrega_confirmada_envia_e_finaliza(fake_moodle, tmp_path):
    from sigaa_mcp import moodle_tools

    pdf = tmp_path / "trabalho.pdf"
    pdf.write_bytes(b"%PDF-1.4 pequeno")
    data = json.loads(
        await moodle_tools.moodle_enviar_tarefa("algebra", "Trabalho 1", arquivos=[str(pdf)], finalizar=True, confirmar=True)
    )
    assert data["salvo"] and data["enviado_para_avaliacao"]
    assert len(fake_moodle.uploads) == 1
    save = dict(fake_moodle.calls)["mod_assign_save_submission"]
    assert save["plugindata[files_filemanager]"] == "555"
    assert dict(fake_moodle.calls)["mod_assign_submit_for_grading"]["acceptsubmissionstatement"] == "1"


async def test_s5_11_download_usa_token(fake_moodle, tmp_path, monkeypatch):
    from sigaa_mcp import moodle_tools

    text = await moodle_tools.moodle_baixar_arquivo("algebra", "lista1.pdf", pasta=str(tmp_path))
    assert "lista1.pdf" in text
    assert list(tmp_path.rglob("lista1*.pdf"))


def test_s5_12_listas_longas_em_paginas():
    from sigaa_mcp.moodle_tools import _page

    page = _page(list(range(130)), 3, 60)
    assert page["itens"] == list(range(120, 130)) and page["paginas"] == 3 and "proxima" not in page
    assert _page(list(range(130)), 1, 60)["proxima"].endswith("pagina=2")


async def test_s5_13_curso_grande_devolve_indice_de_secoes(fake_moodle, monkeypatch):
    from sigaa_mcp import moodle_tools

    monkeypatch.setattr(moodle_tools, "MAX_CHARS", 300)
    data = json.loads(await moodle_tools.moodle_conteudo("algebra"))
    assert "aviso" in data and data["secoes"][0] == {"n": 0, "secao": "Unidade 1", "itens": 3, "arquivos": 1}
    monkeypatch.setattr(moodle_tools, "MAX_CHARS", 20000)
    data = json.loads(await moodle_tools.moodle_conteudo("algebra", secao="unidade"))
    assert data["secoes"][0]["itens"][0]["nome"] == "Lista 1"


async def test_s5_14_progresso_com_nomes(fake_moodle):
    from sigaa_mcp import moodle_tools

    data = json.loads(await moodle_tools.moodle_progresso("algebra", somente_pendentes=True))
    assert (data["concluidas"], data["total"]) == (1, 2)
    assert data["secoes"] == [{"secao": "Unidade 1", "concluidas": 1, "total": 2, "pendentes": ["Vídeos da unidade"]}]


async def test_s5_15_notas_sem_entidades_html(fake_moodle):
    from sigaa_mcp import moodle_tools

    (item,) = json.loads(await moodle_tools.moodle_notas("algebra"))["notas"]
    assert item["intervalo"] == "0–10" and "media_turma" not in item


async def test_s5_16_api_resume_lista_de_funcoes(fake_moodle):
    from sigaa_mcp import moodle_tools

    data = json.loads(await moodle_tools.moodle_api("core_webservice_get_site_info"))
    assert data["functions"] == "500 funções disponíveis"
    assert "só funções de leitura" in await moodle_tools.moodle_api("mod_assign_save_submission")
