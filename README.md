# 🎓 mcp-studeo

**Converse com o seu Studeo pelo Claude: prazos, notas, materiais e fóruns, só leitura.**

![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white)
![MCP](https://img.shields.io/badge/MCP-SDK%202.x-6E56CF)
![Status: uso pessoal](https://img.shields.io/badge/status-uso%20pessoal-orange)
![Somente leitura](https://img.shields.io/badge/acesso-somente%20leitura-2EA44F)

> [!IMPORTANT]
> **Projeto pessoal e NÃO oficial.** Não tem nenhum vínculo com a Unicesumar nem com a Vitru.
>
> - Usa **a sua própria conta**, com o token da sua sessão no Studeo.
> - É **somente leitura**: não envia atividades, não responde questionários e não posta em fóruns.
> - **Não é uma ferramenta para fazer avaliações com IA.** Ele serve para você se organizar, não para fazer as atividades por você.

---

## ✨ O que dá pra fazer

Depois de configurado, é só perguntar ao Claude em linguagem natural:

- "Quais atividades vencem esta semana?"
- "Quanto falta para o prazo do MAPA de Algoritmos?"
- "Baixa a apostila da unidade 2 e me faz um resumo."
- "Como está a minha frequência? Em qual disciplina tenho mais faltas?"
- "Tem algum aviso novo no mural das minhas disciplinas?"
- "Mostra as minhas notas do bimestre."
- "Lê o tópico do fórum desta semana e me explica o que o professor pediu."

## 🧭 Como funciona

```mermaid
flowchart LR
    A["👤 Você"] -->|pergunta| B["🤖 Claude"]
    B -->|chama uma tool| C["🧩 MCP server<br/>(server.py)"]
    C -->|GET autenticado,<br/>só rotas permitidas| D[("🌐 API do Studeo")]
    D -->|JSON| C
    C -->|resposta enxuta,<br/>sem dados pessoais| B
    B -->|resposta| A
```

O Claude **não acessa o Studeo diretamente**: ele só pode chamar as tools que este servidor expõe, e cada tool faz um conjunto fixo de consultas. O servidor roda no seu computador, lê o token do seu `.env` e conversa com a API do Studeo usando uma lista fechada de rotas de leitura. As respostas são resumidas e limpas antes de voltar ao Claude, então ele recebe só o que precisa para responder.

## 🧰 Tools disponíveis

| Tool | O que faz | Parâmetros |
|------|-----------|------------|
| `listar_disciplinas` | Lista suas disciplinas (shortname, nome, código, período). É o ponto de partida: o `shortname` é usado pelas outras tools. | `incluir_historico` (bool, padrão `false`): inclui semestres anteriores |
| `conteudo_disciplina` | Visão geral da disciplina: curso, progresso por tipo de conteúdo, unidades/aulas e próximos eventos do plano de estudo. | `shortname` |
| `listar_materiais` | Lista apostilas e arquivos (PDF, DOCX...) da disciplina. | `shortname` |
| `baixar_material` | Baixa um material para `~/studeo/materiais/<disciplina>/` e devolve o caminho do arquivo. | `shortname`, `id` (vindo de `listar_materiais`) |
| `atividades_e_prazos` | Atividades (AE, MAPA, provas...) com datas e status, ordenadas por prazo. Não traz enunciados. | `shortname` (opcional; sem ele, percorre todas as disciplinas), `incluir_encerradas` (bool, padrão `false`) |
| `notas` | Boletim do curso: notas por bimestre/sub e faltas. | `codigo_disciplina_sinergica` (opcional): detalhe de uma disciplina digital/sinérgica |
| `frequencia` | Aulas previstas, dadas e faltas por disciplina no semestre. | `disciplina` (opcional): código da disciplina para ver o detalhe por dia |
| `historico` | Histórico acadêmico: situação, nota final e carga horária. | — |
| `avisos` | Mural de avisos de uma disciplina, 10 por página. | `shortname`, `pagina` (padrão `1`) |
| `ler_forum` | Lista os tópicos de fórum da disciplina ou, com `id_topico`, mostra o tópico, as suas participações e as respostas da turma (sem nomes). | `shortname`, `id_topico` (opcional), `pagina` (padrão `1`) |

## 📋 Requisitos

- **Linux, macOS ou Windows com WSL** (o projeto é desenvolvido no WSL/Ubuntu)
- **[uv](https://docs.astral.sh/uv/)**: ele instala o Python 3.12 e as dependências sozinho
- **[Claude Code](https://docs.claude.com/en/docs/claude-code/overview)** ou **[Claude Desktop](https://claude.ai/download)**
- Uma conta ativa no Studeo

## 🚀 Instalação

```bash
# 1. Clone o repositório
git clone https://github.com/<seu-usuario>/mcp-studeo.git
cd mcp-studeo

# 2. Instale as dependências (cria o .venv automaticamente)
uv sync

# 3. Crie o seu arquivo de configuração
cp .env.example .env
```

Abra o `.env` e preencha:

| Variável | Para que serve |
|----------|----------------|
| `STUDEO_TOKEN` | Seu token de acesso (veja a próxima seção). **Obrigatório.** |
| `STUDEO_BASE_URL` | URL base da API, usada pelo script `scripts/validar_api.py`. Opcional: o servidor já sabe qual é. |

## 🔑 Como pegar seu token

1. Entre no Studeo pelo navegador normalmente.
2. Aperte **F12** para abrir as ferramentas do desenvolvedor e vá na aba **Network** (Rede).
3. No filtro de tipos, clique em **Fetch/XHR**.
4. Recarregue a página (**F5**) ou abra uma disciplina para gerar requisições.
5. Clique em qualquer requisição feita para o domínio **`studeoapi.unicesumar.edu.br`**.
6. Em **Headers → Request Headers**, copie o valor de **`Authorization`**.
7. Cole no `.env`:

   ```dotenv
   STUDEO_TOKEN=cole_aqui_o_valor
   ```

> [!WARNING]
> - O token **vale cerca de 4 horas**. Quando expirar, as tools respondem `token expirado, cole um novo no .env`. É só repetir os passos acima: **não precisa reiniciar o servidor**, porque o token é relido a cada requisição.
> - O token é **pessoal** e dá acesso à sua conta. **Nunca compartilhe**, nunca cole em chats ou issues e cuidado com prints da aba Network.
> - Cole o valor **puro**: **sem** a palavra `Bearer` e **sem aspas**.

## 🔌 Registrar o MCP

### Claude Code

Na pasta do projeto, rode:

```bash
claude mcp add -s user studeo -- uv run --directory "$(pwd)" server.py
```

O `-s user` deixa o MCP disponível em qualquer pasta em que você abrir o Claude Code.

### Claude Desktop

Edite o `claude_desktop_config.json` (no app: **Settings → Developer → Edit Config**) e adicione o servidor.

**macOS / Linux:**

```json
{
  "mcpServers": {
    "studeo": {
      "command": "uv",
      "args": ["run", "--directory", "/caminho/absoluto/para/mcp-studeo", "server.py"]
    }
  }
}
```

**Windows, com o projeto dentro do WSL:**

```json
{
  "mcpServers": {
    "studeo": {
      "command": "wsl.exe",
      "args": ["-d", "Ubuntu", "--", "bash", "-lc", "cd ~/mcp-studeo && uv run server.py"]
    }
  }
}
```

> Troque `Ubuntu` pelo nome da sua distro (veja com `wsl -l -v`) e ajuste o caminho se você clonou em outra pasta. Depois de salvar, reinicie o Claude Desktop.

## 🧪 Primeiros testes

1. No Claude Code, digite **`/mcp`** e confira se o `studeo` aparece como conectado.
2. Faça algumas perguntas:
   - "Liste minhas disciplinas deste semestre."
   - "Quais atividades estão em aberto e quando vencem?"
   - "Como está a minha frequência?"

Quer testar sem o Claude? Os scripts imprimem só resumos (status e nomes de campos), nunca o conteúdo das respostas:

```bash
uv run python scripts/testar_local.py          # testes offline (allowlist, token expirado)
uv run python scripts/testar_local.py --rede   # chama as tools de verdade na API
uv run python scripts/validar_api.py           # valida as rotas de leitura fora do navegador
```

## 🔒 Segurança e boas práticas

| Proteção | Como funciona |
|----------|---------------|
| **Allowlist de rotas exatas** | Toda requisição passa por uma lista fechada de rotas de leitura (com método e formato dos parâmetros). Qualquer outra rota é recusada antes de sair do seu computador, e uma lista de bloqueio explícita barra escrita, telemetria e dados cadastrais. |
| **Validação de parâmetros** | Shortnames, IDs e hashes são conferidos por formato e codificados antes de entrar na URL. O destino dos downloads é verificado para não sair de `~/studeo/materiais/`. |
| **Nenhuma tool genérica** | Não existe uma tool do tipo "faça um GET em qualquer URL". Cada tool tem um propósito e consultas fixas. |
| **Rate limit e cache** | Uma requisição por vez, com ~1 s de intervalo, e no máximo 1 nova tentativa em erro 429/5xx. Há cache em memória por tipo de dado (de 5 min a 24 h), o que evita repetir consultas. |
| **Filtragem de dados pessoais** | As respostas não incluem RA, e-mails, nomes de colegas nem dados da coordenação. No fórum, as respostas da turma aparecem só com texto e data. |
| **Conteúdo de terceiros como não-instrução** | ⏳ *Pendente.* Hoje o servidor não marca textos de fóruns, avisos e materiais como "dados, não instruções". Enquanto isso, desconfie se o Claude parecer seguir ordens vindas desses textos. |
| **`.env` protegido do Claude** | O `.claude/settings.json` do projeto bloqueia a leitura do `.env`, dos `.har` e da pasta `capturas/` pelo Claude Code. O token também nunca é logado. |
| **Nada sensível no git** | `.env`, `*.har` e `capturas/` estão no `.gitignore`. **Nunca** faça commit desses arquivos, nem force com `git add -f`. |

## ⚠️ Limitações conhecidas

- **O token expira em ~4 h** e precisa ser colado de novo à mão (a renovação automática está no roadmap).
- **Usar o MCP NÃO conta como acesso nem frequência no Studeo.** Ele não registra visualizações, então continue acessando as aulas e os materiais pelo site.
- **A API é interna** e pode mudar sem aviso. Se uma tool começar a falhar, pode ser isso.
- **Horários de aula estão fora do escopo.**

## 📁 Estrutura de pastas

```text
mcp-studeo/
├── server.py              # servidor MCP: define as tools e formata as respostas
├── studeo_client.py       # cliente HTTP: allowlist, rate limit, cache, token do .env
├── scripts/
│   ├── testar_local.py    # testa o servidor sem o Claude (offline ou com --rede)
│   └── validar_api.py     # valida as rotas de leitura fora do navegador
├── docs/
│   └── endpoints.md       # catálogo detalhado da API mapeada
├── .claude/
│   └── settings.json      # impede o Claude Code de ler .env, .har e capturas/
├── capturas/              # HARs locais (ignorado pelo git)
├── .env.example           # modelo do arquivo de configuração
├── .env                   # seu token (ignorado pelo git)
├── CLAUDE.md              # regras do projeto para o Claude Code
└── pyproject.toml         # dependências (gerenciadas pelo uv)
```

Os detalhes técnicos da API ficam em [`docs/endpoints.md`](docs/endpoints.md).

## 🗺️ Roadmap

- [x] Mapeamento da API de leitura
- [x] v1 somente leitura
- [ ] Renovação automática do token
- [ ] Desktop extension (`.mcpb`) para o Claude Desktop
- [ ] Testes de segurança automatizados

## 🤝 Uso responsável

- **Uso pessoal:** cada pessoa usa com **a própria conta** e o próprio token.
- **Direitos autorais:** apostilas e materiais baixados são protegidos. Use para estudar e **não redistribua**.
- **Integridade acadêmica:** use o Claude para entender, revisar e se organizar, nunca para produzir as atividades avaliadas no seu lugar.
- **Falhas de segurança:** se você encontrar alguma falha na plataforma, **reporte à instituição pelo Portal de Privacidade** e não explore.

## 📄 Licença

Todos os direitos reservados. Repositório privado, uso pessoal.
