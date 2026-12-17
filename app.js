/* =========================================================================
   Météo des Marchés — affichage
   Lit window.BAROMETRE (barometre.py) et window.TABLEAU (dashboard.py).
   Aucune dépendance : la page s'ouvre par double-clic ou en ligne.
   ========================================================================= */

"use strict";

// Mêmes couleurs que styles.css.
const C = { off: "#ff5d61", mid: "#8592a5", on: "#2fcf92", fg: "#e8eef6", muted: "#9aa6b6", dim: "#8592a5", bg: "#0a0d12", panel: "#111723", grid: "#212b3b" };
const ETATS = {
  off: { titre: "Risk-off", court: "Risk-off", couleur: C.off },
  mixte: { titre: "Mitigé", court: "Mitigé", couleur: C.fg },
  on: { titre: "Risk-on", court: "Risk-on", couleur: C.on },
};
const $ = (sel) => document.querySelector(sel);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const pluriel = (n, mot) => `${n} ${mot}${n > 1 ? "s" : ""}`;

// ----- formats ----------------------------------------------------------
const MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const MOIS_LONGS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"];
const JOURS = ["dimanche", "lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi"];
const nb = (x, d) => x.toLocaleString("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d });
const signe = (x, d) => (x > 0 ? "+" : x < 0 ? "−" : "") + nb(Math.abs(x), d);
function dateCourte(iso) { const [, m, j] = iso.split("-"); return `${+j} ${MOIS[m - 1]}`; }
function dateMoyenne(iso) { return `${dateCourte(iso)} ${iso.slice(0, 4)}`; }
function dateLongue(iso) {
  const [a, m, j] = iso.split("-").map(Number);
  return `${JOURS[new Date(Date.UTC(a, m - 1, j)).getUTCDay()]} ${j === 1 ? "1er" : j} ${MOIS_LONGS[m - 1]} ${a}`;
}
function fmtVar(s, v) {
  if (s.mode === "pct") return signe(v, 1) + " %";
  return signe(v, s.cle === "taux" ? 2 : 1) + " pt";
}
function fmtNiveau(s) {
  switch (s.fmt) {
    case "pts": return nb(s.valeur, 0) + " points";
    case "usd": return nb(s.valeur, 0) + " $";
    case "pct": return nb(s.valeur, 2) + " %";
    default: return nb(s.valeur, 1);
  }
}

// =========================================================================
//  FRAÎCHEUR : combien de jours de bourse manquent ?
// =========================================================================
// Compte les jours ouvrés terminés à New York depuis la dernière donnée. Un seul
// jour manquant peut être un jour férié ou une mise à jour en cours. À partir de
// deux, on ne montre plus de verdict.
function joursManquants(dateSeance, maintenant = new Date()) {
  const p = Object.fromEntries(new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", hourCycle: "h23",
  }).formatToParts(maintenant).map((x) => [x.type, x.value]));
  const fin = new Date(Date.UTC(+p.year, p.month - 1, +p.day));
  if (+p.hour < 19) fin.setUTCDate(fin.getUTCDate() - 1);
  const j = new Date(dateSeance + "T00:00:00Z");
  let n = 0;
  for (j.setUTCDate(j.getUTCDate() + 1); j <= fin; j.setUTCDate(j.getUTCDate() + 1)) {
    if (j.getUTCDay() % 6 !== 0) n++;
  }
  return n;
}

// =========================================================================
//  BAROMÈTRE
// =========================================================================
function initBarometre() {
  const d = window.BAROMETRE;
  const local = location.protocol === "file:";
  const relance = local
    ? "Double-clique sur « Mettre à jour.command » dans le dossier du projet."
    : "Vérifie l'onglet Actions du dépôt GitHub : la mise à jour automatique n'a pas dû tourner.";

  if (!d) {
    sansVerdict("Données introuvables", "Le fichier data/barometre.js manque. " + relance);
    ["#signaux", "#historique"].forEach((s) => { $(s).hidden = true; });
    return;
  }

  const perime = d.date_seance && joursManquants(d.date_seance) >= 2;
  if (d.date_seance) $("#date-seance").textContent = "Clôture du " + dateLongue(d.date_seance);

  if (d.statut !== "ok") {
    const raisons = d.problemes.map((p) => `${p.nom} : ${p.raison}`).join(". ");
    sansVerdict("Pas de verdict fiable aujourd'hui", `${raisons}. Je préfère ne rien annoncer plutôt qu'un chiffre douteux.`);
  } else if (perime) {
    sansVerdict("Données trop anciennes", `La dernière clôture connue date du ${dateLongue(d.date_seance)}. ${relance}`);
  } else {
    verdict(d);
  }

  $("#cards").innerHTML = d.signaux.map((s) => carte(s)).join("");
  if (!d.signaux.length) $("#signaux").hidden = true;
  if (d.historique && d.historique.length) {
    initHistorique(d);
    tableCrises(d.crises);
    tableDerniers(d.historique);
  } else {
    $("#historique").hidden = true;
  }
  limites(d.stats);
  const g = new Date(d.genere_le);
  $("#genere").textContent = "Calculé le " + g.toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" }) +
    " à " + g.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }) + ".";
}

function sansVerdict(titre, texte) {
  jauge(null);
  $("#verdict").textContent = titre;
  $("#compte").innerHTML = "";
  const a = $("#alerte");
  a.hidden = false;
  a.textContent = texte;
}

function verdict(d) {
  const e = ETATS[d.etat];
  const h = $("#verdict");
  h.textContent = e.titre;
  h.style.color = e.couleur;
  $("#phrase").textContent = d.phrase;
  jauge(d.solde, e.couleur);

  const [n, quoi] = d.etat === "on" ? [d.verts, "au vert"] : [d.rouges, "au rouge"];
  $("#compte").innerHTML = `<b>${n}</b> ${n > 1 ? "signaux" : "signal"} sur 6 ${quoi}`;

  if (d.stress) {
    const s = $("#stress");
    s.hidden = false;
    s.innerHTML = `<b>${esc(d.stress.nom)}</b>${esc(d.stress.texte)}`;
  }
  const diff = d.rouges - d.veille.rouges;
  const stats = [
    ["Dans cet état depuis", `le ${dateCourte(d.depuis)}`, pluriel(d.depuis_seances, "jour") + " de bourse"],
    ["La veille", pluriel(d.veille.rouges, "rouge") + " sur 6",
      diff === 0 ? "pas de changement" : `${pluriel(Math.abs(diff), "rouge")} de ${diff > 0 ? "plus" : "moins"} aujourd'hui`],
  ];
  $("#stats").innerHTML = stats.map(([k, v, n2]) =>
    `<div class="stat"><dt>${k}</dt><dd>${v}<small>${n2}</small></dd></div>`).join("");
  confiance(d.signaux);
}

function confiance(signaux) {
  const doute = signaux.filter((s) => s.controle.statut !== "ok").map((s) => s.nom);
  const p = $("#confiance");
  p.classList.toggle("ko", doute.length > 0);
  p.textContent = doute.length
    ? `${6 - doute.length} chiffres sur 6 confirmés par une deuxième source. Non confirmé : ${doute.join(", ")}.`
    : "✓ Les 6 chiffres sont confirmés par une deuxième source.";
}

// ----- jauge : à gauche la peur, à droite l'appétit ----------------------
const G = { cx: 200, cy: 196, r: 162, th: 22 };
const position = (solde) => (solde < 0 ? solde / 6 : solde / 5);        // -1 … +1 (5 verts maximum)
const point = (r, x) => {
  const a = ((90 - x * 90) * Math.PI) / 180;
  return [(G.cx + r * Math.cos(a)).toFixed(2), (G.cy - r * Math.sin(a)).toFixed(2)];
};
function jauge(solde, couleur) {
  const actif = solde == null ? -1 : solde <= -3 ? 0 : solde >= 3 ? 2 : 1;
  const b1 = position(-2.5), b2 = position(2.5), j = 0.008;
  const zones = [[-1, b1 - j, C.off], [b1 + j, b2 - j, C.mid], [b2 + j, 1, C.on]];
  const arcs = zones.map(([a, b, c], i) => {
    const [x0, y0] = point(G.r, a), [x1, y1] = point(G.r, b);
    return `<path d="M${x0} ${y0}A${G.r} ${G.r} 0 0 1 ${x1} ${y1}" fill="none" stroke="${c}" stroke-width="${G.th}" opacity="${i === actif ? 1 : 0.25}"/>`;
  }).join("");
  const txt = (x, ancre, t) => `<text x="${x}" y="${G.cy + 26}" text-anchor="${ancre}" class="g-lab">${t}</text>`;
  const aiguille = solde == null ? "" :
    `<g id="aiguille"><line x1="${G.cx}" y1="${G.cy}" x2="${G.cx}" y2="${G.cy - G.r + 26}" stroke="${couleur}" stroke-width="5" stroke-linecap="round"/></g>
     <circle cx="${G.cx}" cy="${G.cy}" r="10" fill="${C.bg}" stroke="${couleur}" stroke-width="4"/>`;
  const label = solde == null ? "Jauge sans verdict" : `Jauge : solde de ${solde} sur une échelle de -6 (peur) à +5 (appétit)`;
  $("#gauge").innerHTML = `<svg viewBox="0 0 400 230" role="img" aria-label="${label}">${arcs}${aiguille}${txt(26, "start", "Peur")}${txt(374, "end", "Appétit")}</svg>`;
  if (solde == null) return;

  const g = $("#aiguille"), cible = position(solde) * 90;
  const poser = (deg) => g.setAttribute("transform", `rotate(${deg.toFixed(2)} ${G.cx} ${G.cy})`);
  poser(cible);                                    // position juste même sans animation
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const t0 = performance.now();
  requestAnimationFrame(function pas(t) {
    const k = Math.min(1, Math.max(0, (t - t0) / 900));
    poser(cible * (1 - Math.pow(1 - k, 3)));
    if (k < 1) requestAnimationFrame(pas);
  });
}

// =========================================================================
//  CARTES DES SIGNAUX
// =========================================================================
const TAGS = { "-1": ["Rouge", "rouge", "▼"], 0: ["Gris", "gris", "■"], 1: ["Vert", "vert", "▲"] };

function carte(s) {
  if (s.valeur == null) {
    return `<article class="card absent"><div class="card-top"><div><h3 class="card-name">${esc(s.nom)}</h3><div class="card-tickers">${esc(s.detail)}</div></div></div>
      <p class="card-meaning">Source en panne. Aucune valeur affichée.</p></article>`;
  }
  const [mot, cls] = s.couleur == null ? ["Refusé", "gris"] : TAGS[s.couleur];
  const niveau = s.cle === "credit"
    ? (s.controle.valeur != null ? `Écart de crédit officiel : ${nb(s.controle.valeur, 2)} % (${signe(s.controle.ecart, 2)} pt)` : "")
    : `${fmtNiveau(s)} le ${dateCourte(s.date)}`;
  return `<article class="card ${cls}">
    <div class="card-top">
      <div><h3 class="card-name">${esc(s.nom)}</h3><div class="card-tickers">${esc(s.detail)}</div></div>
      <span class="tag ${cls}">${mot}</span>
    </div>
    <div class="card-sub"><span class="n">${fmtVar(s, s.var20)}</span><span class="n2">sur 1 mois</span></div>
    ${courbe(s)}
    <p class="card-level">${niveau}<br>Sur 5 jours : ${fmtVar(s, s.var5)}</p>
    <p class="card-meaning">${esc(s.explication)}</p>
    <p class="card-rule">${esc(s.regle)}.</p>
    ${controle(s.controle)}
  </article>`;
}

function controle(c) {
  if (c.statut === "ok") return `<p class="check ok">✓ Confirmé par : ${esc(c.source)}, ${dateCourte(c.date)}</p>`;
  if (c.statut === "contradiction") return `<p class="check ko">✕ Contredit par : ${esc(c.source)}. Chiffre refusé.</p>`;
  return `<p class="check ko">Deuxième source en panne : chiffre non confirmé aujourd'hui</p>`;
}

// Mini-courbe de 60 jours ; la partie des 20 derniers jours, celle qui compte, est en clair.
function courbe(s) {
  const v = s.serie, W = 240, H = 48, p = 5, n = v.length;
  const lo = Math.min(...v), ec = Math.max(...v) - lo || 1;
  const pts = v.map((y, i) => `${((i / (n - 1)) * (W - 2 * p) + p).toFixed(1)},${(H - p - ((y - lo) / ec) * (H - 2 * p)).toFixed(1)}`);
  const c = s.couleur === -1 ? C.off : s.couleur === 1 ? C.on : C.fg;
  const [fx, fy] = pts[n - 1].split(",");
  return `<svg class="spark" viewBox="0 0 ${W} ${H}" aria-hidden="true">
    <polyline points="${pts.slice(0, n - 20).join(" ")}" fill="none" stroke="${C.mid}" stroke-opacity=".55" stroke-width="1.5" stroke-linejoin="round"/>
    <polyline points="${pts.slice(n - 21).join(" ")}" fill="none" stroke="${c}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
    <circle cx="${fx}" cy="${fy}" r="4" fill="${c}" stroke="${C.panel}" stroke-width="2"/></svg>`;
}

// =========================================================================
//  HISTORIQUE
// =========================================================================
const PERIODES = [["6 mois", 126], ["1 an", 252], ["5 ans", 1260], ["Depuis 2015", Infinity]];
const etatDe = (solde) => (solde <= -3 ? "off" : solde >= 3 ? "on" : "mixte");
const COUL_ETAT = { off: C.off, mixte: C.mid, on: C.on };

function initHistorique(d) {
  const box = $("#chart"), chips = $("#periodes");
  let choix = 1;
  const dessiner = () => graphique(box, d.historique.slice(-Math.min(d.historique.length, PERIODES[choix][1])));
  chips.innerHTML = PERIODES.map(([nom], i) => `<button type="button" class="chip" data-i="${i}">${nom}</button>`).join("");
  const maj = () => chips.querySelectorAll(".chip").forEach((b, i) => {
    b.classList.toggle("active", i === choix);
    b.setAttribute("aria-pressed", i === choix);
  });
  chips.addEventListener("click", (e) => {
    const b = e.target.closest(".chip");
    if (b) { choix = +b.dataset.i; maj(); dessiner(); }
  });
  maj();
  let largeur = 0;
  new ResizeObserver(() => {
    if (box.clientWidth !== largeur) { largeur = box.clientWidth; dessiner(); }
  }).observe(box);
}

function graphique(box, h) {
  const W = box.clientWidth, H = box.clientHeight;
  if (!W) return;
  const m = { g: 8, d: 52, h: 10, b: 46 }, n = h.length, strip = 8;
  const x = (i) => m.g + (i / (n - 1)) * (W - m.g - m.d);
  const prix = h.map((p) => p[1]);
  const pasY = joliPas((Math.max(...prix) - Math.min(...prix)) / 4);
  const y0 = Math.floor(Math.min(...prix) / pasY) * pasY, y1 = Math.ceil(Math.max(...prix) / pasY) * pasY;
  const bas = H - m.b;
  const y = (v) => bas - ((v - y0) / (y1 - y0)) * (bas - m.h);

  let grille = "";
  for (let v = y0; v <= y1 + 1e-6; v += pasY) {
    grille += `<line x1="${m.g}" x2="${W - m.d}" y1="${y(v)}" y2="${y(v)}" stroke="${C.grid}"/><text x="${W - m.d + 8}" y="${y(v) + 4}" class="ax">${nb(v, 0)}</text>`;
  }
  // Regroupe les jours consécutifs dans le même état.
  let bandes = "", bande = "", a = 0;
  const demi = (W - m.g - m.d) / (n - 1) / 2;
  for (let i = 1; i <= n; i++) {
    if (i < n && etatDe(h[i][2]) === etatDe(h[a][2])) continue;
    const e = etatDe(h[a][2]), xa = Math.max(m.g, x(a) - demi), l = Math.min(W - m.d, x(i - 1) + demi) - xa;
    if (e === "off") bandes += `<rect x="${xa.toFixed(1)}" y="${m.h}" width="${l.toFixed(1)}" height="${bas - m.h}" fill="${C.off}" opacity=".2"/>`;
    bande += `<rect x="${xa.toFixed(1)}" y="${bas + 6}" width="${l.toFixed(1)}" height="${strip}" fill="${COUL_ETAT[e]}" opacity="${e === "mixte" ? 0.35 : 1}"/>`;
    a = i;
  }
  // Dates : un repère par an sur les longues périodes, sinon par mois.
  let dates = "", dernier = -99;
  const parAn = n > 400;
  for (let i = 1; i < n; i++) {
    const [j, av] = [h[i][0], h[i - 1][0]];
    const neuf = parAn ? j.slice(0, 4) !== av.slice(0, 4) : j.slice(0, 7) !== av.slice(0, 7);
    if (!neuf || x(i) - dernier < 58 || x(i) < m.g + 34 || x(i) > W - m.d - 16) continue;
    dernier = x(i);
    const lab = parAn ? j.slice(0, 4) : MOIS[+j.slice(5, 7) - 1] + (j.slice(5, 7) === "01" ? " " + j.slice(0, 4) : "");
    dates += `<text x="${x(i).toFixed(1)}" y="${H - 8}" text-anchor="middle" class="ax">${lab}</text>`;
  }
  const ligne = h.map((p, i) => `${x(i).toFixed(1)},${y(p[1]).toFixed(1)}`).join(" ");
  box.innerHTML = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">${grille}${bandes}
      <polyline points="${ligne}" fill="none" stroke="${C.fg}" stroke-width="${n > 1500 ? 1.5 : 2}" stroke-linejoin="round"/>${bande}${dates}
      <g class="curseur" visibility="hidden"><line y1="${m.h}" y2="${bas + 6 + strip}" stroke="${C.muted}"/><circle r="5" fill="${C.fg}" stroke="${C.panel}" stroke-width="2"/></g>
    </svg><div class="bulle" hidden></div>`;

  const cur = box.querySelector(".curseur"), bulle = box.querySelector(".bulle");
  let actif = n - 1;
  const montrer = (i) => {
    actif = Math.max(0, Math.min(n - 1, i));
    const [j, px, solde, rouges] = h[actif], e = etatDe(solde), cx = x(actif);
    cur.setAttribute("visibility", "visible");
    const l = cur.querySelector("line"); l.setAttribute("x1", cx); l.setAttribute("x2", cx);
    const c = cur.querySelector("circle"); c.setAttribute("cx", cx); c.setAttribute("cy", y(px));
    bulle.hidden = false;
    bulle.innerHTML = `<span>${dateMoyenne(j)}</span><b><i style="background:${COUL_ETAT[e]}"></i>${ETATS[e].court}</b><span>${pluriel(rouges, "rouge")}, ${pluriel(solde + rouges, "vert")}</span><span>S&amp;P 500 : ${nb(px, 0)}</span>`;
    const lb = bulle.offsetWidth;
    bulle.style.left = (cx + 14 + lb > W ? cx - lb - 14 : cx + 14) + "px";
  };
  const cacher = () => { cur.setAttribute("visibility", "hidden"); bulle.hidden = true; };
  box.onpointermove = box.onpointerdown = (ev) => {
    const px = ev.clientX - box.getBoundingClientRect().left;
    montrer(Math.round(((px - m.g) / (W - m.g - m.d)) * (n - 1)));
  };
  box.onpointerleave = cacher;
  box.onblur = cacher;
  box.onkeydown = (ev) => {
    const pas = { ArrowLeft: -1, ArrowRight: 1 }[ev.key];
    if (pas) { ev.preventDefault(); montrer(actif + (bulle.hidden ? 0 : pas * (ev.shiftKey ? 20 : 1))); }
  };
}
function joliPas(brut) {
  const p = 10 ** Math.floor(Math.log10(brut));
  return [1, 2, 5, 10].find((k) => k * p >= brut) * p;
}

function tableCrises(crises) {
  $("#crises").innerHTML = `<thead><tr><th>Période</th><th class="num">Chute du S&amp;P</th><th class="num">Pic de rouges</th><th class="num">Jours en risk-off</th></tr></thead><tbody>` +
    crises.map((c) => `<tr><td>${esc(c.nom)}</td><td class="num">${signe(c.chute, 0)} %</td><td class="num">${c.rouges} sur 6</td><td class="num">${c.seances_off} sur ${c.seances}</td></tr>`).join("") + "</tbody>";
}
function tableDerniers(h) {
  $("#derniers").innerHTML = `<thead><tr><th>Jour</th><th>État</th><th class="num">Rouges</th><th class="num">Verts</th><th class="num">S&amp;P 500</th></tr></thead><tbody>` +
    h.slice(-10).reverse().map(([j, px, solde, r]) => {
      const e = etatDe(solde);
      return `<tr><td>${dateCourte(j)}</td><td><i class="pip" style="background:${COUL_ETAT[e]}"></i>${ETATS[e].court}</td><td class="num">${r}</td><td class="num">${solde + r}</td><td class="num">${nb(px, 0)}</td></tr>`;
    }).join("") + "</tbody>";
}

function limites(s) {
  const li = [];
  if (s) {
    li.push(`<strong>Il décrit, il ne prédit pas.</strong> Depuis ${s.depuis.slice(0, 4)}, le mois qui suit un jour de risk-off, le S&amp;P 500 fait ${signe(s.apres_off, 1)} % en moyenne, contre ${signe(s.apres_tout, 1)} % un jour quelconque. Ce n'est donc pas un signal pour acheter ou vendre.`);
    li.push(`<strong>Il peut rater une chute.</strong> Quand le S&amp;P 500 perd 5 % ou plus en un mois, il est en risk-off dans ${s.detection} % des cas, pas 100 %.`);
  }
  li.push("<strong>Il réagit avec un peu de retard.</strong> Il compare à il y a un mois : un choc d'un seul jour peut ne pas suffire à le faire basculer.");
  li.push("<strong>Les seuils sont un choix.</strong> 2 % pour les actions ou 5 % pour le Bitcoin sont raisonnables, mais pas des vérités.");
  $("#limites").innerHTML = li.map((t) => `<li>${t}</li>`).join("");
}

// =========================================================================
//  TABLEAU DE BORD
// =========================================================================
const DASH = { data: null, cat: "all", q: "" };

function initDashboard() {
  DASH.data = window.TABLEAU;
  if (!DASH.data) {
    $("#dash-groups").innerHTML = `<p class="dash-empty">Tableau de bord indisponible : le fichier <code>data/tableau.js</code> est introuvable.</p>`;
    return;
  }
  renderDashboard();
}

function renderDashboard() {
  const d = DASH.data;
  if (d.missing.length) {
    const n = $("#dash-note");
    n.hidden = false;
    n.textContent = "Indisponible aujourd'hui : " + d.missing.join(", ") + ".";
  }

  // Puces de catégories
  const chips = $("#dash-chips");
  const cats = [{ key: "all", name: "Tout" }].concat(d.categories);
  chips.innerHTML = cats.map((c) =>
    `<button class="chip${c.key === DASH.cat ? " active" : ""}" data-cat="${c.key}">${c.name}</button>`
  ).join("");
  chips.querySelectorAll(".chip").forEach((b) =>
    b.addEventListener("click", () => { DASH.cat = b.dataset.cat; drawGroups(); }));

  // Recherche
  const search = $("#dash-search");
  search.addEventListener("input", () => { DASH.q = search.value.trim().toLowerCase(); drawGroups(); });

  drawGroups();
}

function matchQuery(ind) {
  if (!DASH.q) return true;
  return (ind.name + " " + ind.id + " " + (ind.meaning || "")).toLowerCase().includes(DASH.q);
}

function drawGroups() {
  const d = DASH.data;
  const wrap = $("#dash-groups");
  const empty = $("#dash-empty");

  // Puce active
  $("#dash-chips").querySelectorAll(".chip").forEach((b) =>
    b.classList.toggle("active", b.dataset.cat === DASH.cat));

  // Quelles catégories afficher
  let groups;
  if (DASH.cat === "all") {
    // « L'essentiel » (featured) puis chaque catégorie réelle
    const featured = d.indicators.filter((i) => i.featured && matchQuery(i));
    groups = [];
    if (featured.length) groups.push({ key: "essentiel", meta: d.categories[0], items: featured });
    d.categories.filter((c) => c.key !== "essentiel").forEach((c) => {
      const items = d.indicators.filter((i) => i.cat === c.key && matchQuery(i));
      if (items.length) groups.push({ key: c.key, meta: c, items });
    });
  } else if (DASH.cat === "essentiel") {
    const items = d.indicators.filter((i) => i.featured && matchQuery(i));
    groups = items.length ? [{ key: "essentiel", meta: d.categories[0], items }] : [];
  } else {
    const c = d.categories.find((x) => x.key === DASH.cat);
    const items = d.indicators.filter((i) => i.cat === DASH.cat && matchQuery(i));
    groups = items.length ? [{ key: c.key, meta: c, items }] : [];
  }

  empty.hidden = groups.length > 0;
  wrap.innerHTML = groups.map((g) =>
    `<div class="dash-group">
       <div class="dash-group-head">
         <h3>${g.meta.name}</h3>
         <p>${g.meta.desc || ""}</p>
       </div>
       <div class="dash-grid">${g.items.map(tile).join("")}</div>
     </div>`
  ).join("");
}

// ----- un carreau d'indicateur -----
function tile(ind) {
  const col = changeColor(ind);
  const val = ind.available ? fmtValue(ind.value, ind.fmt) : "—";
  const chg = ind.available ? fmtChange(ind) : "";
  const arrow = ind.change == null ? "" : ind.change > 0 ? "▲" : ind.change < 0 ? "▼" : "—";
  return `<article class="tile${ind.available ? "" : " unavailable"}" title="Source : ${esc(ind.source)}">
      <div class="tile-head">
        <span class="tile-name">${ind.name}</span>
        <span class="tile-src">${ind.asof ? dateCourte(ind.asof) : ""}</span>
      </div>
      <div class="tile-row">
        <span class="tile-val">${val}</span>
        ${ind.available && ind.change != null
          ? `<span class="tile-chg" style="color:${col}">${arrow} ${chg}</span>` : ""}
      </div>
      ${tileSpark(ind.spark, col)}
      <p class="tile-meaning">${ind.meaning}</p>
    </article>`;
}

// couleur selon la direction ET le sens de l'indicateur (invert = hausse défavorable)
function changeColor(ind) {
  if (!ind.available || ind.change == null || Math.abs(ind.change) < 1e-9) return C.muted;
  const good = ind.invert ? ind.change < 0 : ind.change > 0;
  return good ? C.on : C.off;
}

function fmtValue(v, fmt) {
  if (v == null) return "—";
  const fr = (x, dmin, dmax) => x.toLocaleString("fr-FR", { minimumFractionDigits: dmin, maximumFractionDigits: dmax });
  switch (fmt) {
    case "pts":   return fr(v, 0, 0);
    case "pct":   return fr(v, 2, 2) + " %";
    case "tn":    return fr(v, 2, 2) + " T$";
    case "price": return "$" + fr(v, v >= 1000 ? 0 : 2, v >= 1000 ? 0 : 2);
    case "num":
      if (Math.abs(v) < 0.01) return fr(v, 4, 5);
      if (Math.abs(v) < 1)    return fr(v, 3, 3);
      return fr(v, 2, 2);
    default:      return fr(v, 2, 2);
  }
}

function fmtChange(ind) {
  const v = ind.change;
  if (v == null) return "";
  const s = (v > 0 ? "+" : "") + v.toLocaleString("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return ind.change_kind === "pt" ? s + " pt" : s + " %";
}

function tileSpark(series, color) {
  if (!series || series.length < 2) return `<div class="tile-spark"></div>`;
  const W = 150, H = 34, pad = 2;
  const n = series.length;
  const lo = Math.min(...series), hi = Math.max(...series);
  const span = hi - lo || 1;
  const xs = (i) => (i / (n - 1)) * W;
  const ys = (v) => H - pad - ((v - lo) / span) * (H - 2 * pad);
  const pts = series.map((v, i) => `${xs(i).toFixed(1)},${ys(v).toFixed(1)}`).join(" ");
  const area = `${xs(0).toFixed(1)},${H} ${pts} ${xs(n - 1).toFixed(1)},${H}`;
  return `<svg class="tile-spark" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true">
            <polygon points="${area}" fill="${color}" opacity="0.09"/>
            <polyline points="${pts}" fill="none" stroke="${color}" stroke-width="1.5" stroke-linejoin="round"/>
          </svg>`;
}

initBarometre();
initDashboard();
