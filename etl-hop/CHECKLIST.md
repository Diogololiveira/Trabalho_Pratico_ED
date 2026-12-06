# Checklist — Parte 3 (esquema estrela)

Situação em 02/12/2026: o projeto foi conferido contra o enunciado da Parte 3 e adaptado (database próprio `universidade_dw`, usuário `etl_hop`, só turmas de graduação, dimensões e fatos povoados por pipelines Hop). O código está pronto, mas **a nova versão ainda não rodou no RDS**. Veja "Pendente — essencial".

Histórico: em 01–02/12 a versão anterior (esquema estrela dentro do database do CRUD, carga por um único script SQL, todas as turmas) rodou no RDS com 81.278 turmas no fato. Esses números ficaram desatualizados.

## Concluído
- [x] Modelar dimensões básicas, fato de turma e ponte N:N com professor (`sql/01_schema.sql`).
- [x] Criar execução Docker do Apache Hop 2.20 com plugin MongoDB e mapeamento de variáveis do `.env` sem logs de segredo.
- [x] Destino usa o mesmo PostgreSQL da origem (`DB_*`, Amazon RDS us-east-1), gravando só nos schemas `stg`/`dw`; não existem mais variáveis `DW_DB_*`.
- [x] Entrypoint falha cedo, com a lista de nomes, se faltar `DB_*` ou `MONGO_URI` (sem imprimir valores).
- [x] Pipeline de CSVs da UFS (`00_csv_landing.hpl`) lendo `../csvs`, montado em `/files/csvs`.
- [x] Pipeline PostgreSQL (`01_postgres_landing.hpl`) com 7 consultas somente leitura; métricas agregadas na origem, sem matrícula de estudante.
- [x] Pipeline MongoDB (`02_mongodb_landing.hpl`) com 5 agregações; conexão corrigida (tipo `STANDARD` e mecanismo `SCRAM_SHA_256` fixos no metadata, pois são enums no Hop).
- [x] Staging truncada no início de cada execução (reexecução não duplica a `stg`).
- [x] Executar o workflow completo contra as fontes reais e conferir as contagens no RDS (ver tabela no README).
- [x] Teste local isolado com turmas de 2026 (`compose.local.yaml`).
- [x] Testes unitários do gerador de ambiente Hop (7 testes: parser da URI Mongo e variáveis obrigatórias).
- [x] Validar a agregação Mongo de métricas com documentos sintéticos (matriculados, média, aprovados, reprovados e notas nulas).
- [x] Origem das turmas do fato: **CRUD e CSV**, com colunas `origem` e `fonte` (decidido em 01/12/2026).
- [x] Modelo revisado em `sql/01_schema.sql`: chaves naturais por origem, `dw.norm()` para comparar nomes, capacidade e campus no fato.
- [x] `sql/02_carga_dw.sql`: dimensões, fato e ponte em um bloco `DO` atômico, recarga completa (idempotente).
- [x] Regras de correspondência explícitas: departamento por sigla, disciplina por código + nome normalizado, turma CRUD por disciplina/número/ano/período com prioridade do PostgreSQL, professor CSV por nome.
- [x] Passos **Criar esquema DW** e **Carregar DW** nos dois workflows.
- [x] Validações que abortam a carga: contagens de turmas por origem, soma de matriculados, professores do CRUD sem cadastro, turmas CSV sem professor na ponte.
- [x] Testar a carga no RDS dentro de transação desfeita (81.280 turmas, 104.227 vínculos professor-turma).
- [x] Teste local: workflow 2026 completo com `dw`, e reexecução da carga com as mesmas contagens e chaves.
- [x] Workflow completo rodado no RDS em 02/12/2026; contagens do `dw` registradas no README.
- [x] Consultas analíticas com resultados no README (por ano, por departamento, por professor, disciplinas nas duas origens) e gráfico no roteiro de apresentação.
- [x] Hop Web no compose (`docker compose up hop-web`, URL `?project=universidade`), com conexões testadas pela interface.
- [x] Conferência com o enunciado da Parte 3 (02/12/2026). Ajustes feitos:
  - [x] Database próprio do esquema estrela (`universidade_dw`) e usuário das rotinas de integração (`etl_hop`): `sql/00_setup_rds.sql` + `scripts/setup_rds.sh`. `etl_hop` só lê o CRUD e escreve só em `universidade_dw`.
  - [x] Conexões `DW_Warehouse` e `Postgres_Source` usam `ETL_DB_USER`/`ETL_DB_PASSWORD`; `DW_DB_NAME` aponta para o database do esquema estrela.
  - [x] Só turmas de graduação: componente de nível `G` com mesmo código e nome (73.348 das 81.253 turmas dos CSVs).
  - [x] Coluna `cr_total` em `dim_disciplina`, como no enunciado.
  - [x] Dimensões e fatos povoados por 6 pipelines Hop (`03_dim_departamento` a `08_fato_turma_professor`), gerados por `scripts/generate_dw.py`; regras de integração em views (`sql/02_preparar_dw.sql`); validação em `sql/03_validar_dw.sql`.
  - [x] Workflow `carga_dw.hwf` (só a parte do esquema estrela), além de `etl_universidade.hwf` e `etl_2026_local.hwf`.
  - [x] Linhas repetidas de `CREATE TABLE stg.stg_turmas` removidas de `sql/00_landing.sql` e do gerador.
- [x] Teste local parcial (02/12/2026): setup do RDS simulado (idempotente; `etl_hop` lê o CRUD, não consegue escrever nele, cria schemas no DW) e as 4 dimensões carregadas como `etl_hop` a partir da staging real (233 departamentos, 29 semestres, 13.005 disciplinas, 3.228 professores). O teste foi interrompido durante `Fato turma`; fato, ponte e validação não foram confirmados.

## Riscos encontrados ao confrontar os dados
- `codigo` de componente não é chave única no CSV: 519 códigos se repetem e 518 grupos repetidos têm nomes diferentes; não deduplicar disciplina por código isolado.
- 1.741 dos 3.530 nomes citados em `turmas.docentes` (2020–2026) não aparecem no CSV de docentes, que só lista o quadro atual. Entram em `dim_professor` com `cadastrado = false`; nenhuma ligação por aproximação.
- SIAPE no CSV de docentes vem mascarado e repetido; não usar como chave.
- Há turmas com mesma disciplina/turma/ano/período em mais de uma linha (campi/locais/docentes diferentes). Resolvido: cada linha do CSV é uma turma, identificada pelo `md5` da linha.
- Códigos de departamento `CAA` e `UFS` dos componentes não correspondem à `sigla` do CSV de unidades.
- PostgreSQL e MongoDB podem divergir (em 01/12 eram 14 × 15 professores e 25 × 27 turmas; em 02/12 estavam iguais). Regra adotada: vale o PostgreSQL; o MongoDB completa o que só existe nele.
- Algumas disciplinas do CRUD têm o mesmo código de um componente da UFS com outro nome (ex.: `COMP0222` Inteligência Artificial × Laboratório de Circuitos Digitais II). Ficam como linhas separadas em `dim_disciplina`.
- 61 turmas CSV (componentes com códigos `CAA`/`UFS`) e 1 turma do CRUD ficam sem departamento (`departamento_key` nulo).

## Pendente — essencial
- [x] RDS próprio para o DW criado e `.env` com `DW_DB_HOST`, `DW_DB_PORT`, `DW_DB_NAME`, `ETL_DB_USER`, `ETL_DB_PASSWORD` (05/12/2026). Conexão `DW_Warehouse` e `setup_rds.sh` adaptados a dois servidores.
- [ ] Liberar acesso ao RDS do DW (05/12: o endpoint resolve para IP privado da VPC, então a conexão falha de fora da AWS): **Modify → Public access: Publicly accessible**, e no security group uma regra de entrada PostgreSQL 5432 do seu IP.
- [ ] Rodar `./scripts/setup_rds.sh`: cria `etl_hop` no RDS do CRUD (só leitura) e no RDS do DW (com o database `universidade_dw`). Se o master do DW for diferente, definir `DW_DB_USER`/`DW_DB_PASSWORD` no `.env`.
- [ ] Reiniciar o Hop Web para pegar as novas variáveis: `docker compose up -d --force-recreate hop-web`.
- [ ] Rodar o workflow completo no RDS (`docker compose run --rm hop` ou ▶ em `etl_universidade` no Hop Web) e confirmar que **Validar DW** passa. É a primeira execução completa da nova versão: fato, ponte e validação ainda não foram confirmados.
- [ ] Atualizar README, este checklist e o roteiro de apresentação com a nova arquitetura e os números reais da carga (o fato CSV deve ficar perto de 73 mil turmas; as consultas analíticas mudam).
- [ ] Versionar no git `etl-hop/` e `csvs/`, incluindo os arquivos novos (`scripts/generate_dw.py`, `scripts/setup_rds.sh`, pipelines `03`–`08`, `sql/00_setup_rds.sql`, `sql/02_preparar_dw.sql`, `sql/03_validar_dw.sql`, `workflows/carga_dw.hwf`) e a remoção de `sql/02_carga_dw.sql`.

## Opcional
- [ ] Apagar os schemas antigos `stg` e `dw` do database `postgres` (versão anterior; não são mais usados). Irreversível.
