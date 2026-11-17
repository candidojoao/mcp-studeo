"""MCP do Studeo (somente leitura).

Usa o SDK oficial `mcp` 2.x (MCPServer, o antigo FastMCP). Toda a comunicação com a API
passa por `studeo_client.StudeoClient` (allowlist, 1 req/s, cache, 401 → token expirado).

Regras (ver CLAUDE.md):
- Só tools de leitura; nenhuma rota de escrita/telemetria é chamada.
- Saídas enxutas e sem dados pessoais (RA, e-mails, nomes de alunos/coordenação).
- Atividades: só listagem, datas e status, nunca enunciados.
"""

from __future__ import annotations

import html
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from mcp.server.mcpserver import MCPServer

from studeo_client import StudeoClient, StudeoErro, seg

# O httpx loga cada URL em INFO (hashes e o token fixo da CDN): manter só avisos/erros.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

TZ = ZoneInfo("America/Sao_Paulo")
PASTA_MATERIAIS = Path.home() / "studeo" / "materiais"
DOWNLOAD_BASE = "/central-anexo-api-controller/api-conteudo/download"
POR_PAGINA = 10

mcp = MCPServer(
    "studeo",
    instructions=(
        "Acesso somente leitura ao Studeo (UniCesumar) do próprio aluno. "
        "Use listar_disciplinas para obter os shortnames. Não gere respostas de atividades "
        "avaliadas nem posts de fórum em nome do aluno."
    ),
)
cliente = StudeoClient()


# ---------------------------------------------------------------------------
# Utilitários de formatação / filtragem
# ---------------------------------------------------------------------------


def _data(ms: Any) -> str | None:
    """Epoch ms → 'AAAA-MM-DD HH:MM' (horário de Brasília)."""
    if not isinstance(ms, (int, float)) or ms <= 0:
        return None
    return datetime.fromtimestamp(ms / 1000, TZ).strftime("%Y-%m-%d %H:%M")


def _texto(s: Any, limite: int = 600) -> str | None:
    """HTML → texto simples, truncado."""
    if not isinstance(s, str) or not s.strip():
        return None
    s = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</div>", "\n", s)
    s = html.unescape(re.sub(r"<[^>]+>", "", s))
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n", s).strip()
    return s if len(s) <= limite else s[: limite - 1].rstrip() + "…"


def _limpo(d: dict[str, Any]) -> dict[str, Any]:
    """Remove chaves vazias para deixar a resposta enxuta."""
    return {k: v for k, v in d.items() if v not in (None, "", [], {})}


def _lista(dados: Any) -> list[dict[str, Any]]:
    if isinstance(dados, dict) and isinstance(dados.get("listData"), list):
        dados = dados["listData"]
    return [x for x in dados if isinstance(x, dict)] if isinstance(dados, list) else []


def _nome_arquivo(s: str, limite: int = 80) -> str:
    s = re.sub(r"[^\w\-. ]+", "", s, flags=re.UNICODE).strip(" .")
    s = re.sub(r"\s+", " ", s)
    return (s[:limite].rstrip(" .") or "sem_nome")


def _erro(e: StudeoErro) -> dict[str, str]:
    return {"erro": str(e)}


# ---------------------------------------------------------------------------
# Consultas reutilizadas (com cache no cliente)
# ---------------------------------------------------------------------------


async def _disciplinas(todas: bool = False) -> list[dict[str, Any]]:
    rota = "/ambiente-api-controller/api/aluno/disciplina" + ("" if todas else "/matriculados")
    return _lista(await cliente.get_json(rota, "disciplinas"))


async def _disciplina(shortname: str) -> dict[str, Any]:
    if not re.fullmatch(r"\d{4}_[A-Za-z0-9_\-]+", shortname or ""):
        raise StudeoErro("shortname inválido; use listar_disciplinas para ver os disponíveis")
    info = await cliente.get_json(f"/ambiente-api-controller/api/disciplina/shortname/{seg(shortname)}", "disciplina")
    if not isinstance(info, dict):
        raise StudeoErro("disciplina não encontrada")
    return info


async def _cd_curso() -> str:
    ds = await _disciplinas()
    if not ds:
        ds = await _disciplinas(todas=True)
    if not ds:
        raise StudeoErro("nenhuma disciplina encontrada para descobrir o curso")
    info = await _disciplina(ds[0]["cdShortname"])
    cd = (info.get("idCurso") or {}).get("cdCurso")
    if not cd:
        raise StudeoErro("não foi possível descobrir o código do curso")
    return cd


def _resumo_disciplina(d: dict[str, Any]) -> dict[str, Any]:
    return _limpo(
        {
            "shortname": d.get("cdShortname"),
            "nome": d.get("nmDisciplina"),
            "codigo": d.get("cdDisciplina"),
            "periodo": f"{d.get('ano')}/{d.get('semestre')}" if d.get("ano") else None,
            "situacao": d.get("tpMatricula"),
            "digital": d.get("flDigital") or None,
        }
    )


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------


@mcp.tool()
async def listar_disciplinas(incluir_historico: bool = False) -> dict[str, Any]:
    """Lista as disciplinas do aluno (shortname, nome, código, período).

    Por padrão só as matriculadas no semestre atual; `incluir_historico=True` traz também
    as de semestres anteriores. O `shortname` é o parâmetro das demais tools.
    """
    try:
        ds = await _disciplinas(todas=incluir_historico)
    except StudeoErro as e:
        return _erro(e)
    ds.sort(key=lambda d: (-(d.get("ano") or 0), -(d.get("semestre") or 0), d.get("nmDisciplina") or ""))
    return {"total": len(ds), "disciplinas": [_resumo_disciplina(d) for d in ds]}


@mcp.tool()
async def conteudo_disciplina(shortname: str) -> dict[str, Any]:
    """Visão geral de uma disciplina: curso, progresso por tipo de conteúdo,
    unidades/aulas conceituais e próximos eventos do plano de estudo."""
    try:
        info = await _disciplina(shortname)
        acomp = _lista(
            await cliente.get_json(
                f"/objeto-ensino-api-controller/api/acompanhamento/acompanhamento-geral/{seg(shortname)}", "conteudo"
            )
        )
        aulas = _lista(
            await cliente.get_json(
                f"/objeto-ensino-api-controller/api/arquivo/aula-conceitual/{seg(shortname)}", "conteudo"
            )
        )
        proximos = _lista(
            await cliente.get_json(
                f"/objeto-ensino-api-controller/api/plano-estudo/list-next/{seg(shortname)}/{POR_PAGINA}/0", "prazos"
            )
        )
    except StudeoErro as e:
        return _erro(e)

    curso = info.get("idCurso") or {}
    return _limpo(
        {
            "nome": info.get("nmDisciplina"),
            "codigo": info.get("cdDisciplina"),
            "periodo": f"{info.get('ano')}/{info.get('semestre')}",
            "curso": curso.get("nmCurso"),
            "digital": info.get("flDigital") or None,
            "progresso": [
                _limpo(
                    {
                        "tipo": a.get("tipo"),
                        "concluido": a.get("concluido"),
                        "total": a.get("total"),
                        "percentual": a.get("percentual"),
                    }
                )
                for a in acomp
            ],
            "unidades": [
                _limpo(
                    {
                        "unidade": u.get("descricao"),
                        "legenda": u.get("cdLegenda"),
                        "itens": [
                            _limpo({"titulo": i.get("descricaoArquivo"), "visualizado": i.get("visualizado")})
                            for i in sorted(u.get("arquivoItemList") or [], key=lambda i: i.get("ordem") or 0)
                            if isinstance(i, dict)
                        ],
                    }
                )
                for u in aulas
            ],
            "proximos_eventos": [
                _limpo(
                    {
                        "evento": p.get("dsPlanoDeEstudoTipoEvento"),
                        "subtipo": p.get("dsPlanoDeEstudoSubTipoEvento"),
                        "inicio": _data(p.get("dhInicial")),
                        "fim": _data(p.get("dhFinal")),
                    }
                )
                for p in proximos
            ],
        }
    )


async def _materiais(shortname: str) -> list[dict[str, Any]]:
    """Lista unificada de apostilas e arquivos gerais, com hash (uso interno)."""
    apostilas = _lista(
        await cliente.get_json(f"/objeto-ensino-api-controller/api/material-estudo/{seg(shortname)}", "materiais")
    )
    arquivos = _lista(
        await cliente.get_json(f"/ambiente-api-controller/api/arquivo/disciplina/{seg(shortname)}", "materiais")
    )
    itens: list[dict[str, Any]] = []
    for a in apostilas:
        itens.append(
            {
                "id": f"apostila-{a.get('idApostila') or a.get('idArquivo')}",
                "origem": "apostila",
                "titulo": a.get("titulo") or a.get("descricao") or "apostila",
                "descricao": a.get("descricao"),
                "tipo": "pdf",
                # algumas apostilas trazem o hash já com ".pdf" no fim
                "_hash": re.sub(r"\.pdf$", "", a.get("nomeArquivoHash") or "", flags=re.IGNORECASE),
            }
        )
    for a in arquivos:
        itens.append(
            {
                "id": f"arquivo-{a.get('idArquivoGeral') or a.get('idArquivo')}",
                "origem": "arquivo",
                "titulo": a.get("titulo") or a.get("descricao") or "arquivo",
                "descricao": a.get("descricao"),
                "tipo": (a.get("tipo") or "").lower().lstrip("."),
                "categoria": a.get("nomeCategoria"),
                "link_externo": a.get("dsUrl"),
                "_hash": a.get("nomeArquivoHash"),
            }
        )
    return itens


@mcp.tool()
async def listar_materiais(shortname: str) -> dict[str, Any]:
    """Lista apostilas e arquivos (PDF, DOCX...) de uma disciplina.

    Use o `id` retornado em `baixar_material(shortname, id)`.
    """
    try:
        itens = await _materiais(shortname)
    except StudeoErro as e:
        return _erro(e)
    saida = []
    for i in itens:
        d = {k: v for k, v in i.items() if not k.startswith("_")}
        if d.get("descricao") == d.get("titulo"):
            d.pop("descricao")
        d["baixavel"] = bool(i.get("_hash"))
        saida.append(_limpo(d))
    return {"total": len(saida), "materiais": saida}


@mcp.tool()
async def baixar_material(shortname: str, id: str) -> dict[str, Any]:
    """Baixa um material (id vindo de listar_materiais) para
    ~/studeo/materiais/<disciplina>/ e devolve o caminho do arquivo salvo."""
    try:
        info = await _disciplina(shortname)
        itens = await _materiais(shortname)
        item = next((i for i in itens if i["id"] == id), None)
        if not item:
            return {"erro": f"material '{id}' não encontrado; use listar_materiais"}
        hsh = item.get("_hash") or ""
        if not re.fullmatch(r"[0-9a-fA-F]{128}", hsh):
            return {"erro": "este material não tem arquivo para download (pode ser um link externo)"}
        ext = item["tipo"] if re.fullmatch(r"[a-z0-9]{1,5}", item.get("tipo") or "") else "pdf"

        pasta = PASTA_MATERIAIS / _nome_arquivo(info.get("nmDisciplina") or shortname)
        titulo = re.sub(rf"\.{ext}$", "", item["titulo"], flags=re.IGNORECASE)
        destino = (pasta / f"{_nome_arquivo(titulo)}.{ext}").resolve()
        if PASTA_MATERIAIS.resolve() not in destino.parents:
            return {"erro": "caminho de destino inválido"}
        if destino.exists() and destino.stat().st_size > 0:
            return {"caminho": str(destino), "bytes": destino.stat().st_size, "observacao": "já estava baixado"}

        if item["origem"] == "apostila":
            # apostila: como arquivo-geral, a API autenticada devolve a URL da CDN
            caminho, tamanho, ctype = await cliente.baixar(
                f"{DOWNLOAD_BASE}/apostila/{hsh}.pdf", destino, autenticar=True, hash_esperado=hsh
            )
        else:
            # arquivo geral: a API devolve a URL da CDN; o cliente segue essa URL
            caminho, tamanho, ctype = await cliente.baixar(
                f"{DOWNLOAD_BASE}/arquivo-geral/{hsh}.{ext}", destino, autenticar=True, hash_esperado=hsh
            )
    except StudeoErro as e:
        return _erro(e)
    return {"caminho": str(caminho), "bytes": tamanho, "content_type": ctype}


@mcp.tool()
async def atividades_e_prazos(shortname: str | None = None, incluir_encerradas: bool = False) -> dict[str, Any]:
    """Atividades (AE, MAPA, provas...) com datas e status, ordenadas por prazo.

    Sem `shortname`, percorre todas as disciplinas matriculadas (mais lento na 1ª chamada).
    Por padrão omite as encerradas. Não traz enunciados.
    """
    try:
        if shortname:
            info = await _disciplina(shortname)
            alvos = [(shortname, info.get("nmDisciplina"))]
        else:
            alvos = [(d["cdShortname"], d.get("nmDisciplina")) for d in await _disciplinas()]

        atividades: list[dict[str, Any]] = []
        for sn, nome in alvos:
            qs = _lista(
                await cliente.get_json(f"/objeto-ensino-api-controller/api/questionario/disciplina/{seg(sn)}", "atividades")
            )
            if not qs:
                continue
            ids = [q["idQuestionario"] for q in qs if isinstance(q.get("idQuestionario"), int)]
            status_raw = await cliente.post_consulta(
                "/objeto-ensino-api-controller/api/questionario/status/",
                "status",
                [{"idQuestionario": i} for i in ids],
            )
            status = {s.get("idQuestionario"): s.get("status") for s in _lista(status_raw)}
            for q in qs:
                st = status.get(q.get("idQuestionario"))
                if not incluir_encerradas and st == "ENCERRADO":
                    continue
                atividades.append(
                    _limpo(
                        {
                            "disciplina": nome,
                            "shortname": sn,
                            "id": q.get("idQuestionario"),
                            "titulo": _texto(q.get("descricao"), 160),
                            "tipo": q.get("tipo"),
                            "legenda": q.get("legenda"),
                            "inicio": _data(q.get("dataInicial")),
                            "prazo": _data(q.get("dataFinal")),
                            "status": st,
                            "nota_maxima": q.get("notaQuestionario"),
                            "_ord": q.get("dataFinal") or 0,
                        }
                    )
                )
    except StudeoErro as e:
        return _erro(e)

    atividades.sort(key=lambda a: a.get("_ord") or 0)
    for a in atividades:
        a.pop("_ord", None)
    return {"total": len(atividades), "atividades": atividades}


@mcp.tool()
async def notas(codigo_disciplina_sinergica: str | None = None) -> dict[str, Any]:
    """Boletim do curso (notas por bimestre/sub e faltas).

    Para disciplinas digitais/sinérgicas (marcadas com `sinergica`), passe o `disciplina`
    do boletim em `codigo_disciplina_sinergica` para ver o detalhe (MAPA, AE, Fórum, MP...).
    """
    try:
        cd = await _cd_curso()
        bol = _lista(
            await cliente.get_json(
                f"/lyceum-api-controller/api/disciplina/boletim_detalhe_boletim_presencial/{seg(cd)}", "boletim"
            )
        )
        campos = ["bim1", "bim2", "s1b1", "s1b2", "bim3", "bim4", "s2b3", "s2b4"]
        boletim = []
        for b in bol:
            boletim.append(
                _limpo(
                    {
                        "disciplina": b.get("disciplina"),
                        "nome": b.get("nome"),
                        **{c: (b.get(c) or "").strip() or None for c in campos},
                        "faltas": b.get("total_faltas"),
                        "sinergica": bool(b.get("sinergica")) or None,
                    }
                )
            )
        saida: dict[str, Any] = {"boletim": boletim}
        if codigo_disciplina_sinergica:
            det = _lista(
                await cliente.get_json(
                    "/lyceum-api-controller/api/disciplina/boletim_detalhe_boletim_sinergica/"
                    f"{seg(codigo_disciplina_sinergica)}",
                    "boletim",
                )
            )
            det.sort(key=lambda x: x.get("ordem") or 0)
            saida["detalhe_sinergica"] = [_limpo({"item": x.get("nome"), "conceito": x.get("conceito")}) for x in det]
    except StudeoErro as e:
        return _erro(e)
    return saida


@mcp.tool()
async def frequencia(disciplina: str | None = None) -> dict[str, Any]:
    """Frequência do semestre: aulas previstas, dadas e faltas por disciplina.

    Passe o código em `disciplina` (campo `disciplina` do resumo) para ver o detalhe
    por dia (presença 'C', falta 'F').
    """
    try:
        cd = await _cd_curso()
        info = _lista(
            await cliente.get_json(
                f"/lyceum-api-controller/api/frequencia/presencial/informacoes-curso/{seg(cd)}", "frequencia"
            )
        )
        # Filtra NOME_COORD, EMAIL_COORD, NUM_COORD (dados pessoais da coordenação).
        resumo = [
            _limpo(
                {
                    "disciplina": f.get("DISCIPLINA"),
                    "nome": f.get("NOME_DISCIPLINA"),
                    "periodo": f"{f.get('ANO')}/{f.get('SEMESTRE')}",
                    "aulas_previstas": f.get("AULAS_PREVISTAS"),
                    "aulas_dadas": f.get("AULAS_DADAS"),
                    "faltas": f.get("FALTAS"),
                    "docente": f.get("NOME_DOCENTE"),
                }
            )
            for f in info
        ]
        saida: dict[str, Any] = {"resumo": resumo}
        if disciplina:
            linha = next((f for f in info if f.get("DISCIPLINA") == disciplina), None)
            if not linha:
                return {**saida, "erro": f"disciplina '{disciplina}' não está no resumo"}
            rota = (
                "/lyceum-api-controller/api/frequencia/presencial/lista-frequencia/"
                f"{seg(linha['ANO'])}/{seg(linha['SEMESTRE'])}/{seg(linha['TURMA'])}/{seg(linha['DISCIPLINA'])}"
            )
            dias = _lista(await cliente.get_json(rota, "frequencia"))
            # Filtra ALUNO e NOME_COMPL.
            saida["detalhe"] = [
                _limpo(
                    {
                        "data": d.get("DT_FREQUENCIA"),
                        "bimestre": d.get("BIMESTRE"),
                        "aulas_dadas": d.get("AULAS_DADAS"),
                        "presencas": "".join(str(d.get(f"AULA{i}") or "") for i in range(1, 9)),
                        "conteudo": _texto(d.get("CONTEUDO"), 200),
                    }
                )
                for d in dias
            ]
    except StudeoErro as e:
        return _erro(e)
    return saida


@mcp.tool()
async def historico() -> dict[str, Any]:
    """Histórico acadêmico: disciplinas cursadas com situação, nota final e carga horária."""
    try:
        hist = _lista(await cliente.get_json("/lyceum-api-controller/api/disciplina/historico_academico", "historico"))
    except StudeoErro as e:
        return _erro(e)
    hist.sort(key=lambda h: (h.get("ano") or 0, h.get("semestre") or 0, h.get("nome") or ""))
    return {
        "total": len(hist),
        "disciplinas": [
            _limpo(
                {
                    "disciplina": h.get("disciplina"),
                    "nome": h.get("nome"),
                    "periodo": f"{h.get('ano')}/{h.get('semestre')}",
                    "serie": h.get("serie"),
                    "situacao": h.get("situacao_hist"),
                    "detalhe": h.get("sit_detalhe"),
                    "nota_final": h.get("nota_final"),
                    "horas_aula": h.get("horas_aula"),
                }
            )
            for h in hist
        ],
    }


def _topico_resumo(t: dict[str, Any], limite: int = 400) -> dict[str, Any]:
    prazos = [p for p in (t.get("prazoTopicoList") or []) if isinstance(p, dict)]
    return _limpo(
        {
            "id_topico": t.get("id"),
            "tema": _texto(t.get("dsTema"), 200),
            "mensagem": _texto(t.get("dsMensagem"), limite),
            "data": _data(t.get("dhInsert")),
            "prazo_aberto": t.get("flPrazoAberto"),
            "nota": t.get("nrNota"),
            "prazos": [_limpo({"ate": _data(p.get("dtDataFinal")), "porcentagem": p.get("nrPorcentagem")}) for p in prazos],
        }
    )


async def _topicos(shortname: str, categoria: str, pagina: int) -> dict[str, Any]:
    await _disciplina(shortname)  # valida o shortname (e fica em cache)
    pag = await cliente.get_json(
        f"/forum-api-controller/api/aluno/topico/disciplina/{seg(shortname)}",
        "forum",
        {"page": max(1, pagina), "offset": POR_PAGINA, "categorias": categoria},
    )
    pag = pag if isinstance(pag, dict) else {}
    return {
        "pagina": pag.get("currentPage"),
        "ultima_pagina": pag.get("lastPage"),
        "total": pag.get("totalRegisters"),
        "itens": [_topico_resumo(t) for t in _lista(pag)],
    }


@mcp.tool()
async def avisos(shortname: str, pagina: int = 1) -> dict[str, Any]:
    """Mural de avisos de uma disciplina (somente leitura), 10 por página."""
    try:
        return await _topicos(shortname, "MURAL_AVISO", pagina)
    except StudeoErro as e:
        return _erro(e)


@mcp.tool()
async def ler_forum(shortname: str, id_topico: int | None = None, pagina: int = 1) -> dict[str, Any]:
    """Fóruns de uma disciplina (somente leitura).

    Sem `id_topico`: lista os tópicos (10 por página). Com `id_topico`: mostra o tópico,
    as suas participações e uma página de respostas da turma (sem nomes/autoria).
    """
    try:
        if id_topico is None:
            return await _topicos(shortname, "FORUM", pagina)
        await _disciplina(shortname)
        tid = int(id_topico)
        topico = await cliente.get_json(f"/forum-api-controller/api/aluno/topico/{tid}", "forum")
        minhas = _lista(
            await cliente.get_json(f"/forum-api-controller/api/aluno/resposta/topico/{tid}/participacao", "forum")
        )
        pag = await cliente.get_json(
            f"/forum-api-controller/api/aluno/resposta/topico/{tid}/shortname/{seg(shortname)}",
            "forum",
            {"page": max(1, pagina), "offset": POR_PAGINA},
        )
    except StudeoErro as e:
        return _erro(e)

    def resposta(r: dict[str, Any], limite: int) -> dict[str, Any]:
        nota = r.get("idRespostaNota")
        return _limpo(
            {
                "texto": _texto(r.get("dsTexto"), limite),
                "data": _data(r.get("dhInsert")),
                "curtidas": r.get("nrCurtida") or None,
                "nota": nota.get("nrNota") if isinstance(nota, dict) else None,
            }
        )

    pag = pag if isinstance(pag, dict) else {}
    return _limpo(
        {
            "topico": _topico_resumo(topico, 2000) if isinstance(topico, dict) else None,
            "minhas_participacoes": [resposta(r, 1500) for r in minhas],
            "respostas_turma": {
                "pagina": pag.get("currentPage"),
                "ultima_pagina": pag.get("lastPage"),
                "total": pag.get("totalRegisters"),
                # só texto/data: sem nome, RA ou e-mail de colegas
                "itens": [_limpo({"texto": _texto(r.get("dsTexto"), 500), "data": _data(r.get("dhInsert"))})
                          for r in _lista(pag)],
            },
        }
    )


if __name__ == "__main__":
    mcp.run()  # transporte stdio
