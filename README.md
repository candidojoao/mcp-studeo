# mcp-studeo

MCP server de uso pessoal que expõe dados do Studeo (UniCesumar,
`studeo.unicesumar.edu.br`) para o Claude: disciplinas, atividades, prazos etc.,
a partir do mapeamento da API interna da plataforma.

## Setup

```bash
uv sync
cp .env.example .env   # preencha STUDEO_TOKEN e STUDEO_BASE_URL
```

## Registrar no Claude Code

```bash
claude mcp add studeo -- uv run --directory /caminho/para/mcp-studeo server.py
```

## Tools (somente leitura)

`listar_disciplinas`, `conteudo_disciplina`, `listar_materiais`, `baixar_material`
(salva em `~/studeo/materiais/<disciplina>/`), `atividades_e_prazos`, `notas`,
`frequencia`, `historico`, `avisos`, `ler_forum`. Rotas usadas: veja
`docs/endpoints.md` → "Implementação v1".

O `STUDEO_TOKEN` é o `access-token` do localStorage, sem aspas (vale 4 h). Quando uma
tool responder "token expirado, cole um novo no .env", basta trocar o valor no `.env`;
não precisa reiniciar o servidor.

## Testar localmente

```bash
uv run python scripts/testar_local.py          # offline: allowlist, 401, ritmo, CDN
uv run python scripts/testar_local.py --rede   # chama as tools na API real (~25 requisições)
npx @modelcontextprotocol/inspector uv run server.py   # opcional: MCP Inspector
```

## Estrutura

- `server.py`: servidor MCP (tools)
- `studeo_client.py`: cliente HTTP (allowlist, 1 req/s, cache, tratamento de 401)
- `docs/endpoints.md`: endpoints descobertos
- `scripts/`: scripts auxiliares de exploração
- `capturas/`: arquivos HAR locais (ignorados no git)
