#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Météo des Marchés — tableau de bord.
====================================

Complète `barometre.py` : récupère une soixantaine d'indicateurs publics et écrit
`data/tableau.js`, que la page affiche sous le baromètre.

Sources : Yahoo Finance, FRED (Fed de St. Louis) et CoinGecko. Gratuites, sans clé.
Si une source échoue, l'indicateur est marqué « indisponible ». Aucune valeur
n'est jamais inventée.

Usage :
  python3 dashboard.py
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import sources as src

ICI = os.path.dirname(os.path.abspath(__file__))
SORTIE = os.path.join(ICI, "data", "tableau.js")
PREFIXE = "window.TABLEAU = "

SPARK_DAYS = 45   # longueur de la mini-courbe stockée par indicateur

# Ordre d'affichage des catégories sur le site.
CATEGORIES = [
    ("essentiel",   "L'essentiel",            "Les 14 indicateurs à regarder en premier."),
    ("indices",     "Indices actions",        "Les grands marchés actions mondiaux."),
    ("largeur",     "Largeur & style",        "La hausse est-elle large ou portée par quelques géantes ?"),
    ("secteurs",    "Secteurs US",            "Rotation sectorielle : où va l'argent dans le S&P 500."),
    ("volatilite",  "Volatilité & sentiment", "Le niveau de peur ou de complaisance du marché."),
    ("taux",        "Taux & obligations",     "Le prix de l'argent et le stress sur le crédit."),
    ("macro",       "Macroéconomie",          "Inflation, emploi, liquidité : le décor de fond."),
    ("devises",     "Devises",                "Le dollar et les grandes paires."),
    ("matieres",    "Matières premières",     "Énergie, métaux et thermomètres de l'économie réelle."),
    ("crypto",      "Crypto",                 "Bitcoin, Ethereum et l'état du marché crypto."),
]

# ---------------------------------------------------------------------------
# CATALOGUE DES INDICATEURS
# ---------------------------------------------------------------------------
#  Champs :
#    id       identifiant unique
#    name     nom affiché
#    cat      catégorie (clé de CATEGORIES)
#    src      "yf" (Yahoo Finance) | "fred" | "fred_calc" | "cg" (CoinGecko)
#    code     ticker Yahoo, id FRED, ou clé de calcul
#    fmt      format d'affichage : "pts" | "price" | "pct" | "num" | "bn" | "tn"
#    invert   True  -> une HAUSSE est un signal risk-off (coloré en rouge)
#    featured True  -> fait aussi partie de « L'essentiel »
#    transform "yoy" pour une série FRED affichée en variation sur 1 an
#    meaning  phrase pédagogique : pourquoi c'est important / comment le lire
CATALOG = [
    # ---------------- Indices actions ----------------
    dict(id="spx",   name="S&P 500",            cat="indices", src="yf", code="^GSPC",  fmt="pts", featured=True,
         meaning="L'indice de référence des 500 plus grandes entreprises américaines. Le baromètre mondial du risque actions."),
    dict(id="ndx",   name="Nasdaq Composite",   cat="indices", src="yf", code="^IXIC",  fmt="pts",
         meaning="Dominé par la tech. Plus volatil que le S&P 500 et très sensible aux taux d'intérêt."),
    dict(id="dji",   name="Dow Jones",          cat="indices", src="yf", code="^DJI",   fmt="pts",
         meaning="30 grandes valeurs industrielles américaines. Plus « old economy » que le Nasdaq."),
    dict(id="rut",   name="Russell 2000",       cat="indices", src="yf", code="^RUT",   fmt="pts",
         meaning="Les petites capitalisations américaines : un bon thermomètre de l'économie réelle et de l'appétit pour le risque."),
    dict(id="cac",   name="CAC 40",             cat="indices", src="yf", code="^FCHI",  fmt="pts",
         meaning="La place de Paris. Ton marché domestique, très exposé au luxe et aux banques."),
    dict(id="sx5e",  name="Euro Stoxx 50",      cat="indices", src="yf", code="^STOXX50E", fmt="pts",
         meaning="Les 50 plus grandes valeurs de la zone euro. La référence actions européenne."),
    dict(id="dax",   name="DAX (Allemagne)",    cat="indices", src="yf", code="^GDAXI", fmt="pts",
         meaning="Le marché allemand, moteur industriel de l'Europe."),
    dict(id="nky",   name="Nikkei 225",         cat="indices", src="yf", code="^N225",  fmt="pts",
         meaning="La Bourse de Tokyo. Central pour comprendre le yen et le carry trade."),

    # ---------------- Largeur & style ----------------
    dict(id="rsp_spy", name="S&P équipondéré / classique", cat="largeur", src="yf", code="RSP/SPY", fmt="num", featured=True,
         meaning="Compare le S&P 500 équipondéré au S&P classique. S'il baisse, la hausse ne tient qu'à quelques méga-caps tech : marché plus fragile."),
    dict(id="iwm_spy", name="Small caps / Large caps",     cat="largeur", src="yf", code="IWM/SPY", fmt="num",
         meaning="Les petites valeurs face aux grandes. En hausse quand l'appétit pour le risque est fort."),
    dict(id="qqq_spy", name="Tech / Marché (QQQ/SPY)",     cat="largeur", src="yf", code="QQQ/SPY", fmt="num",
         meaning="La domination de la tech. En hausse = leadership des valeurs de croissance."),

    # ---------------- Secteurs US (SPDR) ----------------
    dict(id="xlk", name="Technologie (XLK)",          cat="secteurs", src="yf", code="XLK", fmt="price",
         meaning="Le secteur techno. Moteur des marchés, sensible aux taux."),
    dict(id="xlf", name="Finance (XLF)",              cat="secteurs", src="yf", code="XLF", fmt="price",
         meaning="Banques et assurances. Profite de taux élevés et d'une économie solide."),
    dict(id="xle", name="Énergie (XLE)",              cat="secteurs", src="yf", code="XLE", fmt="price",
         meaning="Pétrole et gaz. Lié au prix du brut et à l'inflation."),
    dict(id="xlv", name="Santé (XLV)",                cat="secteurs", src="yf", code="XLV", fmt="price",
         meaning="Secteur défensif : on s'y réfugie quand l'économie ralentit."),
    dict(id="xly", name="Conso discrétionnaire (XLY)", cat="secteurs", src="yf", code="XLY", fmt="price",
         meaning="Loisirs, luxe, automobile. Cyclique : mène quand on parie sur la croissance."),
    dict(id="xlp", name="Conso de base (XLP)",        cat="secteurs", src="yf", code="XLP", fmt="price",
         meaning="Alimentation, hygiène. Défensif par excellence."),
    dict(id="xli", name="Industrie (XLI)",            cat="secteurs", src="yf", code="XLI", fmt="price",
         meaning="Machines, transport, défense. Sensible au cycle économique."),
    dict(id="xlu", name="Services publics (XLU)",     cat="secteurs", src="yf", code="XLU", fmt="price",
         meaning="Électricité, eau. Très défensif, se comporte comme une obligation."),

    # ---------------- Volatilité & sentiment ----------------
    dict(id="vix",   name="VIX",            cat="volatilite", src="yf", code="^VIX",  fmt="num", invert=True, featured=True,
         meaning="L'« indice de la peur ». Sous 15 = marché serein ; au-dessus de 30 = panique, souvent une opportunité d'achat historiquement."),
    dict(id="vix3m", name="VIX 3 mois",     cat="volatilite", src="yf", code="^VIX3M", fmt="num", invert=True,
         meaning="La volatilité attendue à 3 mois. Quand le VIX court terme la dépasse, c'est un signal de stress aigu."),
    dict(id="vvix",  name="VVIX",           cat="volatilite", src="yf", code="^VVIX", fmt="num", invert=True,
         meaning="La volatilité du VIX lui-même : la nervosité sur la nervosité."),
    dict(id="vxn",   name="VXN (Nasdaq)",   cat="volatilite", src="yf", code="^VXN",  fmt="num", invert=True,
         meaning="L'équivalent du VIX pour le Nasdaq : la peur sur la tech."),
    dict(id="skew",  name="SKEW",           cat="volatilite", src="yf", code="^SKEW", fmt="num", invert=True,
         meaning="Le coût de l'assurance contre un krach. Élevé = les pros se couvrent contre un choc."),

    # ---------------- Taux & obligations ----------------
    dict(id="us10y", name="Taux US 10 ans",     cat="taux", src="yf", code="^TNX", fmt="pct", featured=True,
         meaning="LE taux de référence mondial. Quand il monte vite, la tech et la crypto souffrent."),
    dict(id="us2y",  name="Taux US 2 ans",      cat="taux", src="fred", code="DGS2", fmt="pct",
         meaning="Taux court américain : reflète surtout les anticipations sur la Fed."),
    dict(id="us30y", name="Taux US 30 ans",     cat="taux", src="yf", code="^TYX", fmt="pct",
         meaning="Taux long : reflète les anticipations d'inflation et de croissance à très long terme."),
    dict(id="t10y2y", name="Courbe 10 ans − 2 ans", cat="taux", src="fred", code="T10Y2Y", fmt="pct", featured=True,
         meaning="Le signal de récession le plus connu : négatif (courbe inversée), une récession a souvent suivi dans 12 à 24 mois."),
    dict(id="t10y3m", name="Courbe 10 ans − 3 mois", cat="taux", src="fred", code="T10Y3M", fmt="pct",
         meaning="La version préférée de la Fed de New York pour anticiper une récession."),
    dict(id="hy",    name="Spread High Yield",   cat="taux", src="fred", code="BAMLH0A0HYM2", fmt="pct", invert=True, featured=True,
         meaning="La prime exigée sur la dette d'entreprise risquée. Quand elle s'écarte brutalement, le marché craint les faillites : alerte précoce."),
    dict(id="ig",    name="Spread Investment Grade", cat="taux", src="fred", code="BAMLC0A0CM", fmt="pct", invert=True,
         meaning="La prime sur la dette d'entreprise de qualité. Plus calme que le High Yield, mais révélateur du stress."),
    dict(id="be10",  name="Inflation anticipée 10 ans", cat="taux", src="fred", code="T10YIE", fmt="pct",
         meaning="L'inflation que le marché anticipe en moyenne sur 10 ans (point mort / breakeven)."),
    dict(id="real10", name="Taux réel 10 ans",   cat="taux", src="fred", code="DFII10", fmt="pct",
         meaning="Le taux 10 ans une fois l'inflation retirée. Un taux réel élevé pèse sur l'or et les actifs risqués."),
    dict(id="sofr",  name="SOFR",                cat="taux", src="fred", code="SOFR", fmt="pct",
         meaning="Le taux interbancaire de référence aux États-Unis, qui a remplacé le LIBOR."),

    # ---------------- Macroéconomie ----------------
    dict(id="fedfunds", name="Taux directeur Fed", cat="macro", src="fred", code="DFF", fmt="pct", featured=True,
         meaning="Le prix de l'argent fixé par la Fed. Il influence absolument tout, des actions à l'immobilier."),
    dict(id="cpi",   name="Inflation US (CPI, a/a)", cat="macro", src="fred", code="CPIAUCSL", fmt="pct", transform="yoy", invert=True, featured=True,
         meaning="La hausse des prix sur un an. C'est elle qui décide de ce que fera la Fed."),
    dict(id="pce",   name="Inflation cœur (PCE, a/a)", cat="macro", src="fred", code="PCEPILFE", fmt="pct", transform="yoy", invert=True,
         meaning="L'inflation sous-jacente, la mesure préférée de la Fed pour piloter ses taux."),
    dict(id="unrate", name="Chômage US",         cat="macro", src="fred", code="UNRATE", fmt="pct", invert=True, featured=True,
         meaning="Le taux de chômage américain. Sa dégradation est le signal de récession le plus fiable."),
    dict(id="sahm",  name="Règle de Sahm",       cat="macro", src="fred", code="SAHMREALTIME", fmt="pct", invert=True,
         meaning="Un signal de récession : quand il dépasse 0,50, une récession a historiquement déjà commencé."),
    dict(id="m2",    name="Masse monétaire M2",  cat="macro", src="fred", code="M2SL", fmt="tn", scale=0.001, featured=True,
         meaning="La quantité de dollars en circulation. Quand elle augmente, les actifs risqués montent (très corrélé au Bitcoin)."),
    dict(id="walcl", name="Bilan de la Fed",     cat="macro", src="fred", code="WALCL", fmt="tn", scale=1e-6,
         meaning="La taille du bilan de la Fed. Il gonfle quand elle injecte des liquidités (QE), se réduit en QT."),
    dict(id="netliq", name="Liquidité nette Fed", cat="macro", src="fred_calc", code="NETLIQ", fmt="tn", featured=True,
         meaning="Bilan de la Fed − compte du Trésor − reverse repo. La vraie liquidité disponible pour les marchés, très suivie des traders."),

    # ---------------- Devises ----------------
    dict(id="dxy",   name="Dollar (DXY)",        cat="devises", src="yf", code="DX-Y.NYB", fmt="num", invert=True, featured=True,
         meaning="L'indice du dollar face aux grandes devises. Un dollar fort pèse sur les actions mondiales, les matières premières et la crypto."),
    dict(id="eurusd", name="EUR / USD",          cat="devises", src="yf", code="EURUSD=X", fmt="num",
         meaning="L'euro face au dollar. La paire de change la plus échangée au monde."),
    dict(id="usdjpy", name="USD / JPY",          cat="devises", src="yf", code="JPY=X", fmt="num",
         meaning="Le dollar face au yen. Quand le yen se renforce (paire en baisse), gare au débouclage du carry trade."),
    dict(id="gbpusd", name="GBP / USD",          cat="devises", src="yf", code="GBPUSD=X", fmt="num",
         meaning="La livre face au dollar."),

    # ---------------- Matières premières ----------------
    dict(id="wti",   name="Pétrole WTI",         cat="matieres", src="yf", code="CL=F", fmt="price",
         meaning="Le brut américain. Clé pour l'inflation et le secteur de l'énergie."),
    dict(id="brent", name="Pétrole Brent",       cat="matieres", src="yf", code="BZ=F", fmt="price",
         meaning="Le brut de référence mondial (mer du Nord)."),
    dict(id="gold",  name="Or",                  cat="matieres", src="yf", code="GC=F", fmt="price",
         meaning="La valeur refuge par excellence. Monte en période de peur et quand les taux réels baissent."),
    dict(id="silver", name="Argent",             cat="matieres", src="yf", code="SI=F", fmt="price",
         meaning="À la fois métal précieux et industriel, plus volatil que l'or."),
    dict(id="copper", name="Cuivre (Dr Copper)", cat="matieres", src="yf", code="HG=F", fmt="price",
         meaning="Surnommé « Dr Copper » : un excellent thermomètre de la santé de l'économie mondiale."),
    dict(id="natgas", name="Gaz naturel",        cat="matieres", src="yf", code="NG=F", fmt="price",
         meaning="Très volatil, sensible à la météo et à la géopolitique."),
    dict(id="copper_gold", name="Ratio Cuivre / Or", cat="matieres", src="yf", code="HG=F/GC=F", fmt="num",
         meaning="Un très bon indicateur avancé des taux longs et de la croissance : en hausse = optimisme économique."),

    # ---------------- Crypto ----------------
    dict(id="btc",   name="Bitcoin",             cat="crypto", src="yf", code="BTC-USD", fmt="price", featured=True,
         meaning="La plus grande cryptomonnaie. Très liée à la liquidité mondiale et à l'appétit pour le risque."),
    dict(id="eth",   name="Ethereum",            cat="crypto", src="yf", code="ETH-USD", fmt="price", featured=True,
         meaning="La deuxième crypto, support de la finance décentralisée (DeFi)."),
    dict(id="eth_btc", name="Ratio ETH / BTC",   cat="crypto", src="yf", code="ETH-USD/BTC-USD", fmt="num",
         meaning="En hausse quand les investisseurs prennent plus de risque que le simple Bitcoin (saison des altcoins)."),
    dict(id="btc_dom", name="Dominance Bitcoin",  cat="crypto", src="cg", code="btc_dominance", fmt="pct",
         meaning="La part du Bitcoin dans toute la crypto. En baisse = les altcoins prennent le relais."),
    dict(id="crypto_mcap", name="Capi crypto totale", cat="crypto", src="cg", code="total_mcap", fmt="tn",
         meaning="La taille de tout le marché crypto. Mesure l'ampleur du cycle en cours."),
]

# ---------------------------------------------------------------------------
# CALCULS
# ---------------------------------------------------------------------------

DEBUT = (dt.date.today() - dt.timedelta(days=200)).isoformat()         # marchés : ~6 mois
DEBUT_FRED = (dt.date.today() - dt.timedelta(days=900)).isoformat()    # macro : il faut 1 an de recul

NOM_SOURCE = {"yf": "Yahoo Finance", "fred": "FRED", "fred_calc": "FRED (calcul)", "cg": "CoinGecko"}


def combiner(a: dict, b: dict, calcul) -> dict:
    """Applique calcul(a, b) sur les dates communes."""
    return {d: calcul(a[d], b[d]) for d in a if d in b}


def sur_un_an(serie: dict) -> dict:
    """Variation sur un an (%) d'une série mensuelle."""
    out = {}
    for d, v in serie.items():
        avant = serie.get(f"{int(d[:4]) - 1}{d[4:]}")
        if avant:
            out[d] = (v / avant - 1) * 100
    return out


def liquidite_nette() -> dict:
    """Bilan de la Fed − compte du Trésor − reverse repo, en milliers de milliards de $."""
    bilan = src.fred("WALCL", DEBUT_FRED)        # millions de $
    tresor = src.fred("WTREGEN", DEBUT_FRED)     # millions de $
    repo = src.fred("RRPONTSYD", DEBUT_FRED)     # milliards de $
    out, t, r = {}, None, None
    for d in sorted(set(bilan) | set(tresor) | set(repo)):
        t, r = tresor.get(d, t), repo.get(d, r)
        if d in bilan and t is not None and r is not None:
            out[d] = (bilan[d] - t - r * 1000) / 1e6
    return out


def charger(meta: dict) -> dict:
    code = meta["code"]
    if meta["src"] == "yf":
        if "/" in code:
            a, b = code.split("/")
            return combiner(src.yahoo(a, DEBUT), src.yahoo(b, DEBUT), lambda x, y: x / y)
        return src.yahoo(code, DEBUT)
    if meta["src"] == "fred":
        serie = src.fred(code, DEBUT_FRED)
        if meta.get("transform") == "yoy":
            return sur_un_an(serie)
        return {d: v * meta.get("scale", 1) for d, v in serie.items()}
    if meta["src"] == "fred_calc":
        return liquidite_nette()
    raise ValueError(f"source inconnue : {meta['src']}")


def bloc(meta: dict, serie: dict | None) -> dict:
    base = {k: meta[k] for k in ("id", "name", "cat", "fmt", "meaning")}
    base.update(invert=bool(meta.get("invert")), featured=bool(meta.get("featured")),
                source=NOM_SOURCE[meta["src"]])
    en_points = meta["fmt"] == "pct"
    if not serie:
        return dict(base, value=None, change=None, change_kind="pt" if en_points else "pct",
                    asof=None, spark=[], available=False)
    dates = sorted(serie)
    v = [serie[d] for d in dates]
    change = None
    if len(v) > 1:
        change = v[-1] - v[-2] if en_points else (v[-1] / v[-2] - 1) * 100
    return dict(base, value=round(v[-1], 5), change=None if change is None else round(change, 3),
                change_kind="pt" if en_points else "pct", asof=dates[-1],
                spark=[round(x, 5) for x in v[-SPARK_DAYS:]], available=True)


def main() -> int:
    print("Téléchargement du tableau de bord…")
    # CoinGecko ne donne que la valeur du jour : pas de variation ni de courbe.
    try:
        cg = src.coingecko_global()
        aujourdhui = dt.datetime.now(src.UTC).strftime("%Y-%m-%d")
        crypto = {"btc_dominance": {aujourdhui: cg["btc_dominance"]},
                  "total_mcap": {aujourdhui: cg["total_mcap"] / 1e12}}
    except Exception as exc:  # noqa: BLE001
        print(f"  [PANNE] CoinGecko : {exc}")
        crypto = {}

    def un(meta: dict) -> dict:
        try:
            serie = crypto.get(meta["code"]) if meta["src"] == "cg" else charger(meta)
        except Exception as exc:  # noqa: BLE001 — un indicateur en panne ne bloque pas les autres
            print(f"  [PANNE] {meta['name']} : {exc}")
            serie = None
        return bloc(meta, serie)

    with ThreadPoolExecutor(4) as ex:
        indicateurs = list(ex.map(un, CATALOG))

    manquants = [i["name"] for i in indicateurs if not i["available"]]
    res = dict(genere_le=dt.datetime.now(src.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), missing=manquants,
               categories=[dict(key=k, name=n, desc=d) for k, n, d in CATEGORIES], indicators=indicateurs)
    os.makedirs(os.path.dirname(SORTIE), exist_ok=True)
    tmp = SORTIE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(PREFIXE + json.dumps(res, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + ";\n")
    os.replace(tmp, SORTIE)
    print(f"✓ {len(indicateurs) - len(manquants)}/{len(indicateurs)} indicateurs à jour."
          + (f" Manquants : {', '.join(manquants)}." if manquants else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
