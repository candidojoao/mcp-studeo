"""Cliente HTTP da API interna do Studeo (somente leitura).

Garantias (ver docs/endpoints.md, "Estratégia de coleta"):
- Allowlist: só passam rotas marcadas como "rede" em docs/endpoints.md e usadas pelo MCP.
  Rotas da seção "NÃO USAR" são bloqueadas explicitamente (defesa em profundidade).
- Uma requisição por vez, com ~1 s de intervalo entre elas; backoff em 429/5xx.
- Cache em memória por tipo de dado (TTL por categoria).
- Token lido do .env a cada requisição (cole um novo e não precisa reiniciar o servidor).
  Vai puro no header Authorization, sem "Bearer". Nunca é logado.
- 401 → TokenExpirado("token expirado, cole um novo no .env").
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
from dotenv import dotenv_values

API_HOST = "studeoapi.unicesumar.edu.br"
API_BASE = f"https://{API_HOST}"
ENV_PATH = Path(__file__).resolve().parent / ".env"

INTERVALO_S = 1.0  # intervalo mínimo entre requisições
TIMEOUT_S = 30.0
MAX_TENTATIVAS = 2  # 1 retry com backoff em 429/5xx
MAX_DOWNLOAD_BYTES = 300 * 1024 * 1024

MSG_TOKEN_EXPIRADO = "token expirado, cole um novo no .env"

# TTL do cache por categoria, em segundos.
TTL = {
    "disciplinas": 6 * 3600,
    "disciplina": 6 * 3600,
    "conteudo": 6 * 3600,
    "materiais": 6 * 3600,
    "atividades": 10 * 60,
    "status": 5 * 60,
    "prazos": 15 * 60,
    "boletim": 3600,
    "frequencia": 30 * 60,
    "historico": 24 * 3600,
    "forum": 15 * 60,
}


class StudeoErro(Exception):
    """Erro com mensagem já pronta para devolver ao usuário."""


class TokenExpirado(StudeoErro):
    def __init__(self) -> None:
        super().__init__(MSG_TOKEN_EXPIRADO)


class RotaBloqueada(StudeoErro):
    pass


# ---------------------------------------------------------------------------
# Allowlist
# ---------------------------------------------------------------------------

SN = r"\d{4}_[A-Za-z0-9_\-]+"  # cdShortname, ex.: {ano}_{sem}_{turma}_{cdDisciplina}
COD = r"[A-Za-z0-9_.%\-]+"  # cdCurso, cdDisciplina, turma, legenda
NUM = r"\d+"
HASH = r"[0-9a-fA-F]{128}"

_ALLOW: list[tuple[str, str]] = [
    # ambiente
    ("GET", r"/ambiente-api-controller/api/aluno/disciplina"),
    ("GET", r"/ambiente-api-controller/api/aluno/disciplina/(active|matriculados|afazer)"),
    ("GET", rf"/ambiente-api-controller/api/disciplina/shortname/{SN}"),
    ("GET", rf"/ambiente-api-controller/api/arquivo/disciplina/{SN}"),
    # objeto-ensino
    ("GET", rf"/objeto-ensino-api-controller/api/plano-estudo/list-(next|before)/{SN}/{NUM}/{NUM}"),
    ("GET", rf"/objeto-ensino-api-controller/api/acompanhamento/acompanhamento-(geral|especifico)/{SN}"),
    ("GET", rf"/objeto-ensino-api-controller/api/material-estudo/{SN}(/{COD})?"),
    ("GET", rf"/objeto-ensino-api-controller/api/arquivo/(aula-conceitual|estudo-caso)/{SN}(/{COD})?"),
    ("GET", rf"/objeto-ensino-api-controller/api/questionario/disciplina/{SN}"),
    ("POST", r"/objeto-ensino-api-controller/api/questionario/status/"),  # POST de consulta
    # lyceum
    ("GET", rf"/lyceum-api-controller/api/disciplina/boletim_detalhe_boletim_presencial/{COD}"),
    ("GET", rf"/lyceum-api-controller/api/disciplina/boletim_detalhe_boletim_sinergica/{COD}"),
    ("GET", rf"/lyceum-api-controller/api/frequencia/presencial/informacoes-curso/{COD}"),
    ("GET", rf"/lyceum-api-controller/api/frequencia/presencial/lista-frequencia/{NUM}/{NUM}/{COD}/{COD}"),
    ("GET", r"/lyceum-api-controller/api/disciplina/historico_academico"),
    # fórum / mural de avisos
    ("GET", rf"/forum-api-controller/api/aluno/forum/disciplina/{SN}"),
    ("GET", rf"/forum-api-controller/api/aluno/topico/disciplina/{SN}"),
    ("GET", rf"/forum-api-controller/api/aluno/topico/{NUM}"),
    ("GET", rf"/forum-api-controller/api/aluno/resposta/topico/{NUM}/participacao"),
    ("GET", rf"/forum-api-controller/api/aluno/resposta/topico/{NUM}/shortname/{SN}"),
    # downloads
    ("GET", rf"/central-anexo-api-controller/api-conteudo/download/apostila/{HASH}\.pdf"),
    ("GET", rf"/central-anexo-api-controller/api-conteudo/download/arquivo-geral/{HASH}\.[A-Za-z0-9]{{1,5}}"),
]
_ALLOW_RE = [(m, re.compile(p + r"\Z")) for m, p in _ALLOW]

# Seção "Rotas de escrita ou sensíveis (NÃO USAR)" + dados pessoais. Checada antes da allowlist.
_DENY_RE = re.compile(
    r"log-acesso|log-material-estudo|/sessao/|navegador-detalhe|/evento/|usuario-log-acesso"
    r"|nova-tentativa|questionario-timer|/finaliza|token-gamification|/questao/"
    r"|/auth/|action-rescue|/upload|resposta-anexo|resposta-curtida|resposta-marcado|/marcada"
    r"|dados_cadastrais|info-login|usuario-foto|cpa-api|atendimento|vitru"
    r"|questionario-resposta|questionario-correcao",
    re.IGNORECASE,
)


# "Arquivo geral via CDN": `arquivo-geral/{hash}.{ext}` devolve, em texto, esta URL da CDN.
# O último segmento é um token fixo do app (alg: none, igual para todos), não o da sessão.
CDN_HOST = "conteudoava.unicesumar.edu.br"
_CDN_RE = re.compile(
    rf"https://{re.escape(CDN_HOST)}/download/(?:arquivo-geral|apostila)/(?P<hash>{HASH})\.[A-Za-z0-9]{{1,5}}/[A-Za-z0-9_\-.]+\Z"
)


def checar_rota(metodo: str, caminho: str) -> None:
    if caminho.startswith("https://"):
        if metodo == "GET" and _CDN_RE.match(caminho):
            return
        raise RotaBloqueada(f"URL externa fora da allowlist: {metodo} {caminho.split('/download/')[0]}")
    if _DENY_RE.search(caminho):
        raise RotaBloqueada(f"rota bloqueada (lista NÃO USAR): {metodo} {caminho}")
    for m, rx in _ALLOW_RE:
        if m == metodo and rx.match(caminho):
            return
    raise RotaBloqueada(f"rota fora da allowlist: {metodo} {caminho}")


def seg(valor: Any) -> str:
    """Codifica um segmento de caminho."""
    return quote(str(valor), safe="")


# ---------------------------------------------------------------------------
# Cliente
# ---------------------------------------------------------------------------


def _ler_token() -> str:
    token = (dotenv_values(ENV_PATH).get("STUDEO_TOKEN") or "").strip().strip('"').strip("'")
    if not token:
        raise StudeoErro("STUDEO_TOKEN vazio: cole o access-token no .env")
    return token


class StudeoClient:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._http = httpx.AsyncClient(
            base_url=API_BASE,
            timeout=TIMEOUT_S,
            follow_redirects=False,
            headers={"Accept": "application/json, text/plain, */*", "User-Agent": "mcp-studeo/0.1"},
            transport=transport,
        )
        self._lock = asyncio.Lock()  # 1 requisição por vez
        self._ultima = 0.0
        self._cache: dict[str, tuple[float, Any]] = {}
        self.n_requisicoes = 0  # para testes/diagnóstico

    async def aclose(self) -> None:
        await self._http.aclose()

    # -- cache --------------------------------------------------------------

    def _cache_get(self, chave: str) -> Any:
        hit = self._cache.get(chave)
        if hit and hit[0] > time.monotonic():
            return hit[1]
        return None

    def _cache_set(self, chave: str, categoria: str, valor: Any) -> None:
        self._cache[chave] = (time.monotonic() + TTL[categoria], valor)

    def limpar_cache(self) -> None:
        self._cache.clear()

    # -- núcleo -------------------------------------------------------------

    async def _enviar(
        self,
        metodo: str,
        caminho: str,
        *,
        params: dict[str, Any] | None = None,
        corpo: Any = None,
        autenticar: bool = True,
        processar: Callable[[httpx.Response], Any],
        stream: bool = False,
    ) -> Any:
        checar_rota(metodo, caminho)
        async with self._lock:
            for tentativa in range(MAX_TENTATIVAS):
                espera = self._ultima + INTERVALO_S - time.monotonic()
                if espera > 0:
                    await asyncio.sleep(espera)
                headers = {}
                if autenticar:
                    headers["Authorization"] = _ler_token()  # token puro, sem "Bearer"
                if corpo is not None:
                    headers["Content-Type"] = "application/json;charset=utf-8"
                req = self._http.build_request(
                    metodo,
                    caminho,
                    params=params,
                    headers=headers,
                    content=json.dumps(corpo).encode() if corpo is not None else None,
                )
                self.n_requisicoes += 1
                try:
                    resp = await self._http.send(req, stream=stream)
                except httpx.HTTPError as e:
                    self._ultima = time.monotonic()
                    if tentativa + 1 < MAX_TENTATIVAS:
                        await asyncio.sleep(2 ** (tentativa + 1))
                        continue
                    raise StudeoErro(f"falha de rede ao acessar o Studeo: {type(e).__name__}") from None
                try:
                    if resp.status_code == 401:
                        raise TokenExpirado()
                    if resp.status_code == 429 or resp.status_code >= 500:
                        if tentativa + 1 < MAX_TENTATIVAS:
                            await asyncio.sleep(2 ** (tentativa + 1))
                            continue
                        raise StudeoErro(f"Studeo respondeu {resp.status_code} (tente mais tarde)")
                    if resp.status_code == 403:
                        raise StudeoErro("acesso negado (403) para esta rota")
                    if resp.status_code == 404:
                        raise StudeoErro("não encontrado (404)")
                    if resp.status_code >= 300:
                        raise StudeoErro(f"resposta inesperada do Studeo: {resp.status_code}")
                    return await processar(resp)
                finally:
                    if stream:
                        await resp.aclose()
                    self._ultima = time.monotonic()
        raise StudeoErro("falha ao acessar o Studeo")  # inalcançável

    async def get_json(self, caminho: str, categoria: str, params: dict[str, Any] | None = None) -> Any:
        return await self._json("GET", caminho, categoria, params=params)

    async def post_consulta(self, caminho: str, categoria: str, corpo: Any) -> Any:
        return await self._json("POST", caminho, categoria, corpo=corpo)

    async def _json(self, metodo: str, caminho: str, categoria: str, *, params=None, corpo=None) -> Any:
        chave = json.dumps([metodo, caminho, params, corpo], sort_keys=True, default=str)
        hit = self._cache_get(chave)
        if hit is not None:
            return hit

        async def processar(resp: httpx.Response) -> Any:
            if resp.status_code == 204 or not resp.content:
                return None
            ctype = resp.headers.get("content-type", "")
            if "json" not in ctype:
                # o SPA às vezes devolve HTML quando a rota não existe
                raise StudeoErro(f"resposta não-JSON do Studeo ({ctype or 'sem content-type'})")
            return resp.json()

        dados = await self._enviar(metodo, caminho, params=params, corpo=corpo, processar=processar)
        self._cache_set(chave, categoria, dados)
        return dados

    async def baixar(
        self, caminho: str, destino: Path, *, autenticar: bool, hash_esperado: str | None = None
    ) -> tuple[Path, int, str]:
        """Baixa um arquivo para `destino` (escrita atômica). Sem cache.

        Se a API responder com a URL da CDN (caso de `arquivo-geral`), segue essa URL uma
        única vez, sem Authorization, desde que ela tenha o mesmo hash pedido.
        """
        ext = destino.suffix.lower()

        async def processar(resp: httpx.Response) -> tuple[Path, int, str] | str:
            ctype = resp.headers.get("content-type", "").split(";")[0].strip().lower()
            if ctype.startswith("text/html") or ("json" in ctype and ext != ".json"):
                raise StudeoErro(f"download devolveu {ctype}, não um arquivo")
            # Os primeiros bytes ficam em memória para detectar a resposta "URL da CDN".
            inicio = b""
            it = resp.aiter_bytes()
            async for bloco in it:
                inicio += bloco
                if len(inicio) > 4096:
                    break
            else:
                txt = inicio.decode("ascii", "ignore").strip().strip('"')
                m = _CDN_RE.match(txt)
                if m and m.group("hash").lower() == (hash_esperado or "").lower():
                    return txt  # sinaliza redirecionamento para a CDN

            destino.parent.mkdir(parents=True, exist_ok=True)
            tmp = destino.with_name(destino.name + ".part")
            total = len(inicio)
            try:
                with open(tmp, "wb") as f:
                    f.write(inicio)
                    async for bloco in it:
                        total += len(bloco)
                        if total > MAX_DOWNLOAD_BYTES:
                            raise StudeoErro("arquivo grande demais (> 300 MB)")
                        f.write(bloco)
                tmp.replace(destino)
            except BaseException:
                tmp.unlink(missing_ok=True)
                raise
            return destino, total, ctype

        r = await self._enviar("GET", caminho, autenticar=autenticar, processar=processar, stream=True)
        if isinstance(r, str):
            r = await self._enviar("GET", r, autenticar=False, processar=processar, stream=True)
            if isinstance(r, str):
                raise StudeoErro("a CDN devolveu outro redirecionamento; abortado")
        return r
