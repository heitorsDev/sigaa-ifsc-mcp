"""S4 — Grade de horários (códigos do SIGAA) e navegação JSF.

Lógica pura, com HTML mínimo escrito à mão a partir dos seletores que o
código usa. Fixtures das páginas reais entram pelo live_smoke.py."""

from __future__ import annotations

from datetime import date

import pytest
from sigaa_mcp import pages, schedule
from sigaa_mcp.client import Page, SigaaError

# ---- grade -----------------------------------------------------------------


def test_s4_1_decodifica_codigo_de_horario():
    aulas = schedule.decode("24M34", schedule.DEFAULT_SLOTS)
    assert [(a["dia"], a["aula"], a["inicio"]) for a in aulas] == [
        ("Segunda", 3, "09:40"), ("Segunda", 4, "10:35"), ("Quarta", 3, "09:40"), ("Quarta", 4, "10:35"),
    ]


def test_s4_2_aula_fora_da_grade_fica_sem_horario():
    (aula,) = schedule.decode("5T9", schedule.DEFAULT_SLOTS)
    assert aula["dia"] == "Quinta" and aula["inicio"] == ""


def test_s4_3_padroes_com_validade():
    pats = schedule.parse_patterns("4T34 6T12 (03/08/2026 - 22/09/2026), 3N12 (23/09/2026 - 22/12/2026)")
    assert [p["codigos"] for p in pats] == ["4T34 6T12", "3N12"]
    assert pats[1]["inicio"] == "23/09/2026"
    assert schedule.parse_patterns("35M12") == [{"codigos": "35M12", "inicio": "", "fim": ""}]


def test_s4_4_grade_da_semana_respeita_validade():
    curso = {
        "codigo": "CAB22402",
        "nome": "CÁLCULO II",
        "padroes": schedule.parse_patterns("2M12 (03/08/2026 - 30/09/2026), 4N34 (01/10/2026 - 22/12/2026)"),
    }
    ativos = schedule.active_patterns(curso, date(2026, 11, 10))
    assert [p["codigos"] for p in ativos] == ["4N34"]
    grade = schedule.week_grid([curso], schedule.DEFAULT_SLOTS, date(2026, 11, 10))
    assert "Quarta" in str(grade) and "Segunda" not in str(grade)


# ---- JSF -------------------------------------------------------------------

JSF_HTML = """<html><body>
<form id="formTurma" action="/sigaa/portais/discente/turmas.jsf" method="post">
  <input type="hidden" name="formTurma" value="formTurma">
  <input type="hidden" name="javax.faces.ViewState" value="j_id9">
  <a href="#" onclick="if(typeof jsfcljs == 'function'){jsfcljs(document.getElementById('formTurma'),{'formTurma:j_id1':'formTurma:j_id1','idTurma':'57443'},'');}return false">CÁLCULO II</a>
</form>
<form id="busca" action="/sigaa/busca.jsf" method="post">
  <label for="busca:nome">Nome do componente</label><input id="busca:nome" name="busca:nome" value="">
  <input type="checkbox" name="busca:checkNome">
  <select name="busca:nivel"><option value="G">Graduação</option><option value="T" selected>Técnico</option></select>
  <input type="file" name="busca:arquivo">
  <input type="submit" name="busca:buscar" value="Buscar"><input type="submit" name="busca:cancelar" value="Cancelar">
</form>
<form id="form_menu_discente" action="/sigaa/portais/discente/discente.jsf" method="post">
  <input type="hidden" name="jscook_action" value=""><input type="hidden" name="javax.faces.ViewState" value="j_id9">
</form>
<script>var menuDiscente = [[null, 'Ensino', null, null, null,
  [null, 'Comprovante de Matrícula', 'menu_form_menu_discente_j_id_jsp:A]#{ matriculaGraduacao.verComprovanteSolicitacoes }', null, null]]];
cmDraw('menuDiscente', menuDiscente);</script>
</body></html>"""


@pytest.fixture
def page() -> Page:
    return Page("https://sig.ifsc.edu.br/sigaa/portais/discente/discente.jsf", 200, JSF_HTML)


def test_s4_5_link_jsf_vira_post(page):
    onclick = page.soup.find("a")["onclick"]
    form = page.parse_jsfcljs(onclick)
    assert form.action.endswith("/sigaa/portais/discente/turmas.jsf")
    assert form.values["idTurma"] == "57443"
    assert form.values["javax.faces.ViewState"] == "j_id9"


def test_s4_6_formulario_por_rotulo_e_botao(page):
    form, files, changed = pages.build_form(page, "busca", {"Nome do componente": "Cálculo", "busca:checkNome": True}, "Buscar")
    assert form.values["busca:nome"] == "Cálculo"
    assert form.values["busca:checkNome"] == "on"
    assert form.values["busca:nivel"] == "T"
    assert form.values["busca:buscar"] == "Buscar" and "busca:cancelar" not in form.values
    assert files == ["busca:arquivo"]


def test_s4_7_campo_inexistente_explica(page):
    with pytest.raises(SigaaError, match="não existe"):
        pages.build_form(page, "busca", {"Campo que não existe": "x"}, None)


def test_s4_8_menu_do_portal(page):
    item = pages.find_menu_item(page, "verComprovanteSolicitacoes")
    assert item["texto"] == "Comprovante de Matrícula"
    form = pages.menu_form(page, item["acao"])
    assert form.values["jscook_action"].endswith("verComprovanteSolicitacoes }")
    assert form.values["form_menu_discente"] == "form_menu_discente"
