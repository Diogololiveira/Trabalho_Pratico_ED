# Parte 3 — esquema estrela

ETL da Parte 3 em Apache Hop: CSVs da UFS, PostgreSQL e MongoDB → staging → esquema estrela no PostgreSQL (RDS), sem alterar as tabelas dos CRUDs.

## Modelo

`sql/01_schema.sql` cria o schema `dw` e as tabelas caso ainda não existam (não destrutivo). `sql/02_carga_dw.sql` recarrega dimensões e fatos a partir da staging. Os dois são os últimos passos do workflow (**Criar esquema DW** e **Carregar DW**).

O fato junta as duas origens: **CRUD** (PostgreSQL + MongoDB) e **CSV** da UFS.

| Tabela | Chave natural | Conteúdo |
|---|---|---|
| `dim_departamento` | `sigla` | Unidades da UFS + departamentos dos CRUDs. Os códigos do CRUD (`DCOMP`, `DMA`…) são a `sigla` da UFS, então viram a mesma linha. |
| `dim_disciplina` | `codigo` + `nome_norm` | Componentes da UFS + disciplinas dos CRUDs. Código sozinho não é único na UFS; CRUD e CSV só se juntam quando código e nome normalizado coincidem. |
| `dim_professor` | `origem` + `id_origem` | CRUD por matrícula; CSV por nome normalizado (SIAPE vem mascarado). `cadastrado = false` para nomes citados em turmas mas ausentes do CSV de docentes. |
| `dim_semestre` | `ano` + `periodo` | Inclui os períodos especiais 0, 3 e 4 dos CSVs. |
| `fato_turma` | `origem` + `id_origem` | Uma linha por turma. Colunas `origem` (`crud`/`csv`) e `fonte` (`postgres`/`mongodb`/`csv`). |
| `fato_turma_professor` | `turma_key` + `professor_key` | Ponte N:N, sem repetir as métricas. |

Métricas por origem:

- **CRUD:** matriculados, média, aprovados e reprovados (nota ≥ 5 aprova). Turmas sem nota têm média/aprovados/reprovados `NULL`.
- **CSV:** matriculados e capacidade. A UFS não publica notas, então média/aprovados/reprovados são sempre `NULL`.

Regras de integração:

- PostgreSQL e MongoDB têm IDs de turma diferentes; a correspondência é disciplina + número + ano + período. Quando a turma está nos dois, vale o PostgreSQL; o MongoDB contribui com as turmas que só existem nele.
- Nomes são comparados por `dw.norm()`: maiúsculas, sem acento, espaços simples.
- `id_origem` das turmas CSV é o `md5` da linha, pois a UFS não publica ID de turma. As turmas do CRUD (2017 e 2019) e dos CSVs (2020–2026) não se sobrepõem no tempo.

A carga é um único bloco `DO`: recarrega tudo (`TRUNCATE … RESTART IDENTITY`) e, se qualquer passo ou validação falhar, nada é gravado e o `dw` mantém a carga anterior. Rodar de novo dá o mesmo resultado. Validações que abortam a carga:

- linhas CSV na staging ≠ turmas CSV no fato;
- turmas do CRUD sem disciplina ou semestre correspondente;
- soma de matriculados do CSV diferente entre staging e fato;
- professor do CRUD em `leciona` sem cadastro;
- turma CSV com docentes que ficou sem nenhum professor na ponte.

### Carga no RDS (02/12/2026)

O workflow completo gravou o `dw` no RDS, com todas as validações aprovadas:

| Tabela | Linhas |
|---|---:|
| `fato_turma` | 81.278 (81.253 CSV + 25 CRUD) |
| `fato_turma_professor` | 104.225 |
| `dim_departamento` | 233 (5 em CSV e CRUD, 1 só no CRUD: `DCOM2`) |
| `dim_disciplina` | 20.154 (16 em CSV e CRUD, 3 só no CRUD) |
| `dim_professor` | 3.565 (14 CRUD, 1.810 docentes UFS, 1.741 sem cadastro) |
| `dim_semestre` | 36 |

Nesta carga o MongoDB tinha as mesmas 25 turmas e 14 professores do PostgreSQL (na execução de 01/12 tinha 27 e 15), então todas as turmas do CRUD vieram com `fonte = 'postgres'`. Se o MongoDB voltar a ter turmas que não existem no PostgreSQL, elas entram com `fonte = 'mongodb'`.

Sem departamento: 61 turmas CSV (componentes com código `CAA`/`UFS`) e 1 turma do CRUD.

### Consultas analíticas (resultados da carga de 02/12/2026)

**Turmas e matriculados por ano (CSV).** A oferta cresceu 15% de 2020 a 2026 (11.217 → 12.895 turmas), com ocupação média estável em torno de 70%. Em 2024 a ocupação caiu para 67,6%, ano em que as turmas aumentaram mais que os matriculados.

```sql
SELECT s.ano, count(*) turmas, sum(f.matriculados) matriculados,
       round(avg(f.matriculados::numeric / nullif(f.capacidade, 0)) * 100, 1) ocupacao_pct
FROM dw.fato_turma f JOIN dw.dim_semestre s USING (semestre_key)
WHERE f.origem = 'csv' GROUP BY s.ano ORDER BY s.ano;
```

| Ano | Turmas | Matriculados | Ocupação |
|---:|---:|---:|---:|
| 2020 | 11.217 | 213.885 | 71,8% |
| 2021 | 11.406 | 213.372 | 71,9% |
| 2022 | 10.673 | 202.433 | 70,6% |
| 2023 | 10.829 | 213.520 | 70,4% |
| 2024 | 11.955 | 223.078 | 67,6% |
| 2025 | 12.278 | 230.981 | 70,9% |
| 2026 | 12.895 | 223.274 | 70,8% |

**Departamentos com mais matriculados (CSV, 2020–2026).**

```sql
SELECT d.sigla, d.nome, count(*) turmas, sum(f.matriculados) matriculados
FROM dw.fato_turma f JOIN dw.dim_departamento d USING (departamento_key)
WHERE f.origem = 'csv' GROUP BY 1, 2 ORDER BY 4 DESC LIMIT 5;
```

| Sigla | Departamento | Turmas | Matriculados |
|---|---|---:|---:|
| DMA | Matemática | 3.103 | 90.463 |
| DLEV | Letras Vernáculas | 3.408 | 66.853 |
| DCOMP | Computação | 1.174 | 48.413 |
| DED | Educação | 1.696 | 47.117 |
| DLES | Letras Estrangeiras | 3.826 | 46.325 |

**Média e aprovação por professor (CRUD).** Só o CRUD tem notas: 25 turmas, 16 com nota, 45 aprovações e 12 reprovações (taxa de 78,9%). A matrícula entra no agrupamento porque há dois professores chamados "Prof A".

```sql
SELECT p.nome, p.id_origem matricula, count(*) turmas, round(avg(f.media_notas), 2) media,
       sum(f.aprovados) aprovados, sum(f.reprovados) reprovados
FROM dw.fato_turma f
JOIN dw.fato_turma_professor tp USING (turma_key)
JOIN dw.dim_professor p USING (professor_key)
WHERE f.origem = 'crud' GROUP BY 1, 2 ORDER BY media DESC NULLS LAST;
```

| Professor | Matrícula | Turmas | Média | Aprovados | Reprovados |
|---|---|---:|---:|---:|---:|
| Prof B | P200 | 2 | 8,70 | 1 | 0 |
| Prof A | P100 | 3 | 8,19 | 11 | 2 |
| Prof C | P300 | 3 | 7,94 | 8 | 1 |
| Prof E | P500 | 2 | 7,47 | 5 | 1 |
| Prof K | P1200 | 1 | 7,13 | 4 | 0 |
| Prof F | P600 | 1 | 6,75 | 2 | 0 |
| Prof A | P900 | 1 | 6,33 | 2 | 1 |
| Prof D | P400 | 3 | — | — | — |

**Disciplinas que aparecem nas duas origens.** É onde a integração aparece: Cálculo I tem 1 turma no CRUD e 242 nos CSVs da UFS; Cálculo II, 2 e 153; Programação Imperativa, 1 e 21.

```sql
SELECT d.codigo, d.nome,
       count(*) FILTER (WHERE f.origem = 'crud') crud,
       count(*) FILTER (WHERE f.origem = 'csv') csv
FROM dw.fato_turma f JOIN dw.dim_disciplina d USING (disciplina_key)
WHERE d.origem = 'csv+crud' GROUP BY 1, 2 ORDER BY 1;
```

## Estado da implementação

Os CSVs estão em `csvs/` e são montados pelo Docker como `/files/csvs` (somente leitura). Os cabeçalhos foram inspecionados. Há 232 unidades, 20.125 componentes, 1.810 registros de docentes e 81.253 linhas de turmas distribuídas pelos sete arquivos de 2020 a 2026:

| Ano | Turmas |
|---:|---:|
| 2020 | 11.217 |
| 2021 | 11.406 |
| 2022 | 10.673 |
| 2023 | 10.829 |
| 2024 | 11.955 |
| 2025 | 12.278 |
| 2026 | 12.895 |

Foi implementado o pipeline Apache Hop `pipelines/00_csv_landing.hpl` e o workflow `workflows/etl_universidade.hwf`. O workflow cria tabelas de staging e importa os quatro CSVs (os sete arquivos anuais de turmas são lidos em paralelo lógico para a mesma tabela). O pipeline preserva os valores CSV como texto na staging, sem conversões implícitas; as tabelas de staging são truncadas antes da reimportação.

Também foram criados `pipelines/01_postgres_landing.hpl` (Table Input, consultas somente leitura) e `pipelines/02_mongodb_landing.hpl` (projeções/agregações MongoDB). A staging Mongo não copia CPF nem matrículas individuais de estudantes; as métricas de turma são agregadas na origem. O workflow principal chama os três pipelines de landing e depois carrega o esquema estrela (ver **Modelo**).

### Staging na última execução (02/12/2026, RDS us-east-1)

| Origem | Tabela | Linhas |
|---|---|---:|
| CSV | `stg_turmas` | 81.253 |
| CSV | `stg_componentes` | 20.125 |
| CSV | `stg_docentes` | 1.810 |
| CSV | `stg_unidades` | 232 |
| PostgreSQL | `stg_pg_departamentos` / `disciplinas` / `professores` | 6 / 19 / 14 |
| PostgreSQL | `stg_pg_turmas` / `leciona` / `metricas` / `semestres` | 25 / 16 / 20 / 2 |
| MongoDB | `stg_mongo_departamento` / `disciplina` / `professor` | 6 / 19 / 14 |
| MongoDB | `stg_mongo_turma` / `semestre` | 25 / 2 |

Total: 103.588 linhas em 16 tabelas.

Para conferir (a partir da raiz do repositório, sem instalar cliente):

```bash
docker run --rm -it --env-file .env postgres:16 sh -c \
  'PGPASSWORD="$DB_PASSWORD" PGSSLMODE=require psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME"'
```

Dentro do psql: `\dt stg.*`, `\dt dw.*` e `SELECT count(*) FROM dw.fato_turma;`.

As correspondências exigem cuidado: SIAPE no CSV de docentes aparece mascarado e repetido, a lista `docentes` das turmas contém nomes separados por vírgula, e dois códigos de departamento dos componentes (`CAA`, `UFS`) não correspondem diretamente à `sigla` do CSV de unidades. Não usar SIAPE mascarado como chave nem presumir correspondência automática entre nomes/siglas e IDs de PostgreSQL/MongoDB.

## Execução em Docker

A imagem oficial `apache/hop:2.20.0` (Java 21 incluído) evita instalar Hop/Java no host. O Dockerfile adiciona o plugin MongoDB ao build; o entrypoint traduz as variáveis do `.env` em configuração Hop temporária, sem imprimir segredos. O Compose lê opcionalmente `../.env`. `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` e `DB_PASSWORD` são a origem PostgreSQL; `MONGO_URI` e `MONGO_DB` são a origem MongoDB. `etl-hop/environment.example.env` lista os nomes esperados sem credenciais. A URI MongoDB deve ser `mongodb://` single-host com SCRAM-SHA-256 (o metadata do Hop fixa esses enums); `mongodb+srv` e multi-host não são suportados. A staging é truncada no início de cada execução.

O destino é o mesmo PostgreSQL da origem (`DB_*`): a conexão Hop `DW_Warehouse` usa essas variáveis e grava apenas nos schemas `stg` e `dw`, sem tocar nas tabelas do CRUD. Os CSVs são lidos de `../csvs`, montado em `/files/csvs`.

```bash
cd etl-hop
docker compose build
docker compose run --rm hop
```

Esse comando roda `etl_universidade.hwf`: cria staging, lê os CSVs, extrai consultas somente leitura do PostgreSQL, projeta/agrega documentos MongoDB e carrega o esquema estrela `dw`. A imagem é fixada em `2.20.0`; o driver PostgreSQL e plugin MongoDB são preparados no build. Para abrir o GUI, importe o projeto no Apache Hop. Não há porta de servidor publicada.

O workflow requer `DB_*` e `MONGO_*`; se algum faltar, o container para antes de iniciar o Hop e lista os nomes ausentes.

### Interface gráfica (Hop Web)

```bash
cd etl-hop
docker compose up hop-web
```

Abra **http://localhost:8080/ui?project=universidade**. O Hop Web guarda o projeto na URL; abrindo só `/ui` (ou um link antigo com `project=default`) ele entra no projeto `default`, onde a conexão `DW_Warehouse` não existe e os passos SQL aparecem com aviso.

O entrypoint registra o projeto `universidade` e o ambiente `etl` e também grava as mesmas variáveis do `../.env` na configuração global do Hop dentro do container, porque a sessão da interface não ativa o ambiente sozinha. Assim dá para abrir os workflows, testar as conexões (perspectiva **Metadata**, botão **Test**) e rodar pela interface. As credenciais ficam só dentro do container, nunca no repositório.

A imagem (`Dockerfile.web`) é a `apache/hop-web:2.20.0` oficial mais `python3`; o plugin MongoDB e o driver PostgreSQL já vêm nela. O serviço fica no perfil `web`, então `docker compose run --rm hop` continua rodando só o ETL. A pasta do projeto é montada com escrita: o que for salvo na interface altera os arquivos `.hwf`/`.hpl` do repositório.

Validado em 02/12/2026: workflow e pipelines abrem sem erros, e `MongoDB_Source`, `DW_Warehouse` e `Postgres_Source` passam no **Test**.

### Teste local isolado — somente turmas de 2026

Este teste usa `compose.local.yaml`, um PostgreSQL local em volume Docker, não importa o `.env` e não acessa as fontes nem o RDS:

```bash
docker compose -f compose.local.yaml up -d dw-local
docker compose -f compose.local.yaml run --rm hop
```

O workflow local carrega as três tabelas de referência CSV e somente o arquivo de turmas de 2026, e depois o `dw` (só com turmas CSV, pois a staging dos CRUDs fica vazia). Resultado testado: 12.895 turmas no fato e 16.142 linhas na ponte, iguais em duas execuções seguidas. Para conferir as contagens:

```bash
docker compose -f compose.local.yaml exec -T dw-local psql -U etl_local -d universidade_dw_test \\
  -c "SELECT 'unidades' tabela,count(*) FROM stg.stg_unidades UNION ALL SELECT 'componentes',count(*) FROM stg.stg_componentes UNION ALL SELECT 'docentes',count(*) FROM stg.stg_docentes UNION ALL SELECT 'turmas_2026',count(*) FROM stg.stg_turmas;"
```

O volume `etl-hop_etl-hop-test-db` persiste os dados do teste; remova-o somente se quiser apagar esse destino local: `docker compose -f compose.local.yaml down -v`.

## Próximos passos

> **Atenção:** em 02/12/2026 o projeto foi adaptado ao enunciado (database `universidade_dw`, usuário `etl_hop`, só turmas de graduação, dimensões e fatos por pipelines Hop). As seções acima ainda descrevem a versão anterior e serão atualizadas depois da primeira carga da nova versão no RDS.

Ordem (detalhes em `CHECKLIST.md`, seção "Pendente — essencial"):

1. Adicionar `DW_DB_NAME`, `ETL_DB_USER` e `ETL_DB_PASSWORD` ao `../.env` (modelo em `environment.example.env`).
2. `./scripts/setup_rds.sh` para criar o database e o usuário no RDS.
3. `docker compose up -d --force-recreate hop-web` e `docker compose run --rm hop`; conferir que **Validar DW** passa.
4. Atualizar README, checklist e roteiro com os números reais.
5. Versionar no git.
