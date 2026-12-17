# Mettre à jour le site en ligne

Le site existe déjà :
- le code est sur GitHub, dans le dépôt `meteo-des-marches` ;
- Netlify publie automatiquement chaque changement du dépôt.

Il suffit donc d'envoyer les nouveaux fichiers sur GitHub.

## 1. Envoyer les fichiers

1. Ouvre le dépôt sur GitHub, puis **Add file ▸ Upload files**.
2. Fais glisser : `index.html`, `app.js`, `styles.css`, `barometre.py`, `dashboard.py`, `sources.py`, `requirements.txt`, les trois fichiers `.md` et le dossier `data`.
3. Clique sur **Commit changes**.

## 2. Remplacer le programme automatique

Le dossier `.github` est caché sur Mac, il faut donc le faire à la main.

1. Dans le dépôt, ouvre `.github/workflows/update.yml` et clique sur le crayon.
2. Remplace tout le contenu par celui du même fichier sur ton ordinateur (dans le Finder, **Cmd + Maj + .** affiche les fichiers cachés).
3. Clique sur **Commit changes**.

## 3. Supprimer les anciens fichiers

Supprime du dépôt `compute.py`, `data/data.json` et `data/dashboard.json`. Ils ne servent plus.

## 4. Lancer et vérifier

1. Onglet **Actions ▸ Mise à jour quotidienne des données ▸ Run workflow**.
2. Attends la coche verte.
3. Ouvre le site : la date de clôture doit être celle du dernier jour de bourse.

Ensuite, tout tourne seul. Le robot fait jusqu'à quatre essais entre la clôture de New York et le lendemain matin, car GitHub le lance souvent avec plusieurs heures de retard.

**Quota Netlify :** chaque publication consomme des crédits, partagés entre tous tes sites. Le robot ne publie donc que s'il y a du nouveau, soit environ une fois par jour de bourse. Pour modifier le dépôt sans republier le site, ajoute `[skip netlify]` dans le message du commit.

## Qui peut voir le site ?

Aujourd'hui, le site demande une connexion Netlify : tu dois être connecté à ton compte pour l'ouvrir. Pour le rendre public, va sur Netlify, dans les réglages d'accès des visiteurs du projet.

## En cas de souci

| Ce que tu vois | Quoi faire |
|---|---|
| « Pas de verdict fiable aujourd'hui » | Rien n'est cassé : une source est en panne ou douteuse. Le passage suivant réessaie. |
| « Données trop anciennes » en ligne | Onglet **Actions** : regarde le dernier passage et relance-le. |
| « Données trop anciennes » sur ton ordinateur | Double-clique sur `Mettre à jour.command`. |
| L'Action échoue au moment de publier | **Settings ▸ Actions ▸ General ▸ Workflow permissions** : choisis « Read and write permissions ». |
