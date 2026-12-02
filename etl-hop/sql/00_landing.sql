CREATE SCHEMA IF NOT EXISTS stg;
CREATE TABLE IF NOT EXISTS stg.stg_unidades ("id_unidade" text, "nome" text, "sigla" text, "sigla_academica" text, "id_unidade_responsavel" text, "unidade_responsavel" text, "id_unidade_gestora" text, "unidade_gestora" text, "id_gestora_academica" text, "unidade_gestora_academica" text, "tipo_organizacional" text, "tipo_academica" text);
CREATE TABLE IF NOT EXISTS stg.stg_componentes ("id_componente" text, "nivel" text, "tipo_componente" text, "codigo" text, "nome" text, "departamento" text, "codigo_antigo" text, "ch_total" text, "cr_total" text, "ch_aula" text, "ch_laboratorio" text, "ch_estagio" text, "ch_dedicada_docente" text, "ch_ead" text, "equivalencia" text, "pre_requisito" text, "co_requisito" text, "ementa" text, "bibliografia" text, "curso" text, "ativo" text, "num_unidades" text, "tem_orientador" text, "aceita_subturma" text, "permite_horario_flexivel" text, "permite_horario_docente_flexivel" text, "conteudo_variavel" text, "eminentemente_pratica" text);
CREATE TABLE IF NOT EXISTS stg.stg_docentes ("siape" text, "nome" text, "tipo_jornada_trabalho" text, "formacao" text, "vinculo" text, "categoria" text, "classe_funcional" text, "lotacao" text, "data_admissao" text);
CREATE TABLE IF NOT EXISTS stg.stg_turmas ("componente_curricular" text, "codigo_componente" text, "codigo_turma" text, "campus_turma" text, "local" text, "ano" text, "periodo" text, "data_inicio" text, "data_fim" text, "docentes" text, "descricao_horario" text, "total_solicitacoes" text, "capacidade_aluno" text, "matriculados" text, "tipo" text, "data_consolidacao" text, "situacao_turma" text, "modalidade_educacao" text);
CREATE TABLE IF NOT EXISTS stg.stg_pg_departamentos (codigo text, nome text);
CREATE TABLE IF NOT EXISTS stg.stg_pg_professores (matricula text, nome text, jornada text, formacao text, departamento text);
CREATE TABLE IF NOT EXISTS stg.stg_pg_disciplinas (codigo text, nome text, departamento text, creditos text);
CREATE TABLE IF NOT EXISTS stg.stg_pg_semestres (ano text, periodo text);
CREATE TABLE IF NOT EXISTS stg.stg_pg_turmas (id_turma text, codigo_disciplina text, numero text, ano text, periodo text);
CREATE TABLE IF NOT EXISTS stg.stg_pg_leciona (id_turma text, matricula_professor text);
CREATE TABLE IF NOT EXISTS stg.stg_pg_metricas (id_turma text, matriculados text, media_notas text, aprovados text, reprovados text);
CREATE TABLE IF NOT EXISTS stg.stg_mongo_departamento (documento text);
CREATE TABLE IF NOT EXISTS stg.stg_mongo_professor (documento text);
CREATE TABLE IF NOT EXISTS stg.stg_mongo_disciplina (documento text);
CREATE TABLE IF NOT EXISTS stg.stg_mongo_semestre (documento text);
CREATE TABLE IF NOT EXISTS stg.stg_mongo_turma (documento text);

-- Staging é recarregada a cada execução (idempotente).
TRUNCATE TABLE stg.stg_unidades, stg.stg_componentes, stg.stg_docentes, stg.stg_turmas, stg.stg_pg_departamentos, stg.stg_pg_professores, stg.stg_pg_disciplinas, stg.stg_pg_semestres, stg.stg_pg_turmas, stg.stg_pg_leciona, stg.stg_pg_metricas, stg.stg_mongo_departamento, stg.stg_mongo_professor, stg.stg_mongo_disciplina, stg.stg_mongo_semestre, stg.stg_mongo_turma;
