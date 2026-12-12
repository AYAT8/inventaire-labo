-- Vérification du schéma existant, en lecture seule.

SELECT c.name AS colonne,
       t.name AS type_sql,
       CASE WHEN t.name = N'nvarchar' THEN c.max_length / 2 END AS longueur,
       c.is_nullable,
       c.is_identity,
       d.definition AS valeur_par_defaut
FROM sys.columns AS c
JOIN sys.types AS t ON t.user_type_id = c.user_type_id
LEFT JOIN sys.default_constraints AS d ON d.object_id = c.default_object_id
WHERE c.object_id = OBJECT_ID(N'dbo.equipements')
ORDER BY c.column_id;

SELECT name, definition
FROM sys.check_constraints
WHERE parent_object_id = OBJECT_ID(N'dbo.equipements');

SELECT * FROM dbo.equipements ORDER BY id;
