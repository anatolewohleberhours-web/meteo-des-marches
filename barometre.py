#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Météo des Marchés — baromètre Risk-On / Risk-Off.
=================================================

La question : les investisseurs fuient-ils le risque, ou en prennent-ils ?

On regarde 6 signaux sur 20 séances de bourse (environ 1 mois). Le marché est en
risk-off quand, en même temps :
  1. les actions baissent        (S&P 500)
  2. la crypto baisse            (Bitcoin)
  3. les taux d'État baissent    (taux américain à 10 ans)
  4. le dollar monte             (indice DXY)
  5. le VIX monte                (l'indice de la peur)
  6. le crédit risqué décroche   (dette d'entreprises fragiles face à celle de l'État)

Chaque signal est ROUGE (peur), VERT (appétit) ou GRIS (mouvement trop petit).
Solde = verts − rouges. Solde ≤ −3 : risk-off. Solde ≥ +3 : risk-on. Sinon : mitigé.

Cas particulier des taux : ils comptent en rouge quand ils baissent, mais jamais
en vert quand ils montent. Une hausse peut venir de la croissance (bon signe) comme
de l'inflation (mauvais signe, ex. 2022). Elle sert donc à nommer le type de stress.

Règle de sûreté : chaque chiffre est comparé à une deuxième source. S'il en manque
un, ou si deux sources se contredisent, le script n'annonce AUCUN verdict.

Usage :
  python3 barometre.py          # télécharge, calcule, écrit data/barometre.js
  python3 barometre.py --test   # vérifie la logique, sans internet
  python3 barometre.py --nouveau ancien.js   # dit s'il y a du nouveau à publier
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys

import sources as src

ICI = os.path.dirname(os.path.abspath(__file__))
SORTIE = os.path.join(ICI, "data", "barometre.js")
PREFIXE = "window.BAROMETRE = "

FENETRE = 20          # séances (~1 mois)
SEUIL_SOLDE = 3       # solde à partir duquel on annonce risk-off / risk-on
DEBUT_HISTO = "2015-01-01"
POINTS_MINI = 60      # longueur des mini-courbes

# seuil     : en dessous de ce mouvement sur 20 séances, le signal reste gris.
# sens      : +1 si une hausse est bonne pour le risque, -1 si c'est l'inverse.
# mode      : "pct" = variation en %, "diff" = variation en points.
# tolerance : écart maximal accepté entre les deux sources (même unité que « mode »).
SIGNAUX = [
    dict(cle="actions", nom="Actions", detail="S&P 500", mode="pct", seuil=2.0, sens=1,
         tolerance=0.3, fmt="pts", regle="Rouge si le S&P 500 perd 2 % ou plus",
         explication="Quand les investisseurs ont peur, ils vendent d'abord les actions."),
    dict(cle="crypto", nom="Crypto", detail="Bitcoin", mode="pct", seuil=5.0, sens=1,
         tolerance=1.0, fmt="usd", regle="Rouge si le Bitcoin perd 5 % ou plus",
         explication="L'actif le plus risqué. S'il baisse avec les actions, la fuite est générale."),
    dict(cle="taux", nom="Taux d'État", detail="Taux US à 10 ans", mode="diff", seuil=0.10, sens=1,
         tolerance=0.08, fmt="pct", regle="Rouge si le taux baisse de 0,10 point ou plus",
         explication="En cas de peur, on se réfugie dans la dette de l'État américain, ce qui fait "
                     "baisser son taux. S'il monte pendant une chute, le problème vient plutôt de "
                     "l'inflation ou des taux."),
    dict(cle="dollar", nom="Dollar", detail="Indice DXY", mode="pct", seuil=1.0, sens=-1,
         tolerance=1.5, fmt="num", regle="Rouge si le dollar gagne 1 % ou plus",
         explication="La monnaie refuge mondiale. Elle monte quand tout le monde veut du cash."),
    dict(cle="vix", nom="VIX", detail="Indice de la peur", mode="diff", seuil=2.0, sens=-1,
         tolerance=0.3, fmt="num", regle="Rouge si le VIX monte de 2 points ou plus",
         explication="Le prix de l'assurance contre une chute des actions. Il monte avec la peur."),
    dict(cle="credit", nom="Crédit", detail="HYG face à IEI", mode="pct", seuil=1.0, sens=1,
         tolerance=0.10, fmt="ratio", regle="Rouge si la dette risquée perd 1 % ou plus face à celle de l'État",
         explication="La dette des entreprises fragiles face à celle de l'État. Si elle décroche, "
                     "le marché craint des faillites."),
]

# Périodes de stress connues, pour vérifier la règle sur le passé.
CRISES = [
    ("Chute de la Chine, août 2015", "2015-07-20", "2015-09-30"),
    ("Choc de volatilité, février 2018", "2018-01-26", "2018-03-02"),
    ("Chute de fin 2018", "2018-10-01", "2018-12-31"),
    ("Covid, mars 2020", "2020-02-19", "2020-04-15"),
    ("Inflation et taux, 2022", "2022-01-03", "2022-10-31"),
    ("Faillites bancaires, mars 2023", "2023-02-02", "2023-03-31"),
    ("Yen, août 2024", "2024-07-16", "2024-08-23"),
    ("Droits de douane, avril 2025", "2025-02-19", "2025-04-30"),
]


# ---------------------------------------------------------------------------
# LOGIQUE (sans internet, testée par --test)
# ---------------------------------------------------------------------------

def variation(mode: str, avant: float, apres: float) -> float:
    return (apres / avant - 1) * 100 if mode == "pct" else apres - avant


def couleur(sig: dict, var: float) -> int:
    """-1 = rouge (peur), 0 = gris, +1 = vert (appétit)."""
    v = round(var * sig["sens"], 6)
    if v <= -sig["seuil"]:
        return -1
    if v >= sig["seuil"] and sig["cle"] != "taux":   # des taux en hausse ne sont jamais « verts »
        return 1
    return 0


def etat_du_solde(solde: int) -> str:
    return "off" if solde <= -SEUIL_SOLDE else "on" if solde >= SEUIL_SOLDE else "mixte"


def aligner(serie: dict, seances: list[str]) -> list:
    """Pour chaque séance : (valeur, date) la plus récente connue, ou None."""
    dates = list(serie)
    out, i, courant = [], 0, None
    for s in seances:
        while i < len(dates) and dates[i] <= s:
            courant = (serie[dates[i]], dates[i])
            i += 1
        out.append(courant)
    return out


def recouper(sig: dict, serie: dict, controles: list, seance: str, reference: str) -> dict:
    """Compare les deux valeurs qui servent au calcul (aujourd'hui et il y a 20
    séances) avec une autre source. Essaie les contrôles dans l'ordre."""
    desaccord, pannes = None, []
    for nom, charger in controles:
        try:
            autre = charger()
        except Exception as exc:  # noqa: BLE001 — une panne de contrôle ne doit rien casser
            pannes.append(f"{nom} : {exc}")
            continue
        communs = [d for d in serie if d in autre and d <= seance]
        if not communs or (_jour(seance) - _jour(communs[-1])).days > 7:
            pannes.append(f"{nom} : pas de valeur récente")
            continue
        fin = communs[-1]
        debuts = [d for d in communs if d <= reference]
        points = [fin] + debuts[-1:]
        ecart = max(abs(variation(sig["mode"], autre[d], serie[d])) for d in points)
        res = dict(source=nom, date=fin, valeur=autre[fin], ecart=round(ecart, 3))
        if ecart <= sig["tolerance"]:
            return dict(statut="ok", **res)
        desaccord = desaccord or res
    if desaccord:
        return dict(statut="contradiction", **desaccord)
    return dict(statut="absent", source=None, detail=" ; ".join(pannes))


def recouper_credit(sig: dict, var: float, controles: list, seance: str, reference: str) -> dict:
    """Le crédit se vérifie en direction : l'écart de crédit officiel (ICE BofA,
    publié par FRED) ne doit pas raconter l'histoire inverse."""
    nom, charger = controles[0]
    try:
        oas = charger()
    except Exception as exc:  # noqa: BLE001
        return dict(statut="absent", source=None, detail=f"{nom} : {exc}")
    fins = [d for d in oas if d <= seance]
    debuts = [d for d in oas if d <= reference]
    if not fins or not debuts or (_jour(seance) - _jour(fins[-1])).days > 7:
        return dict(statut="absent", source=None, detail=f"{nom} : pas de valeur récente")
    delta = oas[fins[-1]] - oas[debuts[-1]]
    c, t = couleur(sig, var), sig["tolerance"]
    oppose = (c == -1 and delta <= -t) or (c == 1 and delta >= t)
    return dict(statut="contradiction" if oppose else "ok", source=nom, date=fins[-1],
                valeur=oas[fins[-1]], ecart=round(delta, 3))


def _jour(s: str) -> dt.date:
    return dt.date.fromisoformat(s)


def historique(series: dict, seances: list[str]) -> list[dict]:
    """Rejoue la règle chaque jour depuis 2015."""
    al = {s["cle"]: aligner(series[s["cle"]], seances) for s in SIGNAUX}
    out = []
    for i in range(FENETRE, len(seances)):
        if seances[i] < DEBUT_HISTO:
            continue
        if any(al[s["cle"]][i - FENETRE] is None for s in SIGNAUX):
            continue
        coul, var = {}, {}
        for s in SIGNAUX:
            k = s["cle"]
            var[k] = variation(s["mode"], al[k][i - FENETRE][0], al[k][i][0])
            coul[k] = couleur(s, var[k])
        solde = sum(coul.values())
        out.append(dict(d=seances[i], px=al["actions"][i][0], solde=solde, etat=etat_du_solde(solde),
                        rouges=sum(c == -1 for c in coul.values()), chute=var["actions"]))
    return out


def bilan_crises(h: list[dict]) -> list[dict]:
    out = []
    for nom, a, b in CRISES:
        p = [x for x in h if a <= x["d"] <= b]
        if not p:
            continue
        haut, pire = p[0]["px"], 0.0
        for x in p:
            haut = max(haut, x["px"])
            pire = min(pire, (x["px"] / haut - 1) * 100)
        pic = max(p, key=lambda x: x["rouges"])
        out.append(dict(nom=nom, chute=round(pire, 1), rouges=pic["rouges"], date=pic["d"],
                        seances_off=sum(x["etat"] == "off" for x in p), seances=len(p)))
    return out


def statistiques(h: list[dict]) -> dict:
    n = len(h)
    grosses = [x for x in h if x["chute"] <= -5]
    suite = [(h[i + FENETRE]["px"] / h[i]["px"] - 1) * 100 for i in range(n - FENETRE)]
    apres_off = [s for s, x in zip(suite, h) if x["etat"] == "off"]
    moy = lambda v: round(sum(v) / len(v), 1) if v else None  # noqa: E731
    return dict(depuis=h[0]["d"], seances=n,
                part_off=round(100 * sum(x["etat"] == "off" for x in h) / n),
                part_on=round(100 * sum(x["etat"] == "on" for x in h) / n),
                detection=round(100 * sum(x["etat"] == "off" for x in grosses) / max(1, len(grosses))),
                apres_off=moy(apres_off), apres_tout=moy(suite))


def type_de_stress(etat: str | None, var_taux: float) -> dict | None:
    if etat != "off":
        return None
    if var_taux <= -0.10:
        return dict(nom="Fuite vers la sécurité",
                    texte="Les taux d'État baissent : l'argent quitte le risque et se réfugie dans la dette américaine.")
    if var_taux >= 0.10:
        return dict(nom="Choc de taux ou d'inflation",
                    texte="Les taux d'État montent en même temps : même les obligations ne protègent pas, comme en 2022.")
    return dict(nom="Stress sans refuge clair",
                texte="Les taux d'État bougent peu : l'argent quitte le risque sans aller vraiment vers les obligations.")


def lister(noms: list[str]) -> str:
    return noms[0] if len(noms) == 1 else ", ".join(noms[:-1]) + " et " + noms[-1]


def phrase(etat: str, signaux: list[dict]) -> str:
    rouges = [s["nom"] for s in signaux if s["couleur"] == -1]
    verts = [s["nom"] for s in signaux if s["couleur"] == 1]
    bas = lambda n: n if n == "VIX" else n[0].lower() + n[1:]  # noqa: E731
    r, v = lister([bas(x) for x in rouges]) if rouges else "", lister([bas(x) for x in verts]) if verts else ""
    if etat == "off":
        return f"Les investisseurs fuient le risque. Au rouge : {r}." + (f" Au vert : {v}." if v else "")
    if etat == "on":
        return f"Les investisseurs prennent du risque. Au vert : {v}." + (f" Au rouge : {r}." if r else "")
    if not rouges and not verts:
        return "Rien ne bouge vraiment : les 6 signaux sont calmes."
    return "Pas de direction nette." + (f" Au rouge : {r}." if r else "") + (f" Au vert : {v}." if v else "")


# ---------------------------------------------------------------------------
# DONNÉES
# ---------------------------------------------------------------------------

def _vix() -> dict:
    """Valeurs officielles du Cboe ; Yahoo complète le dernier jour si besoin."""
    try:
        officiel = src.cboe_vix()
    except src.SourceErreur:
        return src.yahoo("^VIX")
    try:
        dernier = max(officiel)
        officiel.update({d: v for d, v in src.yahoo("^VIX").items() if d > dernier})
    except src.SourceErreur:
        pass
    return officiel


def _credit() -> dict:
    """Dette d'entreprises fragiles (HYG) / dette d'État de durée proche (IEI)."""
    hyg, iei = src.yahoo("HYG", ajuste=True), src.yahoo("IEI", ajuste=True)
    return {d: hyg[d] / iei[d] for d in hyg if d in iei}


CHARGEURS = {
    "actions": lambda: src.yahoo("^GSPC"),
    "crypto": lambda: src.yahoo("BTC-USD"),
    "taux": lambda: src.yahoo("^TNX"),
    "dollar": lambda: src.yahoo("DX-Y.NYB"),
    "vix": _vix,
    "credit": _credit,
}
NOM_SOURCE = {"actions": "Yahoo Finance", "crypto": "Yahoo Finance", "taux": "Yahoo Finance",
              "dollar": "Yahoo Finance", "vix": "Cboe", "credit": "Yahoo Finance"}
CONTROLES = {
    "actions": [("Réserve fédérale (FRED)", lambda: src.fred("SP500"))],
    "crypto": [("Coinbase", src.bitcoin_coinbase), ("Kraken", src.bitcoin_kraken)],
    "taux": [("Trésor américain", src.tresor_10ans), ("Réserve fédérale (FRED)", lambda: src.fred("DGS10"))],
    "dollar": [("Banque centrale européenne", src.dollar_bce)],
    "vix": [("Yahoo Finance", lambda: src.yahoo("^VIX")), ("Réserve fédérale (FRED)", lambda: src.fred("VIXCLS"))],
    "credit": [("Écart de crédit officiel (FRED)", lambda: src.fred("BAMLH0A0HYM2"))],
}


def derniere_seance(jours: list[str], maintenant: dt.datetime) -> list[str]:
    """Garde les séances américaines terminées (clôture à 16h, heure de New York)."""
    auj = maintenant.strftime("%Y-%m-%d")
    fini = (maintenant.hour, maintenant.minute) >= (16, 15)
    return [j for j in jours if j < auj or (j == auj and fini)]


def calculer(maintenant: dt.datetime | None = None, ancien: dict | None = None) -> dict:
    maintenant = maintenant or dt.datetime.now(src.NEW_YORK)
    series, problemes = {}, []
    for s in SIGNAUX:
        try:
            series[s["cle"]] = CHARGEURS[s["cle"]]()
        except Exception as exc:  # noqa: BLE001 — on veut la liste complète des pannes
            problemes.append(dict(cle=s["cle"], nom=s["nom"], raison="source en panne"))
            print(f"  [PANNE] {s['nom']} : {exc}")

    base = dict(genere_le=dt.datetime.now(src.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                fenetre=FENETRE, seuil=SEUIL_SOLDE)
    garde = {k: (ancien or {}).get(k) for k in ("historique", "crises", "stats")}
    if "actions" not in series:
        # Sans les actions, on ne sait même pas quel est le dernier jour de bourse.
        return dict(base, statut="incomplet", date_seance=None, etat=None, signaux=[],
                    problemes=problemes, **garde)

    seances = derniere_seance(list(series["actions"]), maintenant)
    seance, veille, reference = seances[-1], seances[-2], seances[-1 - FENETRE]
    blocs = []
    for s in SIGNAUX:
        k = s["cle"]
        bloc = {x: s[x] for x in ("cle", "nom", "detail", "mode", "fmt", "regle", "explication", "seuil")}
        bloc["source"] = NOM_SOURCE[k]
        if k not in series:
            blocs.append(dict(bloc, couleur=None, controle=dict(statut="absent")))
            continue
        al = aligner(series[k], seances)
        (val, jour), ref, cinq = al[-1], al[-1 - FENETRE], al[-6]
        var = variation(s["mode"], ref[0], val)
        bloc.update(valeur=round(val, 4), date=jour, var20=round(var, 3),
                    var5=round(variation(s["mode"], cinq[0], val), 3),
                    serie=[round(x[0], 4) for x in al[-POINTS_MINI:]], couleur=couleur(s, var))
        if jour < veille:
            bloc.update(couleur=None, controle=dict(statut="absent"))
            problemes.append(dict(cle=k, nom=s["nom"], raison=f"dernière valeur trop ancienne ({jour})"))
        else:
            ctl = (recouper_credit(s, var, CONTROLES[k], seance, reference) if k == "credit"
                   else recouper(s, series[k], CONTROLES[k], seance, reference))
            bloc["controle"] = ctl
            if ctl["statut"] == "contradiction":
                bloc["couleur"] = None
                problemes.append(dict(cle=k, nom=s["nom"], raison=f"deux sources se contredisent ({ctl['source']})"))
        blocs.append(bloc)
        print(f"  {s['nom']:<12} {val:>12.3f}  20 séances : {var:+7.2f}  "
              f"{ {-1: 'ROUGE', 0: 'gris', 1: 'VERT', None: 'REFUSÉ'}[bloc['couleur']]:<7}"
              f" contrôle : {bloc['controle']['statut']}")

    if len(series) == len(SIGNAUX):
        h = historique(series, seances)
        if problemes:
            h = h[:-1]      # verdict du jour refusé : il ne doit pas réapparaître dans l'historique
        garde = dict(historique=[[x["d"], round(x["px"], 1), x["solde"], x["rouges"]] for x in h],
                     crises=bilan_crises(h), stats=statistiques(h))

    res = dict(base, date_seance=seance, signaux=blocs, problemes=problemes, **garde)
    if problemes:
        return dict(res, statut="incomplet", etat=None)

    solde = sum(b["couleur"] for b in blocs)
    etat = etat_du_solde(solde)
    depuis = len(h) - 1
    while depuis > 0 and h[depuis - 1]["etat"] == etat:
        depuis -= 1
    var_taux = next(b["var20"] for b in blocs if b["cle"] == "taux")
    return dict(res, statut="ok", etat=etat, solde=solde,
                rouges=sum(b["couleur"] == -1 for b in blocs),
                verts=sum(b["couleur"] == 1 for b in blocs),
                phrase=phrase(etat, blocs), stress=type_de_stress(etat, var_taux),
                depuis=h[depuis]["d"], depuis_seances=len(h) - depuis,
                veille=dict(rouges=h[-2]["rouges"], etat=h[-2]["etat"]))


# ---------------------------------------------------------------------------
# ÉCRITURE
# ---------------------------------------------------------------------------

def lire_ancien(chemin: str = SORTIE) -> dict | None:
    try:
        with open(chemin, encoding="utf-8") as fh:
            return json.loads(fh.read().removeprefix(PREFIXE).rstrip().rstrip(";"))
    except (OSError, ValueError):
        return None


def ecrire(res: dict) -> None:
    """Fichier .js (et non .json) : la page s'ouvre ainsi par simple double-clic."""
    os.makedirs(os.path.dirname(SORTIE), exist_ok=True)
    tmp = SORTIE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(PREFIXE + json.dumps(res, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + ";\n")
    os.replace(tmp, SORTIE)


def resume(res: dict | None) -> dict | None:
    """Ce qui compte pour décider de republier : le jour, le verdict, les couleurs
    et les confirmations. Pas les petites variations d'un cours."""
    if res is None:
        return None
    return dict(seance=res.get("date_seance"), statut=res.get("statut"), etat=res.get("etat"),
                signaux=[(s["cle"], s["couleur"], s["controle"]["statut"]) for s in res.get("signaux", [])])


def a_publier(avant: dict | None, apres: dict | None) -> bool:
    """Chaque publication consomme du quota Netlify : on ne publie que du nouveau.
    Un calcul en panne ne remplace jamais un verdict valable du même jour ou plus récent."""
    if apres is None or resume(avant) == resume(apres):
        return False
    if avant and avant.get("statut") == "ok" and apres["statut"] != "ok":
        return (apres.get("date_seance") or "") > (avant.get("date_seance") or "")
    return True


def tester() -> int:
    """Vérifie la règle sur des cas construits à la main (aucun chiffre n'est publié)."""
    sig = {s["cle"]: s for s in SIGNAUX}
    c = lambda k, v: couleur(sig[k], v)  # noqa: E731
    cas = [
        ("actions -2 % = rouge", c("actions", -2.0) == -1),
        ("actions -1,9 % = gris", c("actions", -1.9) == 0),
        ("actions +2 % = vert", c("actions", 2.0) == 1),
        ("crypto -5 % = rouge", c("crypto", -5) == -1),
        ("taux en baisse = rouge", c("taux", -0.10) == -1),
        ("taux en hausse = jamais vert", c("taux", 0.50) == 0),
        ("dollar en hausse = rouge", c("dollar", 1.2) == -1),
        ("dollar en baisse = vert", c("dollar", -1.2) == 1),
        ("VIX en hausse = rouge", c("vix", 3) == -1),
        ("crédit qui décroche = rouge", c("credit", -1.5) == -1),
        ("solde -3 = risk-off", etat_du_solde(-3) == "off"),
        ("solde -2 = mitigé", etat_du_solde(-2) == "mixte"),
        ("solde +3 = risk-on", etat_du_solde(3) == "on"),
        ("taux en baisse = fuite vers la sécurité", type_de_stress("off", -0.2)["nom"].startswith("Fuite")),
        ("taux en hausse = choc de taux", type_de_stress("off", 0.4)["nom"].startswith("Choc")),
        ("pas de type de stress hors risk-off", type_de_stress("mixte", -0.2) is None),
        ("séance en cours écartée", derniere_seance(["2026-12-16", "2026-12-17"],
                                                    dt.datetime(2026, 12, 17, 11, 0)) == ["2026-12-16"]),
        ("séance finie gardée", derniere_seance(["2026-12-16", "2026-12-17"],
                                                dt.datetime(2026, 12, 17, 17, 30))[-1] == "2026-12-17"),
    ]
    serie = {"2026-11-17": 100.0, "2026-12-16": 90.0}
    def panne(): raise src.SourceErreur("en panne")
    ctl = lambda *f: recouper(sig["actions"], serie, [(str(i), x) for i, x in enumerate(f)],  # noqa: E731
                              "2026-12-16", "2026-11-17")["statut"]
    cas += [
        ("sources d'accord = ok", ctl(lambda: dict(serie)) == "ok"),
        ("valeur du jour fausse = contradiction", ctl(lambda: {**serie, "2026-12-16": 95.0}) == "contradiction"),
        ("valeur d'il y a 20 séances fausse = contradiction", ctl(lambda: {**serie, "2026-11-17": 95.0}) == "contradiction"),
        ("contrôle en panne = absent", ctl(panne) == "absent"),
        ("2e contrôle utilisé si le 1er est en panne", ctl(panne, lambda: dict(serie)) == "ok"),
        ("contrôle trop vieux = absent", ctl(lambda: {"2026-11-17": 100.0}) == "absent"),
    ]
    jour = lambda d, st="ok", e="off": dict(date_seance=d, statut=st, etat=e, signaux=[])  # noqa: E731
    cas += [
        ("même verdict le même jour = rien à publier", not a_publier(jour("2026-12-16"), jour("2026-12-16"))),
        ("nouveau jour = à publier", a_publier(jour("2026-12-16"), jour("2026-12-17"))),
        ("verdict corrigé = à publier", a_publier(jour("2026-12-16"), jour("2026-12-16", e="mixte"))),
        ("panne le même jour = on garde le verdict valable",
         not a_publier(jour("2026-12-16"), jour("2026-12-16", "incomplet", None))),
        ("panne un nouveau jour = à signaler", a_publier(jour("2026-12-16"), jour("2026-12-17", "incomplet", None))),
        ("premier passage = à publier", a_publier(None, jour("2026-12-16"))),
    ]
    for nom, ok in cas:
        print(f"  {'ok   ' if ok else 'ÉCHEC'} {nom}")
    rates = sum(not ok for _, ok in cas)
    print(f"\n{len(cas) - rates}/{len(cas)} vérifications réussies.")
    return 1 if rates else 0


def main() -> int:
    if "--test" in sys.argv:
        return tester()
    if "--nouveau" in sys.argv:
        oui = a_publier(lire_ancien(sys.argv[-1]), lire_ancien())
        print("oui" if oui else "non")
        return 0
    print("Calcul du baromètre…")
    res = calculer(ancien=lire_ancien())
    ecrire(res)
    if res["statut"] == "ok":
        nom = {"off": "RISK-OFF", "on": "RISK-ON", "mixte": "MITIGÉ"}[res["etat"]]
        print(f"\n✓ Séance du {res['date_seance']} : {nom} — {res['rouges']} rouge(s), {res['verts']} vert(s) sur 6.")
    else:
        print("\n⚠ Pas de verdict fiable : " + " ; ".join(f"{p['nom']}, {p['raison']}" for p in res["problemes"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
