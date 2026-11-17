# CLAUDE.md — mcp-studeo

## Objetivo
Mapear a API interna do Studeo (studeo.unicesumar.edu.br) para um MCP de uso pessoal.

## Regras
- **Dados sensíveis:** nunca gravar tokens, cookies, senha, CPF, RA ou outros dados pessoais em arquivos versionados; use `<REDACTED>`. Credenciais ficam apenas no `.env` (ignorado pelo git).
- **Leitura x escrita:** tools de leitura são livres; tools de escrita (enviar atividade, postar em fórum etc.) SEMPRE pedem confirmação explícita do usuário antes de executar.
- **Integridade acadêmica:** nunca gerar conteúdo de atividades avaliadas ou posts de fórum para entregar como se fosse do usuário; no máximo resumir, explicar ou revisar o que ele escreveu.
- **Acesso responsável:** acessar só dados da conta do próprio usuário, sem burlar proteções, com poucas requisições.
- **Documentação:** todo endpoint descoberto deve ser documentado em `docs/endpoints.md`.

## Estrutura
- `server.py`: servidor MCP (`MCPServer`, o antigo FastMCP do SDK `mcp` 2.x)
- `docs/endpoints.md`: catálogo de endpoints
- `scripts/`: scripts auxiliares
- `capturas/`: HARs locais (nunca versionar)
