"""Valida, fora do navegador, as rotas GET de leitura do Studeo marcadas como "rede"
em docs/endpoints.md.

- Lê STUDEO_TOKEN (e opcionalmente STUDEO_BASE_URL) do .env.
- Faz uma requisição por vez, com 1 s de intervalo.
- Imprime apenas nome da rota, status HTTP e NOMES dos campos da resposta
  (nunca valores, IDs, shortnames ou o token).
- Em 401/403, repete com Origin, Referer e ambos, e informa qual resolveu.
- Não chama nenhuma rota da seção "NÃO USAR" (escrita, telemetria, GETs com
  efeito colateral, autenticação, dados pessoais) nem POSTs de consulta.

Uso: uv run python scripts/validar_api.py
"""

from __future__ import annotations

import os
import sys
import time
from urllib.parse import quote

import httpx
from dotenv import load_dotenv

FRONT = "https://studeo.unicesumar.edu.br"
DEFAULT_BASE = "https://studeoapi.unicesumar.edu.br"
INTERVALO_S = 1.0

# Prefixos que nunca podem ser chamados (seção NÃO USAR + dados pessoais).
BLOQUEADOS = (
    "/log-acesso-api-controller/",
    "/auth-api-controller/",
    "/iam-api-controller/",
    "/cpa-api-controller/",
    "/controle-acesso-api-controller/api/usuario",
    "/lyceum-api-controller/api/aluno/dados_cadastrais",
    "/ambiente-api-controller/api/usuario-log-acesso-disciplina/",
    "/ambiente-api-controller/api/disciplina/token-gamification",
    "/objeto-ensino-api-controller/api/material-estudo/log-material-estudo/",
    "/objeto-ensino-api-controller/api/questao/log-acesso-questao/",
    "/objeto-ensino-api-controller/api/questionario/nova-tentativa/",
    "/objeto-ensino-api-controller/api/questionario/finaliza/",
    "/objeto-ensino-api-controller/api/questionario/questionario-timer/",
    "/central-anexo-api-controller/api-conteudo/upload",
)


class Validador:
    def __init__(self, base: str, token: str) -> None:
        self.base = base.rstrip("/")
        self.client = httpx.Client(timeout=30.0, follow_redirects=False)
        self.headers = {
            "Accept": "application/json, text/plain, */*",
            "Authorization": token,  # token puro, sem "Bearer"
        }
        self._ultima = 0.0
        self.resultados: list[tuple[str, int | None]] = []
        self.header_necessario: str | None = None

    def _esperar(self) -> None:
        falta = INTERVALO_S - (time.monotonic() - self._ultima)
        if falta > 0:
            time.sleep(falta)
        self._ultima = time.monotonic()

    def _get(self, path: str, params: dict | None, extra: dict | None) -> httpx.Response:
        if any(path.startswith(p) for p in BLOQUEADOS):
            raise RuntimeError(f"rota bloqueada: {path}")
        self._esperar()
        headers = {**self.headers, **(extra or {})}
        return self.client.get(self.base + path, params=params, headers=headers)

    def chamar(self, nome: str, path: str, params: dict | None = None):
        extra = None
        if self.header_necessario:
            extra = self._extra(self.header_necessario)
        try:
            r = self._get(path, params, extra)
        except httpx.HTTPError as e:
            print(f"\n[{nome}] ERRO de rede: {type(e).__name__}")
            self.resultados.append((nome, None))
            return None

        if r.status_code in (401, 403) and not self.header_necessario:
            print(f"\n[{nome}] HTTP {r.status_code} só com Authorization/Accept; testando Origin/Referer...")
            for opcao in ("Origin", "Referer", "Origin+Referer"):
                r2 = self._get(path, params, self._extra(opcao))
                print(f"    com {opcao}: HTTP {r2.status_code}")
                if r2.status_code not in (401, 403):
                    print(f"    -> resolveu com: {opcao}")
                    self.header_necessario = opcao
                    r = r2
                    break
            else:
                print("    -> nenhum desses headers resolveu (provável token vencido/inválido)")

        self._imprimir(nome, r)
        self.resultados.append((nome, r.status_code))
        if r.status_code == 200:
            try:
                return r.json()
            except ValueError:
                return None
        return None

    @staticmethod
    def _extra(opcao: str) -> dict:
        h = {}
        if "Origin" in opcao:
            h["Origin"] = FRONT
        if "Referer" in opcao:
            h["Referer"] = FRONT + "/"
        return h

    @staticmethod
    def _imprimir(nome: str, r: httpx.Response) -> None:
        print(f"\n[{nome}] HTTP {r.status_code}")
        if r.status_code != 200 or not r.content:
            return
        try:
            dados = r.json()
        except ValueError:
            print(f"    (resposta não-JSON, content-type: {r.headers.get('content-type', '?')})")
            return
        for linha in descrever(dados):
            print("    " + linha)


def campos(obj) -> list[str]:
    """Nomes de campos de um dict ou da união dos dicts de uma lista."""
    if isinstance(obj, dict):
        return list(obj.keys())
    if isinstance(obj, list):
        nomes: list[str] = []
        for item in obj:
            if isinstance(item, dict):
                for k in item:
                    if k not in nomes:
                        nomes.append(k)
        return nomes
    return []


def descrever(dados) -> list[str]:
    """Descreve só a estrutura (tipo, tamanho, nomes de campos), nunca valores."""
    if isinstance(dados, list):
        out = [f"lista com {len(dados)} item(ns)"]
        nomes = campos(dados)
        if nomes:
            out.append("campos: " + ", ".join(nomes))
        elif dados:
            out.append(f"itens do tipo {type(dados[0]).__name__}")
        return out
    if isinstance(dados, dict):
        out = ["objeto; campos: " + ", ".join(dados.keys())]
        lista = dados.get("listData")
        if isinstance(lista, list):
            out.append(f"listData: {len(lista)} item(ns)")
            nomes = campos(lista)
            if nomes:
                out.append("listData[] campos: " + ", ".join(nomes))
        return out
    return [f"valor escalar do tipo {type(dados).__name__}"]


def seg(valor) -> str:
    return quote(str(valor), safe="")


def main() -> int:
    load_dotenv()
    token = (os.getenv("STUDEO_TOKEN") or "").strip().strip('"')
    if not token:
        print("STUDEO_TOKEN ausente no .env", file=sys.stderr)
        return 2
    base = (os.getenv("STUDEO_BASE_URL") or "").strip() or DEFAULT_BASE

    v = Validador(base, token)
    api_amb = "/ambiente-api-controller/api"
    api_obj = "/objeto-ensino-api-controller/api"
    api_lyc = "/lyceum-api-controller/api"
    api_for = "/forum-api-controller/api"

    # 1. Disciplinas (ponto de entrada)
    disciplinas = v.chamar("disciplinas", f"{api_amb}/aluno/disciplina")
    if not isinstance(disciplinas, list) or not disciplinas:
        print("\nSem disciplinas; não dá para seguir com as rotas dependentes.")
        return resumo(v)

    ativas = [d for d in disciplinas if isinstance(d, dict) and d.get("flAtivo") and d.get("cdShortname")]
    disc = (ativas or [d for d in disciplinas if isinstance(d, dict) and d.get("cdShortname")] or [None])[0]
    if disc is None:
        print("\nNenhuma disciplina com cdShortname.")
        return resumo(v)
    sn = seg(disc["cdShortname"])
    print("\n(usando a primeira disciplina ativa da lista; shortname não exibido)")

    # 2. Página da disciplina
    pagina = v.chamar("página da disciplina", f"{api_amb}/disciplina/shortname/{sn}")
    cd_curso = None
    if isinstance(pagina, dict) and isinstance(pagina.get("idCurso"), dict):
        cd_curso = pagina["idCurso"].get("cdCurso")

    # 3. Materiais
    v.chamar("materiais", f"{api_obj}/material-estudo/{sn}")

    # 4. Atividades (listagem). O status é POST de consulta: fora deste teste (só GET).
    v.chamar("atividades (listagem)", f"{api_obj}/questionario/disciplina/{sn}")

    # 5. Notas
    if cd_curso:
        v.chamar("notas (boletim presencial)", f"{api_lyc}/disciplina/boletim_detalhe_boletim_presencial/{seg(cd_curso)}")
    else:
        print("\n[notas (boletim presencial)] PULADA: cdCurso não veio na página da disciplina")
    if disc.get("cdDisciplina"):
        v.chamar("notas (sinérgica)", f"{api_lyc}/disciplina/boletim_detalhe_boletim_sinergica/{seg(disc['cdDisciplina'])}")

    # 6. Avisos (mural) = listagem de tópicos com categoria MURAL_AVISO
    v.chamar(
        "avisos (mural)",
        f"{api_for}/aluno/topico/disciplina/{sn}",
        params={"page": 1, "offset": 10, "categorias": "MURAL_AVISO"},
    )

    # 7. Frequência
    if cd_curso:
        v.chamar("frequência (informações do curso)", f"{api_lyc}/frequencia/presencial/informacoes-curso/{seg(cd_curso)}")
    else:
        print("\n[frequência] PULADA: cdCurso não veio na página da disciplina")

    # 8. Histórico
    v.chamar("histórico acadêmico", f"{api_lyc}/disciplina/historico_academico")

    return resumo(v)


def resumo(v: Validador) -> int:
    print("\n=== Resumo ===")
    ok = True
    for nome, status in v.resultados:
        marca = "OK " if status == 200 else "FALHA"
        ok &= status == 200
        print(f"{marca:5} {status if status is not None else '---'}  {nome}")
    if v.header_necessario:
        print(f"\nHeader extra necessário: {v.header_necessario}")
    else:
        print("\nNenhum header além de Authorization/Accept foi necessário.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
