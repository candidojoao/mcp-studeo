# Endpoints da API interna do Studeo

Mapeado em 2026-11-16 navegando com o Claude in Chrome na sessão do próprio aluno, **somente leitura**.
Valores sensíveis (tokens, cookies, RA, nomes, e-mails, IDs pessoais) aparecem como `<REDACTED>` ou como placeholder `{...}`.

## Visão geral

| Item | Valor |
|------|-------|
| Front-end (SPA Angular) | `https://studeo.unicesumar.edu.br` |
| API | `https://studeoapi.unicesumar.edu.br` |
| CDN de arquivos | `https://conteudoava.unicesumar.edu.br` |
| Organização da API | microserviços por prefixo: `ambiente-api-controller`, `objeto-ensino-api-controller`, `forum-api-controller`, `lyceum-api-controller` (acadêmico/ERP), `central-anexo-api-controller` (arquivos), `auth-api-controller`, `controle-acesso-api-controller`, `log-acesso-api-controller` (telemetria) |
| Formato | JSON; listas paginadas devolvem `{lastPage, currentPage, nextPage, previousPage, totalRegisters, pageOffset, listData: [...]}` |

### Autenticação

- **Header `Authorization`** com JWT (RS256, `claims: iss, sub, exp, iat, dat`), validade de **4 h** (14 400 s). Header `Accept: application/json`. POSTs também mandam `Content-Type: application/json`.
- **Não há cookie de sessão**: os cookies do domínio são só de analytics/consentimento.
- O front guarda os tokens no `localStorage`:
  - `unicesumar.ead.nest@auth:access-token`: `<REDACTED>` (string JSON)
  - `unicesumar.ead.nest@auth:refresh-token`: `<REDACTED>`
  - `unicesumar.ead.nest@decoded_payload`: payload decodificado (contém dados pessoais)
- Endpoints de sessão vistos no bundle JS:
  - `GET /auth-api-controller/auth/token/time-info`: tempo restante do token (leitura, chamado na home)
  - `/auth-api-controller/auth/token/renew`: renovação do token (método e corpo **a confirmar no HAR**)
  - `/auth-api-controller/auth/token/create`, `create-ldap`, `validateBackdoor`, `/iam-api-controller/auth/token/recreate-ldap`: login. **Não usar** (o login é sempre manual).

### Placeholders

| Placeholder | O que é | Onde obter |
|-------------|---------|------------|
| `{shortname}` | código da turma-disciplina, ex.: `{ano}_{sem}_{turma}_{cdDisciplina}` | `aluno/disciplina` → `cdShortname` |
| `{cdCurso}` | sigla do curso | `disciplina/shortname/{shortname}` → `idCurso.cdCurso` |
| `{cdDisciplina}`, `{turma}`, `{ano}`, `{semestre}` | partes do shortname | `aluno/disciplina` → `cdDisciplina`, `cdTurma`, `ano`, `semestre` |
| `{legenda}` | bloco/unidade da disciplina (`a1b`, `a2b`... = bimestres no presencial) | presentes na própria disciplina |
| `{idTopico}`, `{idForum}` | IDs do fórum | listagens de fórum/tópico |
| `{hash}` | `nomeArquivoHash` (hex de 128 caracteres) | listagens de material/arquivos |
| `{ra}` | RA do aluno: `<REDACTED>` | não gravar |

---

## Rotas de leitura (por tela)

Todas são `GET` com `Authorization`, salvo indicação. Os caminhos são relativos a `https://studeoapi.unicesumar.edu.br`.

### Home (`/studeo/aluno/app/home-presencial`)

> Ao abrir `/app/home`, o app pode redirecionar para `/access/rules` (avisos obrigatórios, como a pesquisa CPA). Acessar a URL da home diretamente funciona.

| Tela | Método | Rota | Params | Auth | Campos úteis |
|------|--------|------|--------|------|--------------|
| Home | GET | `/auth-api-controller/auth/token/time-info` | – | Bearer | tempo restante do token |
| Home | GET | `/ambiente-api-controller/api/aluno/disciplina/active` | – | Bearer | disciplinas ativas |
| Home | GET | `/ambiente-api-controller/api/aluno/disciplina/curricular/{true\|false}` | flag curricular | Bearer | disciplinas curriculares / extras |
| Home | GET | `/ambiente-api-controller/api/aluno/disciplina/afazer` | – | Bearer | pendências por disciplina |
| Home | GET | `/objeto-ensino-api-controller/api/plano-estudo/disciplinas-usuario` | – | Bearer | eventos do plano de estudo (provável fonte do sino "Notificações de prazo") |
| Home | GET | `/controle-acesso-api-controller/api/usuario-regra` | – | Bearer | regras/avisos obrigatórios |
| Home | GET | `/atendimento-api-controller/api/atendimento/push` | `init=true` | Bearer | contadores do "Fale com mediador" |

### Lista de disciplinas (`/studeo/aluno/ambiente/disciplina`)

| Tela | Método | Rota | Params | Auth | Campos úteis |
|------|--------|------|--------|------|--------------|
| Disciplinas | GET | `/ambiente-api-controller/api/aluno/disciplina` | – | Bearer | `[{idDisciplina, nmDisciplina, cdShortname, cdDisciplina, cdTurma, ano, semestre, tpMatricula, flAtivo, flCurricular, flDigital}]` |
| Disciplinas | GET | `/ambiente-api-controller/api/aluno/disciplina/matriculados` | – | Bearer | mesma estrutura, só as matriculadas |
| Disciplinas | GET | `/lyceum-api-controller/api/disciplina/disciplinas_pendentes` | – | Bearer | `[{disciplina, nome, serie_ideal}]` (dependências) |
| Disciplinas | GET | `/ambiente-api-controller/api/disciplina-provas-online/find-all` | – | Bearer | provas online (vazio na captura) |

### Página da disciplina (`/studeo/aluno/ambiente/disciplina/{shortname}`)

| Tela | Método | Rota | Params | Auth | Campos úteis |
|------|--------|------|--------|------|--------------|
| Disciplina | GET | `/ambiente-api-controller/api/disciplina/shortname/{shortname}` | – | Bearer | `id, nmDisciplina, dsDisciplina, cdDisciplina, cdTurma, idCurso{cdCurso, nmCurso}, idDisciplinaTemplate` |
| Disciplina | GET | `/ambiente-api-controller/api/disciplina-matricula/usuarios/{shortname}/{papel}` | `papel` = `DOCENTE - PRESENCIAL`, `COORDENADOR - PRESENCIAL` | Bearer | `[{nmUsuario, dsEmail}]` (docentes) |
| Disciplina | GET | `/objeto-ensino-api-controller/api/aula/{shortname}[/{legenda}]` | – | Bearer | aulas (vazio no presencial) |
| Disciplina | GET | `/objeto-ensino-api-controller/api/aula/extra/shortname/{shortname}/tipo/customizado` | – | Bearer | aulas extras |
| Disciplina | GET | `/objeto-ensino-api-controller/api/plano-estudo/count-{next\|before\|today}/{shortname}` | – | Bearer | número |
| Disciplina | GET | `/objeto-ensino-api-controller/api/plano-estudo/list-{next\|before}/{shortname}/{limite}/{offset}` | ex.: `10/0` | Bearer | `[{dhInicial, dhFinal, dsPlanoDeEstudoTipoEvento, dsPlanoDeEstudoSubTipoEvento, dsPlanoDeEstudoTipoAlerta}]` (**prazos/calendário**) |
| Disciplina | GET | `/objeto-ensino-api-controller/api/acompanhamento/acompanhamento-geral/{shortname}` | – | Bearer | `[{tipo, concluido, total, percentual}]` |
| Disciplina | GET | `/objeto-ensino-api-controller/api/acompanhamento/acompanhamento-especifico/{shortname}` | – | Bearer | `[{evento, status, dataInicio, dataFim, qtdeQuestao, qtdeQuestoesRespondidas, nota, tipo}]` |
| Disciplina | GET | `/objeto-ensino-api-controller/api/plano-ensino/{shortname}` | – | Bearer | plano de ensino (EAD/digital) |
| Disciplina | GET | `/ambiente-api-controller/api/turma-sincronizacao-classroom/id-calendario-turma/{shortname}` | – | Bearer | 204 quando não há Classroom |

### Plano de ensino presencial (`.../disciplina/{shortname}/planopresencial`)

Os dados vêm em JSON e são renderizados na tela; não é arquivo para baixar.

| Tela | Método | Rota | Params | Auth | Campos úteis |
|------|--------|------|--------|------|--------------|
| Plano | GET | `/lyceum-api-controller/api/plano-ensino/comum/{cdCurso}/{cdDisciplina}/{ano}` | – | Bearer | `objetivo, justificativa, ementa, ds_metodologia, ds_programa` |
| Plano | GET | `/lyceum-api-controller/api/plano-ensino/especifico/{cdCurso}/{cdDisciplina}/{ano}/{semestre}/{turma}` | – | Bearer | `avaliacao, periodico` |
| Plano | GET | `/lyceum-api-controller/api/plano-ensino/habilidades/{cdCurso}/{cdDisciplina}/{ano}` | – | Bearer | `[string]` |
| Plano | GET | `/lyceum-api-controller/api/plano-ensino/bibliografiaComum/{ano}/{cdCurso}/{cdDisciplina}` | – | Bearer | `[string]` |
| Plano | GET | `/lyceum-api-controller/api/plano-ensino/bibliografiaEspecifico/{ano}/{cdCurso}/{cdDisciplina}/{semestre}/{turma}` | – | Bearer | `[string]` |
| Plano | GET | `/lyceum-api-controller/api/plano-ensino/professorAtivo/{turma}/{cdDisciplina}/{ano}/{semestre}` | – | Bearer | `{nome, titulacao}` |
| Plano | GET | `/lyceum-api-controller/api/plano-ensino/coordenacaoByCursoAndTipo/{cdCurso}/COORDENADOR` | – | Bearer | `[{lyDocente{nomeCompl, titulacao}}]` |
| Plano | GET | `/lyceum-api-controller/api/plano-ensino/diretorCurso/{cdCurso}` | – | Bearer | `{nome, titulacao}` |

### Materiais e apostilas

| Tela | Método | Rota | Params | Auth | Campos úteis |
|------|--------|------|--------|------|--------------|
| Disciplina | GET | `/objeto-ensino-api-controller/api/material-estudo/{shortname}[/{legenda}]` | – | Bearer | `[{idApostila, idArquivo, titulo, descricao, tipo, nomeArquivoHash}]` |
| Disciplina | GET | `/objeto-ensino-api-controller/api/arquivo/aula-conceitual/{shortname}[/{legenda}]` | – | Bearer | `[{descricao, cdLegenda, avaDownload, arquivoItemList[{id, ordem, descricaoArquivo, arquivoItemTipoList, visualizado}]}]` |
| Disciplina | GET | `/objeto-ensino-api-controller/api/arquivo/estudo-caso/{shortname}` | – | Bearer | mesma estrutura de `aula-conceitual` |
| Disciplina | GET | `/objeto-ensino-api-controller/api/arquivo/video-extra/{shortname}` | `legenda` (opcional) | Bearer | vídeos extras |
| Disciplina | GET | `/objeto-ensino-api-controller/api/arquivo/podcast/{shortname}` | – | Bearer | podcasts |
| Disciplina | GET | `/objeto-ensino-api-controller/api/arquivo/aula-libra/{shortname}` · `.../estudo-caso-libras/{shortname}` | – | Bearer | versões em Libras |
| Arquivos (`.../{shortname}/arquivos`) | GET | `/ambiente-api-controller/api/arquivo/disciplina/{shortname}` | – | Bearer | `[{idArquivoGeral, idArquivo, titulo, descricao, tipo, dsUrl, nomeArquivoHash, nomeCategoria}]` |

### Downloads

| Tipo | Método | URL | Auth | Observação |
|------|--------|-----|------|------------|
| Apostila (PDF) | GET | `https://studeoapi.unicesumar.edu.br/central-anexo-api-controller/api-conteudo/download/apostila/{hash}.pdf` | **nenhuma** (abre em aba nova, sem header nem cookie) | `{hash}` = `nomeArquivoHash` de `material-estudo` |
| Arquivo geral (PDF/DOCX) | GET | `https://studeoapi.unicesumar.edu.br/central-anexo-api-controller/api-conteudo/download/arquivo-geral/{hash}.{ext}` | Bearer (XHR) | `application/octet-stream`; extensão vem de `tipo`/`titulo` |
| Arquivo geral via CDN | GET | `https://conteudoava.unicesumar.edu.br/download/arquivo-geral/{hash}.{ext}/<REDACTED>` | token fixo do app no path | o token do path é estático (`alg: none`, igual para todos os usuários), não é da sessão |
| Imagem de banner | GET | `/central-anexo-api-controller/api-conteudo/display/arquivo-banner-web/{hash}.png?redirect=false` | Bearer | irrelevante para o MCP |
| Vídeo ("Assistir") | – | **não mapeado** | – | link gerado por JS; não clicado |

### Atividades (listagem e status)

| Tela | Método | Rota | Params | Auth | Campos úteis |
|------|--------|------|--------|------|--------------|
| Disciplina | GET | `/objeto-ensino-api-controller/api/questionario/disciplina/{shortname}` | – | Bearer | `[{idQuestionario, descricao, legenda, tipo, dataInicial, dataFinal, diffDataFinal, tempoMax, notaQuestionario, feedback, dataGabarito}]` |
| Disciplina | GET | `/objeto-ensino-api-controller/api/questionario/disciplina/{shortname}/MAPA` | – | Bearer | mesma estrutura, só MAPA |
| Disciplina | POST (consulta) | `/objeto-ensino-api-controller/api/questionario/status/` | corpo JSON (estrutura **a confirmar no HAR**) | Bearer | `[{idQuestionario, status}]` |
| Acompanhamento de Atividades (painel do topo) | POST (consulta) | `/objeto-ensino-api-controller/api/questionario/afazer/` | corpo JSON (estrutura **a confirmar no HAR**) | Bearer | `[{shortname, somaAtividades, proximaAtividade}]` |

> O **enunciado** das atividades não foi aberto: entrar num questionário/MAPA pode iniciar uma tentativa. Fica para o HAR, capturado pelo próprio usuário.

### Fóruns (somente leitura)

| Tela | Método | Rota | Params | Auth | Campos úteis |
|------|--------|------|--------|------|--------------|
| Disciplina / Fórum | GET | `/forum-api-controller/api/aluno/forum/disciplina/{shortname}` | `page`, `offset`, `categorias=FORUM` | Bearer | paginado; `listData[{id, nmForum, idForumCategoria{cdCategoria}, topicoList[...]}]` |
| Disciplina / Fórum | GET | `/forum-api-controller/api/aluno/topico/disciplina/{shortname}` | `page`, `offset`, `categorias` | Bearer | paginado; `listData[{id, dsTema, dsMensagem, nrNota, dhInsert, flPrazoAberto, prazoTopicoList}]` |
| Tópico (`.../forum/resposta/{idForum}/{idTopico}`) | GET | `/forum-api-controller/api/aluno/topico/{idTopico}` | – | Bearer | `{dsTema, dsMensagem, nrNota, flPrazoAberto, prazoTopicoList[{dtDataFinal, nrPorcentagem}], topicoAnexoList}` |
| Tópico | GET | `/forum-api-controller/api/aluno/resposta/topico/{idTopico}/participacao` | – | Bearer | minhas respostas: `[{dsTexto, dhInsert, nrCurtida, idRespostaNota{nrNota}}]` |
| Tópico | GET | `/forum-api-controller/api/aluno/resposta/topico/{idTopico}/shortname/{shortname}` | `page`, `offset` | Bearer | paginado; respostas dos colegas |

### Avisos (mural)

Usa as mesmas rotas do fórum, com `categorias=MURAL_AVISO` (tela `.../forum/list?cdCategoria=MURAL_AVISO`).

| Tela | Método | Rota | Params | Auth | Campos úteis |
|------|--------|------|--------|------|--------------|
| Avisos | GET | `/forum-api-controller/api/aluno/forum/disciplina/{shortname}` | `page`, `offset`, `categorias=MURAL_AVISO` | Bearer | fóruns do tipo mural |
| Avisos | GET | `/forum-api-controller/api/aluno/topico/disciplina/{shortname}` | `page`, `offset`, `categorias=MURAL_AVISO` | Bearer | avisos (tópicos) |

### Notas (`/studeo/aluno/ambiente/boletim/list`)

| Tela | Método | Rota | Params | Auth | Campos úteis |
|------|--------|------|--------|------|--------------|
| Boletim | GET | `/lyceum-api-controller/api/disciplina/boletim_detalhe_boletim_presencial/{cdCurso}` | – | Bearer | `[{disciplina, nome, bim1..bim4, s1b1, s1b2, s2b3, s2b4, total_faltas, sinergica}]` |
| Boletim | GET | `/lyceum-api-controller/api/disciplina/boletim_detalhe_boletim_sinergica/{cdDisciplina}` | – | Bearer | `[{nome, conceito, ordem}]` (MAPA, AE, Fórum, MP, MF... das disciplinas digitais) |

### Calendário / prazos

Não há uma tela própria de calendário. Os prazos vêm de:
- `plano-estudo/list-next` e `list-before` por disciplina (tabela acima);
- `plano-estudo/disciplinas-usuario` e `aluno/disciplina/afazer` (home);
- `questionario/disciplina/{shortname}` → `dataInicial` e `dataFinal`.

O sino "Notificações de prazo" não fez nenhuma requisição ao abrir: usa os dados já carregados na home.

### Dados pessoais (não usar no MCP)

| Método | Rota | Por quê |
|--------|------|---------|
| GET | `/lyceum-api-controller/api/aluno/dados_cadastrais` | endereço, telefone, e-mail, documentos |
| GET | `/controle-acesso-api-controller/api/usuario/info-login` | dados de login do usuário |
| GET | `/controle-acesso-api-controller/api/usuario-foto/{ra\|login}` | foto, com RA no path |
| GET | `/cpa-api-controller/api/voucher/disciplina/{shortname}/{ra}?tipo=3` | pesquisa CPA, com RA no path |

---

## Rotas de escrita (NÃO USAR)

Apenas referência. **Nenhuma foi executada manualmente.** As de telemetria são disparadas pelo próprio app ao navegar.

### Telemetria disparada automaticamente pelo front

| Método | Rota | O que faz |
|--------|------|-----------|
| POST | `/log-acesso-api-controller/api/sessao/` | registra sessão |
| POST | `/log-acesso-api-controller/api/navegador-detalhe/` | registra navegador/IP |
| POST | `/log-acesso-api-controller/api/evento/` | registra cada tela/clique |
| POST | `/ambiente-api-controller/api/usuario-log-acesso-disciplina/{shortname}` | registra acesso à disciplina |
| GET (com efeito) | `/objeto-ensino-api-controller/api/material-estudo/log-material-estudo/{idApostila}` | registra visualização da apostila antes do download |
| POST | `/ambiente-api-controller/api/disciplina/token-gamification` | token da gamificação |

### Envio de conteúdo (extraídas do bundle JS; métodos inferidos)

| Rota | Função |
|------|--------|
| `/forum-api-controller/api/aluno/resposta` · `/resposta/{id}` | criar/editar/excluir resposta em fórum |
| `/forum-api-controller/api/aluno/resposta/topico/{idTopico}/marcada` | marcar resposta |
| `/forum-api-controller/api/resposta-anexo[/{id}]` | anexo de resposta |
| `/forum-api-controller/api/resposta-curtida[/{id}]` | curtir resposta |
| `/forum-api-controller/api/resposta-marcado[/{id}]` | marcar resposta |
| `/objeto-ensino-api-controller/api/questao/resposta[/{id}]` | responder questão |
| `/objeto-ensino-api-controller/api/questionario/nova-tentativa/{id}` | iniciar tentativa |
| `/objeto-ensino-api-controller/api/questionario/finaliza/{id}` | finalizar/entregar questionário |
| `/central-anexo-api-controller/api-conteudo/upload` · `/upload-audio/arquivo-geral` | upload de arquivos |
| `/atendimento-api-controller/.../atendimento/finaliza` | encerrar atendimento |
| `/auth-api-controller/auth/token/create`, `create-ldap`, `validateBackdoor` | login: **nunca** automatizar |

---

## Estratégia de coleta (para o MCP)

1. **Usar a API JSON, não scraping de HTML.** O front é uma SPA Angular: o HTML não traz os dados, e tudo o que aparece na tela vem das rotas acima. O MCP chama essas rotas diretamente com `httpx`.
2. **Token:**
   - O login é sempre manual, no navegador. O usuário copia o `access-token` do localStorage (DevTools → Application → Local Storage) para `STUDEO_TOKEN` no `.env`. O token vale 4 h.
   - O MCP consulta `auth/token/time-info` na inicialização. Em caso de `401`, para e pede um token novo; nunca tenta logar com senha.
   - Opcional, depois de confirmar no HAR: renovar via `auth/token/renew` com o refresh-token, também guardado só no `.env`.
3. **Headers mínimos:** `Authorization: Bearer <token>` e `Accept: application/json`. Conferir no HAR se a API exige `Origin`/`Referer` de `studeo.unicesumar.edu.br`.
4. **Coleta sob demanda, sem varredura:**
   - Ponto de entrada: `aluno/disciplina`, que dá os `cdShortname`.
   - As outras rotas só são chamadas quando uma tool pede aquela disciplina.
   - Paginação via `page`/`offset`, só até onde a tool precisar.
5. **Ritmo e cache:**
   - Requisições sequenciais, com no mínimo ~1 s entre elas.
   - Cache em memória/disco local com TTL, por exemplo: disciplinas e materiais 24 h, plano de ensino 7 dias, boletim 1 h, fóruns/avisos 15 min.
   - Backoff exponencial em `429`/`5xx`.
6. **Não replicar telemetria:** o MCP não chama `log-acesso-*`, `usuario-log-acesso-disciplina`, `log-material-estudo` nem `token-gamification`.
7. **Downloads:**
   - Apostila: `download/apostila/{hash}.pdf`, sem auth.
   - Arquivos gerais: `download/arquivo-geral/{hash}.{ext}`, com Bearer.
   - Salvar numa pasta local ignorada pelo git, verificando o `Content-Type`.
8. **Fallback:** telas sem rota mapeada (vídeo, enunciado de atividade) ficam para o HAR ou para uma leitura pontual com o Claude in Chrome. Não usar automação de navegador headless com credenciais.

## Pendências (cruzar com o HAR)

- Corpo de `POST questionario/status/` e `POST questionario/afazer/`.
- Método e corpo de `auth/token/renew`; formato exato do header (`Bearer <jwt>` ou só o JWT).
- Se a API exige `Origin`/`Referer`.
- Enunciado de atividade (AE/MAPA) e player de vídeo ("Assistir").
- Telas não visitadas: Frequência nas Aulas, Histórico, Horários, Financeiro.
