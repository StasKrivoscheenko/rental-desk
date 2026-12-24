# RentalDesk — gestion de location de matériel

[Українська](../README.md) · [Русский](README.ru.md) · [English](README.en.md) · [Polski](README.pl.md) · [Čeština](README.cs.md) · [Deutsch](README.de.md) · [Español](README.es.md) · **Français**

Application web pour les loueurs : registre commun des locations, catalogue du matériel, clients, contrats et procès-verbaux de remise. Elle fonctionne sur votre propre ordinateur Windows et les employés l’utilisent dans un navigateur sur le réseau local.

## Fonctions

- **Locations** — recherche, filtres par statut, barre de période, export CSV, annulation d’un retour saisi par erreur.
- **Matériel** — caractéristiques, valeur, prix par jour, état. Un même matériel ne peut pas être loué deux fois aux mêmes dates.
- **Clients** — choix dans la liste ou recherche par téléphone ; les coordonnées sont reprises des contrats précédents.
- **Documents** — contrat de location et procès-verbal à imprimer ou en PDF. Les champs vides s’impriment sous forme de ligne.
- **Utilisateurs** — administrateurs et employés, changement et réinitialisation des mots de passe.
- **8 langues d’interface** — sélecteur sur chaque page.

## Démarrage rapide

1. Installez [Python 3.11 ou plus récent](https://www.python.org/downloads/).
2. Double-cliquez sur `RentalDesk-panel.cmd`. Le premier lancement prend environ une minute et nécessite internet.
3. Cliquez sur **Démarrer**, puis sur **Ouvrir le site**.
4. Créez le compte administrateur.

## Panneau du serveur

Le panneau pilote le serveur sans commandes. Vous pouvez le fermer : le serveur continue de fonctionner.

- démarrage, arrêt, redémarrage et état du serveur ;
- accès depuis les autres ordinateurs du réseau, adresse et port ;
- sauvegardes : création et restauration ;
- mise à jour du programme depuis GitHub en un clic ou depuis une archive ZIP. La base est d’abord sauvegardée et, si la nouvelle version ne démarre pas, la précédente est rétablie ;
- nouveau mot de passe pour un utilisateur qui l’a oublié ;
- journal du serveur.

## Serveur permanent

Pour que le serveur démarre avec Windows et sauvegarde chaque jour, ouvrez PowerShell en tant qu’administrateur dans le dossier du programme et lancez la commande ci-dessous. Utilisez ensuite le raccourci **RentalDesk - сервер** sur le bureau. La base se trouvera dans `C:\ProgramData\RentalDesk`, séparée de celle du dossier du programme.

```powershell
powershell -ExecutionPolicy Bypass -File .\install_server.ps1
```

### Mettre à jour une version installée

Dans le panneau, cliquez sur **Rechercher les mises à jour** : si GitHub propose une version plus récente, le panneau la télécharge et l’installe. Sans internet, cliquez sur **Mettre à jour depuis un fichier…** et choisissez le ZIP. Les versions sont comparées d’après le numéro de `rentaldesk/version.py` ; augmentez-le à chaque publication. Si la version installée est antérieure à la 2.0, lancez une fois `update_server.ps1` depuis le dossier de la nouvelle version, en tant qu’administrateur. L’archive est créée par `package_server.ps1`.

## Langues

Chaque utilisateur choisit la langue dans son navigateur ; la langue par défaut se règle dans le panneau. Le contrat et le procès-verbal sont toujours en ukrainien, car ce sont des textes juridiques. Pour ajouter une langue, créez `rentaldesk/locales/<code>.json` sur le modèle des fichiers existants et ajoutez une ligne à `LANGUAGES` dans `rentaldesk/i18n.py`.

## Sécurité

Le programme est conçu pour un réseau local et utilise HTTP. N’exposez pas son port sur internet. La base contient des données personnelles : n’ajoutez jamais `rentals.sqlite3`, `backups` ni `config.json` au dépôt.

## Pour les développeurs

`demo_data.py` ajoute des données d’exemple et `demo_data.py --remove` les retire. Les tests utilisent des bases temporaires :

```powershell
.venv\Scripts\python -m unittest discover tests
```

### Structure

| | |
| --- | --- |
| `rentaldesk/` | logique du site et traductions |
| `templates/`, `static/` | pages, styles, scripts |
| `server_manager.py`, `server_admin.py` | panneau du serveur et sa logique |
| `contract_template.md` | texte du contrat et du procès-verbal |
| `*.ps1`, `backup_db.py`, `restore_db.py` | installation, mise à jour, sauvegardes |
