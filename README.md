# Météo des Marchés

**Les investisseurs fuient-ils le risque, ou en prennent-ils ?** Un baromètre Risk-On / Risk-Off calculé chaque jour de bourse à partir de 6 signaux, chacun vérifié avec une deuxième source.

Site : https://meteo-des-marches.netlify.app

## La règle

Chaque signal compare la dernière clôture à celle d'il y a 20 jours de bourse (environ un mois).

| Signal | Mesure | Rouge (peur) si | Vérifié avec |
|---|---|---|---|
| Actions | S&P 500 | −2 % ou pire | FRED |
| Crypto | Bitcoin | −5 % ou pire | Coinbase, sinon Kraken |
| Taux d'État | Taux US à 10 ans | −0,10 point ou plus | Trésor américain, sinon FRED |
| Dollar | Indice DXY | +1 % ou plus | BCE (indice recalculé) |
| VIX | Indice de la peur | +2 points ou plus | Cboe et Yahoo, sinon FRED |
| Crédit | HYG face à IEI | −1 % ou pire | Écart de crédit officiel (FRED) |

Le mouvement inverse est **vert**, un petit mouvement est **gris**. Exception : des taux en hausse ne sont jamais verts, car ils peuvent monter à cause de l'inflation.

**Solde = verts − rouges.** −3 ou moins : risk-off. +3 ou plus : risk-on. Entre les deux : mitigé.

En risk-off, les taux servent aussi à nommer le stress : s'ils baissent, c'est une **fuite vers la sécurité** ; s'ils montent, un **choc de taux ou d'inflation**.

## Aucun faux chiffre

Le baromètre n'affiche **aucun verdict** quand :
- une des 6 données manque ;
- deux sources se contredisent ;
- les données ont deux jours de bourse de retard ou plus.

Si c'est seulement la source de vérification qui est en panne, le verdict reste affiché et la carte du signal indique « non confirmé ».

## Utilisation

**Sur ton ordinateur** : double-clique sur `Mettre à jour.command`. Il télécharge les données et ouvre la page. Pour revoir la page sans mettre à jour, double-clique sur `index.html`.

**En ligne** : GitHub Actions fait jusqu'à quatre essais par jour de bourse, après la clôture de New York, et Netlify publie quand il y a du nouveau. Voir [GUIDE-DEPLOIEMENT.md](GUIDE-DEPLOIEMENT.md).

Aucune librairie à installer. `yfinance` ne sert que de secours si Yahoo refuse l'accès direct.

## Fichiers

| Fichier | Rôle |
|---|---|
| `barometre.py` | Règle des 6 signaux, vérifications, historique depuis 2015 |
| `dashboard.py` | Tableau de bord (58 indicateurs de contexte) |
| `sources.py` | Téléchargement des données |
| `index.html`, `app.js`, `styles.css` | La page |
| `data/` | Données calculées, lues par la page |
| `.github/workflows/update.yml` | Mise à jour automatique |

`python3 barometre.py --test` vérifie la règle sans internet.

## Limites

- **Il décrit, il ne prédit pas.** Depuis 2015, le S&P 500 ne fait pas moins bien dans le mois qui suit un risk-off. Les chiffres à jour sont en bas de la page.
- Il réagit avec un peu de retard, car il compare à il y a un mois.
- Les seuils sont des choix raisonnables, pas des vérités.
- Les données sont gratuites et fournies à titre indicatif. Ceci n'est pas un conseil en investissement.
