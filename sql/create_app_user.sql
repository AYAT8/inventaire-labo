/*
  Crée l'utilisateur à privilèges limités de l'application Flask.

  À relire puis exécuter par l'administrateur, connecté à la base InventaireLabo
  (et non à master). Ce script n'est jamais exécuté par l'application.

  Avant exécution, remplacer <MOT_DE_PASSE> par un mot de passe fort, directement
  dans l'éditeur de requêtes. Ne pas enregistrer le vrai mot de passe dans ce fichier.
*/

IF DB_NAME() <> N'InventaireLabo'
BEGIN
    THROW 50000, N'Connectez-vous à la base InventaireLabo avant d''exécuter ce script.', 1;
END;

-- Utilisateur contenu : il existe seulement dans cette base, sans login serveur.
IF DATABASE_PRINCIPAL_ID(N'app_inventaire') IS NULL
BEGIN
    CREATE USER [app_inventaire] WITH PASSWORD = N'<MOT_DE_PASSE>';
END;

-- Uniquement les droits nécessaires, sur cette seule table. Aucun droit sur le schéma.
GRANT SELECT, INSERT, UPDATE, DELETE ON OBJECT::dbo.equipements TO [app_inventaire];

-- Contrôle : doit afficher SELECT, INSERT, UPDATE et DELETE sur equipements
-- (une ligne CONNECT, accordée automatiquement, apparaît aussi).
SELECT permission_name, state_desc, OBJECT_NAME(major_id) AS objet
FROM sys.database_permissions
WHERE grantee_principal_id = DATABASE_PRINCIPAL_ID(N'app_inventaire');
