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

Teste com a tool `ping`.

## Estrutura

- `server.py`: servidor MCP (tools)
- `docs/endpoints.md`: endpoints descobertos
- `scripts/`: scripts auxiliares de exploração
- `capturas/`: arquivos HAR locais (ignorados no git)
