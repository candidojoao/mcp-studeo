"""Teste local do MCP do Studeo, sem registrar no Claude.

    uv run python scripts/testar_local.py            # só testes offline (allowlist, 401)
    uv run python scripts/testar_local.py --rede     # também chama as tools na API real

Imprime apenas resumos (contagens e chaves), nunca o conteúdo das respostas.
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402

import studeo_client as sc  # noqa: E402

PERSONAIS = re.compile(r"(?i)\"(ALUNO|NOME_COMPL|EMAIL_COORD|NUM_COORD|NOME_COORD|dsEmail|ra|cpf|nmUsuario)\"\s*:")


def testar_allowlist() -> None:
    sn = "2026_2_ABCDE1F-G-H_ABCD_12_345"
    h = "a" * 128
    permitidas = [
        ("GET", "/ambiente-api-controller/api/aluno/disciplina/matriculados"),
        ("GET", f"/objeto-ensino-api-controller/api/questionario/disciplina/{sn}"),
        ("POST", "/objeto-ensino-api-controller/api/questionario/status/"),
        ("GET", f"/objeto-ensino-api-controller/api/material-estudo/{sn}"),
        ("GET", f"/central-anexo-api-controller/api-conteudo/download/apostila/{h}.pdf"),
        ("GET", "/forum-api-controller/api/aluno/topico/123"),
    ]
    bloqueadas = [
        ("GET", "/objeto-ensino-api-controller/api/material-estudo/log-material-estudo/1"),
        ("GET", "/objeto-ensino-api-controller/api/questao/log-acesso-questao/1/2"),
        ("GET", "/objeto-ensino-api-controller/api/questionario/nova-tentativa/1"),
        ("GET", f"/objeto-ensino-api-controller/api/questao/shortname/{sn}/questionario/1"),  # enunciado
        ("GET", "/auth-api-controller/api/action-rescue/key"),
        ("POST", "/auth-api-controller/auth/token/renew"),
        ("POST", "/forum-api-controller/api/aluno/resposta"),
        ("POST", "/objeto-ensino-api-controller/api/questionario/finaliza/1"),
        ("POST", "/log-acesso-api-controller/api/evento/"),
        ("GET", "/lyceum-api-controller/api/aluno/dados_cadastrais"),
        ("GET", "/controle-acesso-api-controller/api/usuario/info-login"),
        ("POST", "/ambiente-api-controller/api/aluno/disciplina"),  # método errado
        ("GET", f"/central-anexo-api-controller/api-conteudo/download/questionario-resposta/{h}"),
    ]
    for m, p in permitidas:
        sc.checar_rota(m, p)
    for m, p in bloqueadas:
        try:
            sc.checar_rota(m, p)
        except sc.RotaBloqueada:
            continue
        raise AssertionError(f"deveria bloquear: {m} {p}")
    print(f"allowlist ok ({len(permitidas)} permitidas, {len(bloqueadas)} bloqueadas)")


async def testar_401_e_ritmo() -> None:
    vistos: list[float] = []

    def handler(req: httpx.Request) -> httpx.Response:
        assert not req.headers["Authorization"].startswith("Bearer"), "token não deve ter Bearer"
        vistos.append(asyncio.get_running_loop().time())
        if req.url.path.endswith("matriculados"):
            return httpx.Response(401)
        return httpx.Response(200, json=[])

    sc._ler_token = lambda: "token-falso"  # type: ignore[assignment]
    c = sc.StudeoClient(transport=httpx.MockTransport(handler))
    try:
        await c.get_json("/ambiente-api-controller/api/aluno/disciplina/matriculados", "disciplinas")
        raise AssertionError("401 deveria levantar TokenExpirado")
    except sc.TokenExpirado as e:
        assert str(e) == "token expirado, cole um novo no .env"
    await c.get_json("/ambiente-api-controller/api/aluno/disciplina", "disciplinas")
    await c.get_json("/ambiente-api-controller/api/aluno/disciplina", "disciplinas")  # cache
    await c.aclose()
    assert len(vistos) == 2, vistos
    assert vistos[1] - vistos[0] >= sc.INTERVALO_S - 0.05, "intervalo mínimo não respeitado"
    print("401, sem Bearer, intervalo de 1 s e cache ok")


async def testar_cdn(tmp: Path) -> None:
    h = "b" * 128
    cdn = f"https://{sc.CDN_HOST}/download/arquivo-geral/{h}.pdf/token.fixo.app"
    pedidos: list[tuple[str, bool]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        pedidos.append((req.url.host, "Authorization" in req.headers))
        if req.url.host == sc.API_HOST:
            return httpx.Response(200, text=cdn, headers={"content-type": "application/octet-stream"})
        return httpx.Response(200, content=b"%PDF-1.7 conteudo", headers={"content-type": "application/pdf"})

    c = sc.StudeoClient(transport=httpx.MockTransport(handler))
    c._ultima = 0
    destino, n, _ = await c.baixar(
        f"/central-anexo-api-controller/api-conteudo/download/arquivo-geral/{h}.pdf",
        tmp / "x.pdf", autenticar=True, hash_esperado=h,
    )
    await c.aclose()
    assert destino.read_bytes().startswith(b"%PDF") and n == 17
    assert pedidos == [(sc.API_HOST, True), (sc.CDN_HOST, False)], pedidos
    for url in [cdn.replace(sc.CDN_HOST, "evil.example.com"), f"https://{sc.CDN_HOST}/outra/rota"]:
        try:
            sc.checar_rota("GET", url)
            raise AssertionError(f"deveria bloquear {url}")
        except sc.RotaBloqueada:
            pass
    print("download via CDN ok (segue a URL uma vez, sem Authorization)")


async def testar_rede() -> None:
    from mcp import Client

    import server

    async with Client(server.mcp) as cli:
        tools = sorted(t.name for t in (await cli.list_tools()).tools)
        print("tools:", ", ".join(tools))

        async def chamar(nome: str, args: dict | None = None) -> dict:
            antes = server.cliente.n_requisicoes
            r = await cli.call_tool(nome, args or {})
            texto = "".join(getattr(c, "text", "") for c in r.content)
            dados = json.loads(texto) if texto.strip().startswith("{") else {"_texto": texto}
            assert not PERSONAIS.search(texto), f"{nome}: campo pessoal na saída"
            resumo = {k: (len(v) if isinstance(v, list) else v if not isinstance(v, dict) else "{...}")
                      for k, v in dados.items()}
            print(f"- {nome}{'(' + ', '.join(args) + ')' if args else ''}: "
                  f"{server.cliente.n_requisicoes - antes} req, {len(texto)} chars, {resumo}")
            return dados

        ds = await chamar("listar_disciplinas")
        if "erro" in ds:
            return
        sn = ds["disciplinas"][0]["shortname"]
        await chamar("conteudo_disciplina", {"shortname": sn})
        mats = await chamar("listar_materiais", {"shortname": sn})
        await chamar("atividades_e_prazos")
        await chamar("atividades_e_prazos")  # deve vir do cache: 0 req
        await chamar("notas")
        await chamar("frequencia")
        await chamar("historico")
        await chamar("avisos", {"shortname": sn})
        await chamar("ler_forum", {"shortname": sn})
        baixaveis = [m for m in mats.get("materiais", []) if m.get("baixavel")]
        if baixaveis:
            r = await chamar("baixar_material", {"shortname": sn, "id": baixaveis[0]["id"]})
            if "caminho" in r:
                p = Path(r["caminho"])
                print(f"  arquivo salvo: {p.parent.parent.name}/.../{p.suffix} ({p.stat().st_size} bytes)")
        await chamar("baixar_material", {"shortname": sn, "id": "arquivo-0"})  # id inexistente
        await chamar("conteudo_disciplina", {"shortname": "../../auth"})  # shortname inválido


if __name__ == "__main__":
    testar_allowlist()
    if "--rede" in sys.argv:
        asyncio.run(testar_rede())
    else:
        import tempfile

        asyncio.run(testar_401_e_ritmo())
        with tempfile.TemporaryDirectory() as d:
            asyncio.run(testar_cdn(Path(d)))
