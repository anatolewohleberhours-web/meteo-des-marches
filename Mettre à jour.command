#!/bin/bash
# Double-clique sur ce fichier pour mettre à jour le baromètre et ouvrir la page.
cd "$(dirname "$0")" || exit 1
export PYTHONDONTWRITEBYTECODE=1
echo "Mise à jour en cours, compte une à deux minutes…"
python3 barometre.py || echo "Le baromètre n'a pas pu être calculé."
python3 dashboard.py || echo "Le tableau de bord n'a pas pu être calculé."
open index.html
