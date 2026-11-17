"""MCP do Studeo — esqueleto inicial.

Usa o SDK oficial `mcp` 2.x, em que o antigo FastMCP foi renomeado para MCPServer
(mesma API baseada em decorators).

Regras (ver CLAUDE.md):
- Tools de leitura são livres.
- Tools de escrita SEMPRE pedem confirmação explícita do usuário antes de executar.
"""

import os

from dotenv import load_dotenv
from mcp.server.mcpserver import MCPServer

load_dotenv()

STUDEO_BASE_URL = os.getenv("STUDEO_BASE_URL", "")
STUDEO_TOKEN = os.getenv("STUDEO_TOKEN", "")  # nunca logar nem gravar em arquivo

mcp = MCPServer("studeo")


@mcp.tool()
def ping() -> str:
    """Verifica se o servidor MCP do Studeo está respondendo."""
    configured = "sim" if STUDEO_BASE_URL and STUDEO_TOKEN else "não"
    return f"pong (credenciais configuradas: {configured})"


# TODO: adicionar tools reais conforme os endpoints forem documentados em docs/endpoints.md


if __name__ == "__main__":
    mcp.run()  # transporte stdio por padrão
