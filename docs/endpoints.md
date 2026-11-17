# Endpoints da API interna do Studeo

Mapeado em 2026-11-16 em duas passadas com o Claude in Chrome, na sessão do próprio aluno, **somente leitura**:
1. Navegação pelas telas principais (home, disciplinas, materiais, fóruns, avisos, notas).
2. Complemento: atividades encerradas (enunciado), frequência, histórico, horários, autenticação e headers.

Valores sensíveis (tokens, cookies, RA, nomes, e-mails, IDs pessoais, hashes de arquivo) aparecem como `<REDACTED>` ou como placeholder `{...}`.

**Coluna "Conf.":** `rede` = requisição observada na rede durante a navegação · `JS` = vista só no bundle JavaScript do front (falta confirmar a resposta real).

## Visão geral

| Item | Valor |
|------|-------|
| Front-end (SPA) | `https://studeo.unicesumar.edu.br` |
| API | `https://studeoapi.unicesumar.edu.br` |
| CDN de arquivos | `https://conteudoava.unicesumar.edu.br` |
| Outras APIs (fora do escopo) | `apiava.unicesumar.edu.br` (EAD), `api-financial.vitru.com.br` (financeiro) |
| Organização da API | microserviços por prefixo: `ambiente-api-controller`, `objeto-ensino-api-controller`, `forum-api-controller`, `lyceum-api-controller` (acadêmico/ERP), `central-anexo-api-controller` (arquivos), `auth-api-controller`, `controle-acesso-api-controller`, `log-acesso-api-controller` (telemetria) |
| Formato | JSON; datas quase sempre em epoch ms (a frequência usa texto); listas paginadas devolvem `{lastPage, currentPage, nextPage, previousPage, totalRegisters, pageOffset, listData: [...]}` |

> **Rotas do front:** na primeira passada as URLs apareceram como caminho (`/studeo/aluno/ambiente/...`); no complemento, como hashbang (`#!/app/studeo/aluno/ambiente/...`). As rotas da API são as mesmas nas duas.

---

## Autenticação

### Headers

| Requisição | Headers definidos pelo app |
|------------|----------------------------|
| GET para `studeoapi` | `Accept: application/json, text/plain, */*` · `Authorization: <REDACTED>` |
| POST para `studeoapi` | os mesmos, mais `Content-Type: application/json;charset=utf-8` |
| Rotas com `skipAuthorization` (`time-info`, `renew`, login) | **sem** `Authorization` |

- **Formato do `Authorization`** (regra do `AuthInterceptor`):
  - Para `studeoapi`: o **token puro, sem o prefixo `Bearer`**.
  - Para `apiava`: `Studeo <token>`.
- **Nenhum header `x-...` customizado.**
- **Cookies:** não há cookie de sessão; os do domínio são só de analytics/consentimento.
- **`Origin`/`Referer`:** o navegador manda `https://studeo.unicesumar.edu.br`, mas **não são exigidos**: validado em 2026-11-16 fora do navegador (httpx no WSL), GETs e o POST `questionario/status/` só com `Authorization` e `Accept` voltaram 200.

### Tokens (localStorage)

Os valores ficam salvos como **string JSON, com aspas**: é preciso fazer `JSON.parse` ou tirar as aspas antes de usar.

| Chave | Conteúdo | Validade (exp − iat) |
|-------|----------|----------------------|
| `unicesumar.ead.nest@auth:access-token` | JWT RS256. Claims: `iss, sub, exp, iat, dat{rut, def, trs, eml, itg, rol, emg}` | 14 400 s (**4 h**) |
| `unicesumar.ead.nest@auth:refresh-token` | JWT RS256, mesmos campos | 21 600 s (**6 h**) |
| `unicesumar.ead.nest@jwt_token_vitru` | token das APIs Vitru (financeiro): **não usar** | 7 dias |
| `unicesumar.ead.nest@decoded_payload`, `vitru_curso`, `vitru_aluno_unicesumar`, `jwt_token_date` | dados auxiliares, alguns pessoais | – |

### Rotas de sessão

| Método | Rota | Auth | Conf. | Observação |
|--------|------|------|-------|------------|
| GET | `/auth-api-controller/auth/token/time-info` | **nenhuma** | rede | `{timestamp, timezone, timezoneId}`: relógio do servidor; o front chama a cada 5 min |
| POST | `/auth-api-controller/auth/token/renew` | **nenhuma** | JS | corpo `{"refreshToken": <REDACTED>}` → `{token, refreshToken, ...}`. **O refresh token também é trocado** a cada renovação |

**Quando o front renova o token:**
1. Ao carregar o app, se os dois tokens são válidos.
2. Em resposta 401: guarda as requisições, renova uma vez e repete todas. Se a renovação falha, faz logout (`REFRESH_ERROR`).
3. Ao entrar numa rota `app.**` com o access vencido e o refresh ainda válido.
4. Por evento manual.

O front **não** renova por timer.

---

## Placeholders

| Placeholder | O que é | Onde obter |
|-------------|---------|------------|
| `{shortname}` | código da turma-disciplina (`cdShortname`), ex.: `{ano}_{sem}_{turma}_{cdDisciplina}` | `aluno/disciplina` → `cdShortname` |
| `{cdCurso}` | sigla do curso | `disciplina/shortname/{shortname}` → `idCurso.cdCurso` |
| `{cdDisciplina}`, `{turma}`, `{ano}`, `{semestre}` | partes do shortname | `aluno/disciplina` → `cdDisciplina`, `cdTurma`, `ano`, `semestre` |
| `{legenda}` | bloco/unidade da disciplina (`a1b`, `a2b`... = bimestres no presencial) | presentes na própria disciplina |
| `{idQuestionario}`, `{idQuestao}` | IDs de atividade | `questionario/disciplina/{shortname}` |
| `{idTopico}`, `{idForum}` | IDs do fórum | listagens de fórum/tópico |
| `{hash}` | `nomeArquivoHash` (hex de 128 caracteres) | listagens de material/arquivos, `resposta.anexo` |
| `{ra}` | RA do aluno: `<REDACTED>` | não gravar |

---

## Rotas de leitura (por tela)

Caminhos relativos a `https://studeoapi.unicesumar.edu.br`. Auth `token` = header `Authorization` com o token puro.

### Home (`/studeo/aluno/app/home-presencial`)

> Ao abrir `/app/home`, o app pode redirecionar para `/access/rules` (avisos obrigatórios, como a pesquisa CPA). Acessar a URL da home diretamente funciona.

| Tela | Método | Rota | Params | Auth | Campos úteis | Conf. |
|------|--------|------|--------|------|--------------|-------|
| Home | GET | `/ambiente-api-controller/api/aluno/disciplina/active` | – | token | disciplinas ativas | rede |
| Home | GET | `/ambiente-api-controller/api/aluno/disciplina/curricular/{true\|false}` | flag curricular | token | disciplinas curriculares / extras | rede |
| Home | GET | `/ambiente-api-controller/api/aluno/disciplina/afazer` | – | token | `{somaTotal, ...}`: contador de pendências | rede |
| Home | GET | `/objeto-ensino-api-controller/api/plano-estudo/disciplinas-usuario` | – | token | eventos do plano de estudo (provável fonte do sino "Notificações de prazo") | rede |
| Home | GET | `/controle-acesso-api-controller/api/usuario-regra` | – | token | regras/avisos obrigatórios | rede |
| Home | GET | `/atendimento-api-controller/api/atendimento/push` | `init=true` | token | contadores do "Fale com mediador" | rede |

### Lista de disciplinas (`/studeo/aluno/ambiente/disciplina`)

| Tela | Método | Rota | Params | Auth | Campos úteis | Conf. |
|------|--------|------|--------|------|--------------|-------|
| Disciplinas | GET | `/ambiente-api-controller/api/aluno/disciplina` | – | token | `[{idDisciplina, nmDisciplina, cdShortname, cdDisciplina, cdTurma, ano, semestre, tpMatricula, flAtivo, flCurricular, flDigital}]`. Traz **todas** as disciplinas já cursadas: `tpMatricula` = `Matriculado` (semestre atual) ou `Histórico`; `flAtivo` vem `true` em todas, então não serve para filtrar | rede |
| Disciplinas / painel Atividades | GET | `/ambiente-api-controller/api/aluno/disciplina/matriculados` | – | token | mesma estrutura, só as do semestre atual (`tpMatricula = Matriculado`) | rede |
| Disciplinas | GET | `/lyceum-api-controller/api/disciplina/disciplinas_pendentes` | – | token | `[{disciplina, nome, serie_ideal}]` (dependências) | rede |
| Disciplinas | GET | `/ambiente-api-controller/api/disciplina-provas-online/find-all` | – | token | provas online (vazio na captura) | rede |

### Página da disciplina (`/studeo/aluno/ambiente/disciplina/{shortname}`)

| Tela | Método | Rota | Params | Auth | Campos úteis | Conf. |
|------|--------|------|--------|------|--------------|-------|
| Disciplina | GET | `/ambiente-api-controller/api/disciplina/shortname/{shortname}` | – | token | `id, nmDisciplina, dsDisciplina, cdDisciplina, cdTurma, idCurso{cdCurso, nmCurso}, idDisciplinaTemplate` | rede |
| Disciplina | GET | `/ambiente-api-controller/api/disciplina-matricula/usuarios/{shortname}/{papel}` | `papel` = `DOCENTE - PRESENCIAL`, `COORDENADOR - PRESENCIAL` | token | `[{nmUsuario, dsEmail}]` (docentes) | rede |
| Disciplina | GET | `/objeto-ensino-api-controller/api/aula/{shortname}[/{legenda}]` | – | token | aulas (vazio no presencial) | rede |
| Disciplina | GET | `/objeto-ensino-api-controller/api/aula/extra/shortname/{shortname}/tipo/customizado` | – | token | aulas extras | rede |
| Disciplina | GET | `/objeto-ensino-api-controller/api/plano-estudo/count-{next\|before\|today}/{shortname}` | – | token | número | rede |
| Disciplina | GET | `/objeto-ensino-api-controller/api/plano-estudo/list-{next\|before}/{shortname}/{limite}/{offset}` | ex.: `10/0` | token | `[{dhInicial, dhFinal, dsPlanoDeEstudoTipoEvento, dsPlanoDeEstudoSubTipoEvento, dsPlanoDeEstudoTipoAlerta}]` (**prazos/calendário**) | rede |
| Disciplina | GET | `/objeto-ensino-api-controller/api/acompanhamento/acompanhamento-geral/{shortname}` | – | token | `[{tipo, concluido, total, percentual}]` | rede |
| Disciplina | GET | `/objeto-ensino-api-controller/api/acompanhamento/acompanhamento-especifico/{shortname}` | – | token | `[{evento, status, dataInicio, dataFim, qtdeQuestao, qtdeQuestoesRespondidas, nota, tipo}]` | rede |
| Disciplina | GET | `/objeto-ensino-api-controller/api/plano-ensino/{shortname}` | – | token | plano de ensino (EAD/digital) | rede |
| Disciplina | GET | `/ambiente-api-controller/api/turma-sincronizacao-classroom/id-calendario-turma/{shortname}` | – | token | 204 quando não há Classroom | rede |

### Plano de ensino presencial (`.../disciplina/{shortname}/planopresencial`)

Os dados vêm em JSON e são renderizados na tela; não é arquivo para baixar.

| Tela | Método | Rota | Params | Auth | Campos úteis | Conf. |
|------|--------|------|--------|------|--------------|-------|
| Plano | GET | `/lyceum-api-controller/api/plano-ensino/comum/{cdCurso}/{cdDisciplina}/{ano}` | – | token | `objetivo, justificativa, ementa, ds_metodologia, ds_programa` | rede |
| Plano | GET | `/lyceum-api-controller/api/plano-ensino/especifico/{cdCurso}/{cdDisciplina}/{ano}/{semestre}/{turma}` | – | token | `avaliacao, periodico` | rede |
| Plano | GET | `/lyceum-api-controller/api/plano-ensino/habilidades/{cdCurso}/{cdDisciplina}/{ano}` | – | token | `[string]` | rede |
| Plano | GET | `/lyceum-api-controller/api/plano-ensino/bibliografiaComum/{ano}/{cdCurso}/{cdDisciplina}` | – | token | `[string]` | rede |
| Plano | GET | `/lyceum-api-controller/api/plano-ensino/bibliografiaEspecifico/{ano}/{cdCurso}/{cdDisciplina}/{semestre}/{turma}` | – | token | `[string]` | rede |
| Plano | GET | `/lyceum-api-controller/api/plano-ensino/professorAtivo/{turma}/{cdDisciplina}/{ano}/{semestre}` | – | token | `{nome, titulacao}` | rede |
| Plano | GET | `/lyceum-api-controller/api/plano-ensino/coordenacaoByCursoAndTipo/{cdCurso}/COORDENADOR` | – | token | `[{lyDocente{nomeCompl, titulacao}}]` | rede |
| Plano | GET | `/lyceum-api-controller/api/plano-ensino/diretorCurso/{cdCurso}` | – | token | `{nome, titulacao}` | rede |

### Materiais e apostilas

| Tela | Método | Rota | Params | Auth | Campos úteis | Conf. |
|------|--------|------|--------|------|--------------|-------|
| Disciplina | GET | `/objeto-ensino-api-controller/api/material-estudo/{shortname}[/{legenda}]` | – | token | `[{idApostila, idArquivo, titulo, descricao, tipo, nomeArquivoHash}]` | rede |
| Disciplina | GET | `/objeto-ensino-api-controller/api/arquivo/aula-conceitual/{shortname}[/{legenda}]` | – | token | `[{descricao, cdLegenda, avaDownload, arquivoItemList[{id, ordem, descricaoArquivo, arquivoItemTipoList, visualizado}]}]` | rede |
| Disciplina | GET | `/objeto-ensino-api-controller/api/arquivo/estudo-caso/{shortname}` | – | token | mesma estrutura de `aula-conceitual` | rede |
| Disciplina | GET | `/objeto-ensino-api-controller/api/arquivo/video-extra/{shortname}` | `legenda` (opcional) | token | vídeos extras | rede |
| Disciplina | GET | `/objeto-ensino-api-controller/api/arquivo/podcast/{shortname}` | – | token | podcasts | rede |
| Disciplina | GET | `/objeto-ensino-api-controller/api/arquivo/aula-libra/{shortname}` · `.../estudo-caso-libras/{shortname}` | – | token | versões em Libras | rede |
| Arquivos (`.../{shortname}/arquivos`) | GET | `/ambiente-api-controller/api/arquivo/disciplina/{shortname}` | – | token | `[{idArquivoGeral, idArquivo, titulo, descricao, tipo, dsUrl, nomeArquivoHash, nomeCategoria}]` | rede |

### Atividades: listagem, status e enunciado

Rota do front da atividade: `.../disciplina/{shortname}/questionario/{idQuestionario}`. Foram abertas só atividades **encerradas**: uma AE (objetiva) e um MAPA (envio de arquivo).

| Tela | Método | Rota | Params / corpo | Auth | Campos úteis | Conf. |
|------|--------|------|----------------|------|--------------|-------|
| Disciplina | GET | `/objeto-ensino-api-controller/api/questionario/disciplina/{shortname}` | – | token | `[{idQuestionario, descricao, legenda, tipo, dataInicial, dataFinal, diffDataFinal, tempoMax, notaQuestionario, feedback, dataGabarito}]` | rede |
| Disciplina | GET | `/objeto-ensino-api-controller/api/questionario/disciplina/{shortname}/MAPA` | – | token | mesma estrutura, só MAPA | rede |
| Disciplina | POST (consulta) | `/objeto-ensino-api-controller/api/questionario/status/` | corpo `[{"idQuestionario": <número>}, ...]` | token | `[{idQuestionario, status}]`; valor visto: `ENCERRADO` | rede |
| Painel Atividades (topo) | POST (consulta) | `/objeto-ensino-api-controller/api/questionario/afazer/` | corpo `{"cdShortname": [<texto>, ...]}` (shortnames de `matriculados`) | token | `[{shortname, somaAtividades, proximaAtividade}]` | rede (corpo: JS) |
| Atividade | GET | `/objeto-ensino-api-controller/api/questionario/{idQuestionario}` | – | token | `{descricao, situacao{codigo, descricao}, dataInicial, dataFinal, finalizado, dataFinalizado, notaAluno, valorQuestionario, gabarito, dataGabarito, liberaNota, mostrarNota, isMultiTentativas, qtdMultiTentativas, tempoMax, questionarioFinalizado{protocolo}, feedback}` | rede |
| Atividade | GET | `/objeto-ensino-api-controller/api/questao/shortname/{shortname}/questionario/{idQuestionario}` | – | token | **enunciado**: `[{idQuestao, tipo, ordem, descricaoTexto, descricaoHtml, anulada, alternativaList[{idAlternativa, descricao}], resposta{idAlternativa, resposta, anexo{nome, tipo, tamanho, nomeArquivoHash}}, gabarito{idAlternativa, resposta}}]` | rede |
| Atividade | GET | `/lyceum-api-controller/api/aluno-disciplina/verificar-exibe-mensagem-condicionada/{idQuestionario}` | – | token | boolean | rede |

**Formato do enunciado:**
- **AE objetiva:** `alternativaList` vem preenchida e `resposta.anexo` vem `null`.
- **MAPA:** `alternativaList` vem `null`, `resposta.anexo` vem preenchido e `gabarito.resposta` é texto.
- O MCP deve preferir `descricaoTexto` ou converter `descricaoHtml` para Markdown.
- `gabarito.idAlternativa` só vem preenchido quando o gabarito foi liberado.
- Ao abrir a atividade, o front também chama `nova-tentativa` (GET) e `log-acesso-questao`. O MCP **não** deve chamar nenhum dos dois (veja a seção de escrita).
- Os valores literais de `tipo` e `situacao.codigo` ainda não foram levantados.

### Downloads

Base de download: `https://studeoapi.unicesumar.edu.br/central-anexo-api-controller/api-conteudo/download`.

| Tipo | Método | URL | Auth | Observação | Conf. |
|------|--------|-----|------|------------|-------|
| Apostila (PDF) | GET | `{base}/apostila/{hash}.pdf` | token (XHR) | `{hash}` = `nomeArquivoHash` de `material-estudo` (às vezes já vem com `.pdf` no fim; remover). Sem token devolve 500. Com token, igual a `arquivo-geral`: o corpo (~400 bytes) é a URL da CDN `https://conteudoava.unicesumar.edu.br/download/apostila/{hash}.pdf/<REDACTED>` | rede |
| Arquivo geral (PDF/DOCX/RAR...) | GET | `{base}/arquivo-geral/{hash}.{ext}` | token (XHR) | **não devolve o arquivo**: o corpo (`application/octet-stream`, ~400 bytes) é o **texto da URL da CDN** abaixo. Extensão vem de `tipo` (`pdf`, `docx`, `rar`, `txt`, `json`...) | rede |
| Arquivo geral via CDN | GET | `https://conteudoava.unicesumar.edu.br/download/arquivo-geral/{hash}.{ext}/<REDACTED>` | token fixo do app no path; **sem** `Authorization` | o token do path é estático (`alg: none`, igual para todos os usuários), não é da sessão. Devolve o arquivo (`application/pdf` etc.). O MCP só segue essa URL se ela vier da rota acima e tiver o mesmo `{hash}` | rede |
| Arquivo enviado pelo aluno (MAPA) | GET | `{base}/questionario-resposta/{hash}` | token | `{hash}` de `resposta.anexo.nomeArquivoHash` | JS |
| Correção do professor (MAPA) | GET | `{base}/questionario-correcao/{hash}` | token | quando existir | JS |
| Imagem de banner | GET | `/central-anexo-api-controller/api-conteudo/display/arquivo-banner-web/{hash}.png?redirect=false` | token | irrelevante para o MCP | rede |
| Vídeo ("Assistir") | – | **não mapeado** | – | link gerado por JS | – |

### Fóruns (somente leitura)

> **Paginação:** `page` começa em **1** (`page=0` devolve 500). `offset` é o tamanho da página (ex.: 10). A resposta traz `{lastPage, lastIndex, startIndex, currentPage, nextPage, previousPage, totalRegisters, pageOffset, listData}`.

| Tela | Método | Rota | Params | Auth | Campos úteis | Conf. |
|------|--------|------|--------|------|--------------|-------|
| Disciplina / Fórum | GET | `/forum-api-controller/api/aluno/forum/disciplina/{shortname}` | `page`, `offset`, `categorias=FORUM` | token | paginado; `listData[{id, nmForum, idForumCategoria{cdCategoria}, topicoList[...]}]` | rede |
| Disciplina / Fórum | GET | `/forum-api-controller/api/aluno/topico/disciplina/{shortname}` | `page`, `offset`, `categorias` | token | paginado; `listData[{id, dsTema, dsMensagem, nrNota, dhInsert, flPrazoAberto, prazoTopicoList}]` | rede |
| Tópico (`.../forum/resposta/{idForum}/{idTopico}`) | GET | `/forum-api-controller/api/aluno/topico/{idTopico}` | – | token | `{dsTema, dsMensagem, nrNota, flPrazoAberto, prazoTopicoList[{dtDataFinal, nrPorcentagem}], topicoAnexoList}` | rede |
| Tópico | GET | `/forum-api-controller/api/aluno/resposta/topico/{idTopico}/participacao` | – | token | minhas respostas: `[{dsTexto, dhInsert, nrCurtida, idRespostaNota{nrNota}}]` | rede |
| Tópico | GET | `/forum-api-controller/api/aluno/resposta/topico/{idTopico}/shortname/{shortname}` | `page`, `offset` | token | paginado; respostas dos colegas | rede |

### Avisos (mural)

Não há rotas próprias: usa as duas listagens da seção **Fóruns** (`aluno/forum/disciplina/{shortname}` e `aluno/topico/disciplina/{shortname}`) com `categorias=MURAL_AVISO` em vez de `FORUM` (tela `.../forum/list?cdCategoria=MURAL_AVISO`). Conf.: rede.

### Notas (`/studeo/aluno/ambiente/boletim/list`)

| Tela | Método | Rota | Params | Auth | Campos úteis | Conf. |
|------|--------|------|--------|------|--------------|-------|
| Boletim | GET | `/lyceum-api-controller/api/disciplina/boletim_detalhe_boletim_presencial/{cdCurso}` | – | token | `[{disciplina, nome, bim1..bim4, s1b1, s1b2, s2b3, s2b4, total_faltas, sinergica}]` | rede |
| Boletim | GET | `/lyceum-api-controller/api/disciplina/boletim_detalhe_boletim_sinergica/{cdDisciplina}` | – | token | `[{nome, conceito, ordem}]` (MAPA, AE, Fórum, MP, MF... das disciplinas digitais) | rede |

### Frequência (`.../ambiente/frequencia-aula`)

| Tela | Método | Rota | Params / corpo | Auth | Campos úteis | Conf. |
|------|--------|------|----------------|------|--------------|-------|
| Frequência | GET | `/lyceum-api-controller/api/frequencia/presencial/informacoes-curso/{cdCurso}` | – | token | `[{ANO, SEMESTRE, TURMA, DISCIPLINA, NOME_DISCIPLINA, AULAS_PREVISTAS, AULAS_DADAS, FALTAS, NOME_DOCENTE, NOME_CURSO}]`. Também traz `NOME_COORD`, `EMAIL_COORD` e `NUM_COORD`: **filtrar** | rede |
| Frequência | GET | `/lyceum-api-controller/api/frequencia/presencial/lista-frequencia/{ano}/{semestre}/{turma}/{disciplina}` | valores da rota acima | token | `[{DT_FREQUENCIA, BIMESTRE, PERIODO, AULAS_DADAS, CONTEUDO, AULA1..AULA8 ('C'\|'F'\|'')}]`. Também traz `ALUNO` e `NOME_COMPL`: **filtrar** | rede |
| Frequência (EAD) | POST (consulta) | `/lyceum-api-controller/api/frequencia/ead` | corpo `{"cdTela": <texto>, "nmAcao": "DETALHES", "cdShortname": <texto>}` | token | detalhe EAD | JS |
| Frequência (EAD) | GET | `https://apiava.unicesumar.edu.br/disciplina/frequencia_nas_aulas` | – | `Studeo <token>` | não visto | JS |

### Histórico (`.../ambiente/historico`)

| Tela | Método | Rota | Params | Auth | Campos úteis | Conf. |
|------|--------|------|--------|------|--------------|-------|
| Histórico | GET | `/lyceum-api-controller/api/disciplina/historico_academico` | – | token | `[{disciplina, nome, ano, semestre, turma, serie, situacao_hist, sit_detalhe, nota_final, horas_aula, outra_faculdade}]` | rede |
| Histórico | GET | `/lyceum-api-controller/api/disciplina/boletim_detalhe_boletim/{disciplina}/{ano}/{semestre}` | itens do histórico | token | voltou `[]` em todos os testes | rede (vazio) |
| Histórico | GET | `/lyceum-api-controller/api/disciplina/get_boletim_aproveitamento_aluno` | – | token | boolean | rede |

> A tela de Histórico também mostra "DADOS GERAIS" e "DADOS CADASTRAIS" (dados pessoais). O MCP usa só `historico_academico`.

### Horários (`.../ambiente/horario-aula`)

Não existe API JSON. A tela pega uma credencial em `action-rescue/key` (veja a seção de escrita/sensíveis) e envia sozinha um formulário para o portal externo Lyceum "Aluno Online". **Fora do escopo do MCP.**

### Calendário / prazos

Não há uma tela própria de calendário. Os prazos vêm de:
- `plano-estudo/list-next` e `list-before` por disciplina;
- `plano-estudo/disciplinas-usuario` e `aluno/disciplina/afazer` (home);
- `questionario/disciplina/{shortname}` → `dataInicial` e `dataFinal`.

O sino "Notificações de prazo" não fez nenhuma requisição ao abrir: usa os dados já carregados na home.

### Dados pessoais (não usar no MCP)

| Método | Rota | Por quê | Conf. |
|--------|------|---------|-------|
| GET | `/lyceum-api-controller/api/aluno/dados_cadastrais` | endereço, telefone, e-mail, documentos (o site chama sozinho) | rede |
| GET | `/controle-acesso-api-controller/api/usuario/info-login` | dados de login do usuário | rede |
| GET | `/controle-acesso-api-controller/api/usuario-foto/{ra\|login}` | foto, com RA no path | rede |
| GET | `/cpa-api-controller/api/voucher/disciplina/{shortname}/{ra}?tipo=3` | pesquisa CPA, com RA no path | rede |

---

## Rotas de escrita ou sensíveis (NÃO USAR)

Apenas referência. **Nenhuma foi executada manualmente.** As de telemetria são disparadas pelo próprio app ao navegar.

### Telemetria e GETs com efeito colateral

| Método | Rota | O que faz | Conf. |
|--------|------|-----------|-------|
| POST | `/log-acesso-api-controller/api/sessao/` | registra sessão | rede |
| POST | `/log-acesso-api-controller/api/navegador-detalhe/` | registra navegador/IP | rede |
| POST | `/log-acesso-api-controller/api/evento/` | registra cada tela/clique e os downloads | rede |
| POST | `/ambiente-api-controller/api/usuario-log-acesso-disciplina/{shortname}` | registra acesso à disciplina. **Divergência:** a primeira passada viu POST na rede; o complemento registrou GET | rede |
| GET | `/objeto-ensino-api-controller/api/material-estudo/log-material-estudo/{idApostila}` | registra visualização da apostila antes do download | rede |
| GET | `/objeto-ensino-api-controller/api/questao/log-acesso-questao/{idQuestionario}/{idQuestao}` | registra acesso à questão | rede |
| GET | `/objeto-ensino-api-controller/api/questionario/nova-tentativa/{id}` | devolve um número, mas faz parte do fluxo de tentativa; evitar | rede |
| POST | `/ambiente-api-controller/api/disciplina/token-gamification` | token da gamificação | rede |

### Envio de conteúdo e tentativas

| Método | Rota | Função | Conf. |
|--------|------|--------|-------|
| POST/PUT/DELETE | `/forum-api-controller/api/aluno/resposta` · `/resposta/{id}` | criar/editar/excluir resposta em fórum | JS |
| ? | `/forum-api-controller/api/aluno/resposta/topico/{idTopico}/marcada` | marcar resposta | JS |
| ? | `/forum-api-controller/api/resposta-anexo[/{id}]` | anexo de resposta | JS |
| ? | `/forum-api-controller/api/resposta-curtida[/{id}]` | curtir resposta | JS |
| ? | `/forum-api-controller/api/resposta-marcado[/{id}]` | marcar resposta | JS |
| ? | `/objeto-ensino-api-controller/api/questao/resposta[/{id}]` | responder questão | JS |
| POST | `/objeto-ensino-api-controller/api/questionario/nova-tentativa/{id}` | cria uma nova tentativa | JS |
| POST | `/objeto-ensino-api-controller/api/questionario/finaliza/{id}` | finaliza/entrega o questionário | JS |
| GET/POST | `/objeto-ensino-api-controller/api/questionario/questionario-timer/{id}` | cronômetro da tentativa | JS |
| POST | `/central-anexo-api-controller/api-conteudo/upload` · `/upload-audio/arquivo-geral` | upload de arquivos | JS |
| ? | `/atendimento-api-controller/.../atendimento/finaliza` | encerrar atendimento | JS |

### Autenticação e credenciais

| Método | Rota | O que faz | Conf. |
|--------|------|-----------|-------|
| POST | `/auth-api-controller/auth/token/create` | login com usuário e senha: **nunca** automatizar | JS |
| POST | `/auth-api-controller/auth/token/create-ldap` · `/iam-api-controller/auth/token/recreate-ldap` | login LDAP | JS |
| POST | `/auth-api-controller/auth/token/revoke` | logout (revoga os tokens) | JS |
| POST | `/auth-api-controller/auth/token/changeProfile` | troca o perfil e emite novos tokens | JS |
| POST | `/auth-api-controller/auth/token/validateBackdoor` · `.../accessAs` | acesso como outro usuário (administrativo) | JS |
| GET | `/auth-api-controller/api/action-rescue/key` | devolve uma credencial (`cdSenha`) do portal Lyceum (Horários) | JS |
| GET | `https://api-financial.vitru.com.br/...` | financeiro (fora do escopo) | JS |

---

## Estratégia de coleta (para o MCP)

1. **Usar a API JSON, não scraping de HTML.** O front é uma SPA: o HTML não traz os dados, e tudo o que aparece na tela vem das rotas acima. O MCP chama essas rotas diretamente com `httpx`.
2. **Token:**
   - O login é sempre manual, no navegador. O usuário copia o `access-token` e o `refresh-token` do localStorage (DevTools → Application → Local Storage, **sem as aspas**) para o `.env` (`STUDEO_TOKEN`, `STUDEO_REFRESH_TOKEN`).
   - Mandar o token **puro** no `Authorization`, sem `Bearer`.
3. **Renovação:**
   - Renovar quando faltarem menos de 10 min para o `exp` do access, ou ao receber um 401. Usar `POST auth/token/renew` sem `Authorization`, **uma vez**.
   - Salvar os **dois** tokens novos, porque o refresh muda a cada renovação. Se falhar de novo, parar e pedir um novo login manual.
   - O refresh vale 6 h; depois disso só um novo login resolve.
   - Usar um lock na renovação, para que duas tools não troquem o refresh ao mesmo tempo e invalidem uma à outra.
4. **Headers mínimos:** `Authorization` e `Accept: application/json`, mais `Content-Type: application/json;charset=utf-8` nos POSTs de consulta. Testar fora do navegador se a API exige `Origin`/`Referer`.
5. **Allowlist:**
   - Liberar só as rotas GET de leitura deste documento e os POSTs de consulta `questionario/status/` e `questionario/afazer/`.
   - Bloquear tudo da seção de escrita/sensíveis, inclusive os GETs com efeito colateral (`log-acesso-questao`, `log-material-estudo`, `nova-tentativa`, `action-rescue/key`).
6. **Coleta sob demanda, sem varredura:**
   - Ponto de entrada: `aluno/disciplina`, que dá os `cdShortname`.
   - As outras rotas só são chamadas quando uma tool pede aquela disciplina.
   - `questionario/status/` em lote, não uma chamada por questionário.
   - Paginação via `page`/`offset`, só até onde a tool precisar.
7. **Ritmo e cache:**
   - No máximo 1–2 requisições por segundo, em sequência, com backoff exponencial em `429`/`5xx`.
   - TTL sugerido: disciplinas, materiais e histórico 1–24 h; enunciados de atividades encerradas 24 h; plano de ensino 7 dias; boletim 1 h; frequência 30 min; fóruns/avisos 15 min.
8. **Privacidade:**
   - Remover das saídas os campos pessoais (`ALUNO`, `NOME_COMPL`, `EMAIL_COORD`, `NUM_COORD`, e-mails de docentes, `sub`/`dat.eml` do JWT, RA).
   - Nunca registrar tokens em log.
   - Cada pessoa usa os próprios tokens, em config local; nunca embutir tokens no pacote do MCP.
9. **Downloads:**
   - Apostila: sem auth.
   - Arquivos gerais e anexos de questionário: com token.
   - Salvar numa pasta local ignorada pelo git, verificando o `Content-Type`.

### Tools sugeridas (ordem de implementação)

1. `listar_disciplinas`: `aluno/disciplina` (ou `active` / `matriculados`).
2. `listar_atividades(shortname)`: `questionario/disciplina/{shortname}` mais `questionario/status/` em lote.
3. `ver_enunciado(shortname, idQuestionario)`: `questionario/{id}` mais `questao/shortname/{shortname}/questionario/{id}`, com HTML convertido para Markdown. Só para leitura e estudo, nunca para gerar a resposta.
4. `pendencias`: `aluno/disciplina/afazer`; `questionario/afazer/` depois de validado.
5. `notas`: boletim presencial e sinérgica.
6. `frequencia(cdCurso)` e `frequencia_detalhe(ano, semestre, turma, disciplina)`.
7. `historico`: `historico_academico`, filtrando os campos.
8. `materiais(shortname)`, `plano_ensino(shortname)` e `baixar_arquivo(hash, tipo)`.
9. `forum(shortname)`, `avisos(shortname)` e `topico(idTopico)`.

### Implementação v1 (`server.py` + `studeo_client.py`)

Usa só rotas `rede`. Não usa `auth/token/renew` (só visto no JS): em 401 a tool devolve "token expirado, cole um novo no .env", e o token é relido do `.env` a cada requisição.

| Tool | Rotas |
|------|-------|
| `listar_disciplinas(incluir_historico)` | `aluno/disciplina/matriculados` (ou `aluno/disciplina`) |
| `conteudo_disciplina(shortname)` | `disciplina/shortname`, `acompanhamento-geral`, `arquivo/aula-conceitual`, `plano-estudo/list-next/{sn}/10/0` |
| `listar_materiais(shortname)` | `material-estudo`, `arquivo/disciplina` |
| `baixar_material(shortname, id)` | `download/apostila/{hash}.pdf` (sem auth) ou `download/arquivo-geral/{hash}.{ext}` → CDN; salva em `~/studeo/materiais/<disciplina>/` |
| `atividades_e_prazos(shortname?, incluir_encerradas)` | `questionario/disciplina/{sn}` + `questionario/status/` em lote (sem enunciados) |
| `notas(codigo_disciplina_sinergica?)` | `boletim_detalhe_boletim_presencial/{cdCurso}` (+ `..._sinergica/{cd}`) |
| `frequencia(disciplina?)` | `frequencia/presencial/informacoes-curso/{cdCurso}` (+ `lista-frequencia/...`) |
| `historico()` | `historico_academico` |
| `avisos(shortname, pagina)` | `aluno/topico/disciplina/{sn}?categorias=MURAL_AVISO` |
| `ler_forum(shortname, id_topico?, pagina)` | `aluno/topico/disciplina/{sn}?categorias=FORUM`, `aluno/topico/{id}`, `resposta/topico/{id}/participacao`, `resposta/topico/{id}/shortname/{sn}` |

`{cdCurso}` vem de `disciplina/shortname/{primeira matriculada}`. Ritmo: 1 requisição por vez, ≥ 1 s entre elas, 1 retry com backoff em 429/5xx. Cache em memória por categoria (disciplinas/materiais 6 h, atividades 10 min, status 5 min, boletim 1 h, frequência 30 min, histórico 24 h, fórum/avisos 15 min).

## Pendências

- Resposta real de `POST questionario/afazer/`: a primeira passada viu a rota na rede, mas o corpo e os campos extras só no JS.
- Testar `auth/token/renew` fora do navegador (rota e corpo vistos só no JS).
- Download de apostila (`material-estudo` veio vazio nas disciplinas testadas; a rota não foi exercitada pelo MCP).
- Formato real dos tópicos/respostas de fórum e avisos (listas vazias nas disciplinas testadas; o MCP filtra por allowlist de campos).
- Valores literais de `tipo` e `situacao.codigo` do questionário.
- Campos de `boletim_detalhe_boletim` (sempre voltou vazio).
- Frequência EAD (`frequencia/ead`, `apiava`): só vista no JS; a conta é presencial.
- Método de `usuario-log-acesso-disciplina` (POST na primeira passada, GET no complemento). Não afeta o MCP, que não usa essa rota.
- Player de vídeo ("Assistir").
- Financeiro: fora do escopo.
