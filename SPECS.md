# Specs

O que o servidor precisa fazer, dividido em partes que dá para testar sem
janela (headless). Cada spec diz como é verificada e o estado atual.

```sh
uv run pytest                      # S1–S5: offline, servidores falsos, ~20 s
uv run python tests/live_smoke.py  # S6: sessão real, só leitura
```

Os testes offline usam um SIGAA falso local (`tests/fake_sigaa.py`) e um
Moodle falso (`tests/fake_moodle.py`), então rodam em CI sem conta nem rede.
O teste ao vivo usa a sessão salva por `sigaa-mcp login` e
`sigaa-mcp moodle-login`.

## S1 — Pacote e protocolo MCP · `test_s1_pacote_protocolo.py`

| # | Comportamento | Estado |
|---|---|---|
| 1.1 | Todos os módulos compilam | ✅ (estava quebrado: string com quebra de linha em `_file_result`) |
| 1.2 | As 62 ferramentas registram com descrição | ✅ (quebrado com `mcp` 2.x; fixado `mcp<2`) |
| 1.3 | Toda ação de escrita tem `confirmar=false` por padrão | ✅ |
| 1.4 | Sem sessão, `status` responde pelo stdio sem abrir janela | ✅ |
| 1.5 | `definir_cookie` → `perfil` → `esquecer_sessao` pelo stdio | ✅ |
| 1.6 | Moodle sem token explica `sigaa-mcp moodle-login` | ✅ |

## S2 — Sessão do SIGAA · `test_s2_sessao.py`

| # | Comportamento | Estado |
|---|---|---|
| 2.1 | Aceita o cookie em qualquer formato colado | ✅ |
| 2.2 | Valida no portal antes de salvar | ✅ |
| 2.3 | Cookie ruim não apaga a sessão boa | ✅ |
| 2.4 | Sem cookie, pede login | ✅ |
| 2.5 | Página do Radware Bot Manager vira mensagem clara | ✅ (novo: o SIGAA ganhou o Radware em 2026) |
| 2.6 | Página com Turnstile vira mensagem clara | ✅ |
| 2.7 | "Comportamento Inesperado" (estado JSF) vira mensagem clara | ✅ |
| 2.8 | Keepalive: falso sem cookie, verdadeiro com sessão, falso se expirou | ✅ |
| 2.9 | User-Agent honesto (`sigaa-ifsc-mcp/…`), sem fingir ser navegador | ✅ |
| 2.10 | Ferramenta com sessão expirada devolve como reconectar | ✅ |
| 2.11 | Login automático abre a janela em segundo plano e responde na hora | ✅ |
| 2.12 | Moodle não espera a trava do SIGAA | ✅ |

## S3 — Login por janela · `test_s3_login_navegador.py`

Roda o código real do login num Edge/Chromium headless contra o SIGAA falso.

| # | Comportamento | Estado |
|---|---|---|
| 3.1 | Captura o JSESSIONID quando o portal abre | ✅ (estava quebrado: o cookie tem `Path=/sigaa` e a busca era em `/`) |
| 3.2 | `login_navegador` valida, salva e devolve o nome | ✅ |
| 3.3 | Tempo esgotado devolve `None` sem travar | ✅ |
| 3.4 | Login real com o CAPTCHA | ✅ 03/12/2026, com navegador comum (o controlado pelo Playwright era recusado pelo Turnstile, erro 600010) |

## S4 — Grade de horários e navegação JSF · `test_s4_grade_e_jsf.py`

| # | Comportamento | Estado |
|---|---|---|
| 4.1–4.2 | Decodifica `24M34` em dia, aula e horário | ✅ |
| 4.3 | Padrões com validade (turmas flexíveis) | ✅ |
| 4.4 | Grade da semana usa só os padrões válidos na data | ✅ |
| 4.5 | Link `jsfcljs` vira o POST certo (com ViewState) | ✅ |
| 4.6–4.7 | Formulário por rótulo, checkbox, select, botão; campo errado explica | ✅ |
| 4.8 | Item do menu JSCookMenu → POST `jscook_action` | ✅ |
| 4.9 | Parsers com HTML real do SIGAA | ⏳ falta fixture: sai do S6 (`tests/live/html/`) |

## S5 — Moodle · `test_s5_moodle.py`

| # | Comportamento | Estado |
|---|---|---|
| 5.1 | Parâmetros no formato `a[0][b]` da API | ✅ |
| 5.2 | Login guarda só o token, nunca a senha | ✅ |
| 5.3 | Token inválido explica como logar | ✅ |
| 5.4–5.5 | Cursos com ligação ao SIGAA; busca por id, turma, nome | ✅ |
| 5.6 | Materiais acham links dentro de páginas e resumos | ✅ |
| 5.7 | Prazos | ✅ |
| 5.8 | Entrega sem `confirmar` é só prévia (nada sai) | ✅ |
| 5.9 | Entrega valida tipo, tamanho, formato e texto online | ✅ |
| 5.10 | Entrega confirmada: upload, salvar, finalizar com declaração | ✅ |
| 5.11 | Download com token | ✅ |
| 5.12–5.13 | Listas longas em páginas; curso grande devolve índice de seções | ✅ |
| 5.14 | Progresso por seção, com nomes e só pendentes | ✅ |
| 5.15 | Notas sem entidades HTML (`0&ndash;10`) | ✅ |
| 5.16 | `moodle_api` resume a lista de funções e recusa escrita | ✅ |

## S6 — Fumaça com a sessão real · `tests/live_smoke.py`

Sobe o servidor por stdio e chama ~45 ferramentas de leitura no SIGAA e no
Moodle de verdade. Gera `tests/live/relatorio.md` (ok/vazio/erro por
ferramenta) e grava o HTML bruto, que vira fixture do S4.9.

Resultado em 03/12/2026:

- **Moodle:** 17 ok, 8 vazio (cursos sem tarefas, prazos ou emblemas), 0 erro
  (o único erro é o site antigo, sem token configurado). Nenhuma saída é
  mais cortada no meio: conteúdo vira índice de seções, materiais vêm em
  páginas, progresso agrupado por seção (20 KB → 6 KB).
- **SIGAA:** ❌ bloqueado. Logo depois do login validado, o Radware Bot Manager
  passou a responder com CAPTCHA a toda requisição HTTP do servidor, logada
  ou não. Ver ponto de melhoria 4.

## S7 — Instalação · manual

| # | Comportamento | Estado |
|---|---|---|
| 7.1 | `install.ps1` no Windows registra no Claude Code e Desktop | 🧑 |
| 7.2 | `install.sh` no Arch (pacman uv/chromium) | 🧑 |

## Pontos de melhoria encontrados (ainda abertos)

1. ~~**Login automático trava a ferramenta por até 5 min.**~~ ✅ A janela abre
   em segundo plano e a ferramenta responde na hora (S2.11).
2. ~~**Ferramentas do Moodle usam a trava do SIGAA.**~~ ✅ Cada sistema tem a
   sua (S2.12).
3. **O cliente apaga os cookies a cada requisição.** `_client()` limpa o jar e
   repõe só o JSESSIONID, descartando o que o servidor manda (cookies do
   Radware `__uzm*`, JSESSIONID renovado). Pode causar bloqueios no meio da
   sessão. Confirmar no S6.
4. **Radware.** Hoje o User-Agent do MCP passa; um navegador sem desafio
   resolvido não. Se o IFSC apertar a regra, o acesso por HTTP para de
   funcionar, e o caminho certo é pedir ao IFSC um acesso de API, não
   contornar o bloqueio.
5. **O perfil do Edge usado no login entra na conta Microsoft do Windows.**
   Inofensivo, mas o perfil não fica isolado; dá para usar outro canal
   (Chromium) ou desligar o login implícito.
6. **Parsers do SIGAA sem teste com HTML real** (S4.9). Depende do S6.
7. **Sem CI.** Os testes offline podem rodar num GitHub Action (Linux,
   Chromium do Playwright para o S3).
