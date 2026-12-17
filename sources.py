#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Météo des Marchés — récupération des données.
=============================================

Toutes les sources sont publiques, gratuites et sans clé d'API. Chaque fonction
renvoie un dictionnaire {"AAAA-MM-JJ": valeur} trié par date, ou lève SourceErreur.

Aucune librairie à installer : on utilise Python et `curl` (présents sur Mac et
sur les serveurs de GitHub). Si Yahoo refuse l'accès direct et que `yfinance` est
installé, on l'utilise en secours.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
import subprocess
import time
from zoneinfo import ZoneInfo

UTC = dt.timezone.utc
NEW_YORK = ZoneInfo("America/New_York")


class SourceErreur(Exception):
    """Une source n'a pas répondu, ou a répondu quelque chose d'inutilisable."""


# ---------------------------------------------------------------------------
# TÉLÉCHARGEMENT
# ---------------------------------------------------------------------------

def telecharger(url: str, navigateur: bool = False, essais: int = 3) -> str:
    """Télécharge une page avec curl. Réessaie en cas d'échec."""
    cmd = ["curl", "-sSL", "--compressed", "-m", "40", "-w", "\n%{http_code}"]
    if navigateur:
        cmd += ["-A", "Mozilla/5.0"]
    erreur = ""
    for n in range(essais):
        if n:
            time.sleep(2 * n)
        r = subprocess.run(cmd + [url], capture_output=True, text=True)
        corps, _, code = r.stdout.rpartition("\n")
        if r.returncode == 0 and code == "200" and corps.strip():
            return corps
        erreur = r.stderr.strip() or f"réponse HTTP {code}"
    raise SourceErreur(f"{url.split('/')[2]} : {erreur}")


def _verifie(serie: dict, nom: str) -> dict:
    if not serie:
        raise SourceErreur(f"{nom} : aucune donnée")
    return dict(sorted(serie.items()))


# ---------------------------------------------------------------------------
# SOURCES
# ---------------------------------------------------------------------------

_cache_yahoo: dict = {}


def yahoo(ticker: str, debut: str = "2014-06-01", ajuste: bool = False) -> dict:
    """Cours de clôture quotidiens Yahoo Finance.

    ajuste=True : cours corrigés des dividendes (nécessaire pour comparer des ETF).
    Pour les actions, indices et ETF, la séance en cours est écartée : on ne garde
    que des clôtures.
    """
    cle = (ticker, debut)
    if cle not in _cache_yahoo:
        try:
            _cache_yahoo[cle] = _yahoo_direct(ticker, debut)
        except SourceErreur as err:
            _cache_yahoo[cle] = _yahoo_secours(ticker, debut, err)
    return dict(_cache_yahoo[cle][1 if ajuste else 0])


def _yahoo_direct(ticker: str, debut: str) -> tuple[dict, dict]:
    p1 = int(dt.datetime.fromisoformat(debut).replace(tzinfo=UTC).timestamp())
    p2 = int(time.time()) + 86400
    erreur = None
    for hote in ("query1", "query2"):
        url = (f"https://{hote}.finance.yahoo.com/v8/finance/chart/"
               f"{ticker.replace('^', '%5E')}?period1={p1}&period2={p2}&interval=1d")
        try:
            res = json.loads(telecharger(url, navigateur=True, essais=2))["chart"]["result"][0]
            break
        except (SourceErreur, KeyError, IndexError, TypeError, ValueError) as exc:
            erreur = exc
    else:
        raise SourceErreur(f"Yahoo {ticker} : {erreur}")

    meta = res["meta"]
    fuseau = ZoneInfo(meta["exchangeTimezoneName"])
    brut = res["indicators"]["quote"][0].get("close") or []
    adj = (res["indicators"].get("adjclose") or [{}])[0].get("adjclose") or brut
    clot, clot_adj = {}, {}
    for ts, c, a in zip(res.get("timestamp") or [], brut, adj):
        if c is None:
            continue
        jour = dt.datetime.fromtimestamp(ts, fuseau).strftime("%Y-%m-%d")
        clot[jour], clot_adj[jour] = float(c), float(a if a is not None else c)

    # Séance encore ouverte -> on retire la valeur provisoire du jour.
    if meta.get("instrumentType") in ("INDEX", "EQUITY", "ETF"):
        fin = meta.get("currentTradingPeriod", {}).get("regular", {}).get("end")
        if fin and time.time() < fin:
            jour = dt.datetime.fromtimestamp(fin, fuseau).strftime("%Y-%m-%d")
            clot.pop(jour, None)
            clot_adj.pop(jour, None)
    return _verifie(clot, f"Yahoo {ticker}"), _verifie(clot_adj, f"Yahoo {ticker}")


def _yahoo_secours(ticker: str, debut: str, err: Exception) -> tuple[dict, dict]:
    try:
        import yfinance
    except ImportError:
        raise err
    try:
        h = yfinance.Ticker(ticker).history(start=debut, auto_adjust=False)
        jours = [d.strftime("%Y-%m-%d") for d in h.index]
        clot = {j: float(v) for j, v in zip(jours, h["Close"]) if v == v}
        adj = {j: float(v) for j, v in zip(jours, h["Adj Close"]) if v == v}
    except Exception as exc:  # noqa: BLE001 — yfinance lève des erreurs très variées
        raise SourceErreur(f"Yahoo {ticker} : {err} ; yfinance : {exc}")
    # Même règle que l'accès direct : pas de séance américaine en cours.
    ny = dt.datetime.now(NEW_YORK)
    if not ticker.endswith(("=X", "=F", "-USD")) and (ny.hour, ny.minute) < (16, 15):
        clot.pop(ny.strftime("%Y-%m-%d"), None)
        adj.pop(ny.strftime("%Y-%m-%d"), None)
    return _verifie(clot, f"yfinance {ticker}"), _verifie(adj, f"yfinance {ticker}")


def fred(code: str, debut: str = "2014-06-01") -> dict:
    """Série officielle de la Réserve fédérale de St. Louis (FRED)."""
    txt = telecharger(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={code}&cosd={debut}")
    lignes = list(csv.reader(io.StringIO(txt)))
    if not lignes or len(lignes[0]) != 2:
        raise SourceErreur(f"FRED {code} : format inattendu")
    return _verifie({d: float(v) for d, v in lignes[1:] if v not in ("", ".")}, f"FRED {code}")


def cboe_vix() -> dict:
    """VIX officiel, publié par le Cboe (la Bourse qui le calcule)."""
    txt = telecharger("https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv")
    out = {}
    for r in csv.DictReader(io.StringIO(txt)):
        m, j, a = r["DATE"].split("/")
        out[f"{a}-{m}-{j}"] = float(r["CLOSE"])
    return _verifie(out, "Cboe VIX")


def tresor_10ans() -> dict:
    """Taux à 10 ans officiel du Trésor américain (année en cours et précédente)."""
    an = dt.datetime.now(NEW_YORK).year
    out = {}
    for a in (an - 1, an):
        try:
            txt = telecharger(
                "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
                f"daily-treasury-rates.csv/{a}/all?type=daily_treasury_yield_curve"
                f"&field_tdr_date_value={a}&page&_format=csv")
        except SourceErreur:
            if a == an:
                raise
            continue
        for r in csv.DictReader(io.StringIO(txt)):
            if r.get("10 Yr"):
                m, j, y = r["Date"].split("/")
                out[f"{y}-{m}-{j}"] = float(r["10 Yr"])
    return _verifie(out, "Trésor US 10 ans")


def dollar_bce() -> dict:
    """Indice dollar (DXY) recalculé avec les taux de change officiels de la BCE.

    C'est la formule publique de l'indice : un panier de 6 devises.
    Les cours BCE sont relevés à 14h15, d'où un petit écart avec la clôture US.
    """
    debut = (dt.date.today() - dt.timedelta(days=120)).isoformat()
    txt = telecharger("https://data-api.ecb.europa.eu/service/data/EXR/"
                      f"D.USD+JPY+GBP+CAD+SEK+CHF.EUR.SP00.A?startPeriod={debut}&format=csvdata")
    fx: dict = {}
    for r in csv.DictReader(io.StringIO(txt)):
        if r["OBS_VALUE"]:
            fx.setdefault(r["TIME_PERIOD"], {})[r["CURRENCY"]] = float(r["OBS_VALUE"])
    out = {}
    for jour, v in fx.items():
        if len(v) == 6:
            usd = v["USD"]
            out[jour] = (50.14348112 * usd ** -0.576 * (v["JPY"] / usd) ** 0.136
                         * (usd / v["GBP"]) ** -0.119 * (v["CAD"] / usd) ** 0.091
                         * (v["SEK"] / usd) ** 0.042 * (v["CHF"] / usd) ** 0.036)
    return _verifie(out, "BCE dollar")


def bitcoin_coinbase() -> dict:
    """Bitcoin en dollars sur Coinbase (300 derniers jours)."""
    d = json.loads(telecharger(
        "https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=86400"))
    return _verifie({dt.datetime.fromtimestamp(x[0], UTC).strftime("%Y-%m-%d"): float(x[4])
                     for x in d}, "Coinbase")


def bitcoin_kraken() -> dict:
    """Bitcoin en dollars sur Kraken (720 derniers jours)."""
    d = json.loads(telecharger("https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=1440"))
    if d.get("error"):
        raise SourceErreur(f"Kraken : {d['error']}")
    return _verifie({dt.datetime.fromtimestamp(x[0], UTC).strftime("%Y-%m-%d"): float(x[4])
                     for x in d["result"]["XXBTZUSD"]}, "Kraken")


def coingecko_global() -> dict:
    """Dominance du Bitcoin (%) et capitalisation crypto totale ($)."""
    d = json.loads(telecharger("https://api.coingecko.com/api/v3/global"))["data"]
    return {"btc_dominance": float(d["market_cap_percentage"]["btc"]),
            "total_mcap": float(d["total_market_cap"]["usd"])}
