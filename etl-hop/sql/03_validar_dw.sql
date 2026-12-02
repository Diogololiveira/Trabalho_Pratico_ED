-- Validação da carga do esquema estrela. Qualquer divergência faz o passo falhar e o workflow
-- termina com erro (o log do Hop mostra a mensagem).
DO $validacao$
DECLARE
    esperado bigint;
    carregado bigint;
BEGIN
    SELECT count(*) INTO esperado FROM stg.v_csv_turma;
    SELECT count(*) INTO carregado FROM dw.fato_turma WHERE origem = 'csv';
    IF esperado <> carregado THEN
        RAISE EXCEPTION 'fato_turma csv: % turmas de graduação na staging, % carregadas', esperado, carregado;
    END IF;

    SELECT count(*) INTO esperado FROM stg.v_crud_turma;
    SELECT count(*) INTO carregado FROM dw.fato_turma WHERE origem = 'crud';
    IF esperado <> carregado THEN
        RAISE EXCEPTION 'fato_turma crud: % turmas nas fontes, % carregadas (disciplina ou semestre sem correspondência)', esperado, carregado;
    END IF;

    SELECT coalesce(sum(matriculados), 0) INTO esperado FROM stg.v_csv_turma;
    SELECT coalesce(sum(matriculados), 0) INTO carregado FROM dw.fato_turma WHERE origem = 'csv';
    IF esperado <> carregado THEN
        RAISE EXCEPTION 'matriculados csv: % na staging, % no fato', esperado, carregado;
    END IF;

    SELECT count(*) INTO carregado FROM stg.v_crud_turma t, unnest(t.profs) m
    WHERE NOT EXISTS (SELECT 1 FROM dw.dim_professor p WHERE p.origem = 'crud' AND p.id_origem = m);
    IF carregado > 0 THEN
        RAISE EXCEPTION 'leciona: % professores do CRUD sem cadastro', carregado;
    END IF;

    SELECT count(*) INTO carregado FROM stg.v_csv_turma t
    JOIN dw.fato_turma f ON f.origem = 'csv' AND f.id_origem = t.id_origem
    WHERE dw.norm(t.docentes) IS NOT NULL
      AND NOT EXISTS (SELECT 1 FROM dw.fato_turma_professor tp WHERE tp.turma_key = f.turma_key);
    IF carregado > 0 THEN
        RAISE EXCEPTION 'ponte csv: % turmas com docentes ficaram sem professor', carregado;
    END IF;

    SELECT count(*) INTO carregado FROM stg.v_crud_turma t
    JOIN dw.fato_turma f ON f.origem = 'crud' AND f.id_origem = t.id_origem
    WHERE cardinality(t.profs) > 0
      AND NOT EXISTS (SELECT 1 FROM dw.fato_turma_professor tp WHERE tp.turma_key = f.turma_key);
    IF carregado > 0 THEN
        RAISE EXCEPTION 'ponte crud: % turmas com professor ficaram sem vínculo', carregado;
    END IF;
END
$validacao$;
