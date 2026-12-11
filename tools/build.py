#!/usr/bin/env python3
"""word-bridge — baut den Vektorraum aus dem Apple-Wort-Embedding.

  python3 tools/build.py --stats     # nur messen (Vokabular, Abstände, Level)
  python3 tools/build.py             # data/vocab.js schreiben
  python3 tools/build.py --no-crawl  # tools/vocab.txt wiederverwenden

Der Wortschatz wächst aus tools/words.txt: crawl.swift läuft den Wortgraphen
ab, embed.swift holt die Vektoren. Danach wird normalisiert, das 3D-Layout
gerechnet und aus den Themengruppen ein kurzer Levelweg gesucht.
"""

import base64
import json
import os
import subprocess
import sys

import numpy as np

np.seterr(all="ignore")

# Spielregel: ein Schritt darf höchstens so weit sein. Der Browser liest den
# Wert aus den Daten und vergleicht nur — er sortiert und wählt nichts.
STEP_DIST = 0.65
# Wie viele Nachbarn der Crawl je Wort verfolgt (nur für die Vokabular-Ernte).
CRAWL_K = 30
INTRO_PAIR = ("Gasse", "Bahnhof")
# Die bisherigen Level bleiben beim Erweitern der Auswahl erhalten.
EXISTING_LEVELS = (
    ("Pilot", "Buchhalter"),
    ("Schlange", "Käfer"),
    ("Stein", "Flut"),
    ("Käfer", "Krähe"),
    INTRO_PAIR,
    ("Flöte", "Kunst"),
    ("Melodie", "Kunst"),
    ("Gasse", "Autobahn"),
    ("Foto", "Software"),
    ("Blitz", "Erdbeben"),
    ("reisen", "lesen"),
    ("Chemie", "Mikroskop"),
    ("Treppe", "Strom"),
    ("lügen", "staunen"),
)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SEEDS = os.path.join(HERE, "words.txt")
VOCAB_TXT = os.path.join(HERE, "vocab.txt")
CRAWL = os.path.join(HERE, "crawl.swift")
SWIFT = os.path.join(HERE, "embed.swift")


def read_seeds():
    """Liest die kuratierten Wörter und ihre Themengruppen aus words.txt.

    Die Themen sind die Kommentarzeilen „# --- Tiere“; sie liefern die Paare
    für die Level. Doppelte Wörter zählen nur einmal.
    """
    seeds, groups, seen = [], [], set()
    theme = "ohne thema"
    with open(SEEDS, encoding="utf-8") as f:
        for line in f:
            w = line.strip()
            if not w:
                continue
            if w.startswith("#"):
                if w.startswith("# ---"):
                    theme = w[5:].strip()
                    groups.append((theme, []))
                continue
            if w.lower() in seen:
                continue
            seen.add(w.lower())
            seeds.append(w)
            if not groups:
                groups.append((theme, []))
            groups[-1][1].append(w)
    return seeds, [(t, ws) for t, ws in groups if len(ws) >= 3]


def crawl_words():
    """Läuft den Wortgraphen ab und liefert das gefundene Vokabular."""
    proc = subprocess.run(
        ["swift", CRAWL, str(CRAWL_K), SEEDS],
        capture_output=True,
        text=True,
        cwd=HERE,
    )
    if proc.returncode != 0:
        sys.exit(proc.stderr)
    words = []
    for line in proc.stdout.splitlines():
        parts = line.split("\t")
        if parts and parts[0]:
            words.append(parts[0])
    # Alphabetisch sortieren: stabiler Datenstand über mehrere Läufe.
    words = sorted(set(words), key=lambda w: (w.lower(), w))
    with open(VOCAB_TXT, "w", encoding="utf-8") as f:
        f.write("\n".join(words) + "\n")
    print(f"crawl: {len(words)} wörter → tools/vocab.txt", file=sys.stderr)
    return words


def read_vocab():
    with open(VOCAB_TXT, encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]


def embed(words):
    proc = subprocess.run(
        ["swift", SWIFT, "vectors"],
        input="\n".join(words),
        capture_output=True,
        text=True,
        cwd=HERE,
    )
    if proc.returncode != 0:
        sys.exit(proc.stderr)
    found, vecs = [], {}
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        w, _, b64, maxabs = line.split("\t")
        raw = base64.b64decode(b64)
        v = np.frombuffer(raw, dtype=np.int8).astype(np.float32) * (float(maxabs) / 127.0)
        if np.linalg.norm(v) < 1.0:
            continue
        found.append(w)
        vecs[w] = v
    return found, vecs, proc.stderr.strip()


def unit(a):
    n = np.linalg.norm(a, axis=-1, keepdims=True)
    return a / np.maximum(n, 1e-9)


def pca(V, k=3):
    """3D-Lage je Wort: drei Hauptachsen, je auf Einheitsvarianz. Die Richtung
    vom Ziel aus ist damit stabil, die Länge kommt aus dem echten Abstand."""
    X = V - V.mean(axis=0, keepdims=True)
    U, S, Vt = np.linalg.svd(X, full_matrices=False)
    P = U[:, :k] * S[:k]
    return P / np.maximum(P.std(axis=0, keepdims=True), 1e-9)


def bfs(adj, src):
    n = len(adj)
    dist = [-1] * n
    prev = [-1] * n
    dist[src] = 0
    q = [src]
    for u in q:
        for v in adj[u]:
            if dist[v] < 0:
                dist[v] = dist[u] + 1
                prev[v] = u
                q.append(v)
    return dist, prev


def pick_levels(words, V, seeds, groups):
    """Levelpaare aus derselben Themengruppe, mit kurzem, bequemem Weg.

    Beide Wörter stehen in tools/words.txt, der Weg dazwischen läuft über
    ebenso alltägliche Wörter (Abstand ≤ STEP_DIST). Gesucht sind Paare,
    deren kürzester Weg wenige Brücken hat und dessen weiteste Brücke klar
    unter der Grenze liegt — den Übergang soll man erraten können.
    """
    index = {w.lower(): i for i, w in enumerate(words)}
    seed_words = [w for w in seeds if w.lower() in index]
    pos = {w.lower(): k for k, w in enumerate(seed_words)}
    VS = V[[index[w.lower()] for w in seed_words]]
    D = 1.0 - VS @ VS.T
    np.fill_diagonal(D, 1.0)
    m = len(seed_words)
    adj = [np.flatnonzero(D[i] <= STEP_DIST) for i in range(m)]

    # Kandidaten: gleiche Themengruppe, zwei oder drei Brücken.
    found = []
    for theme, members in groups:
        ks = [pos[w.lower()] for w in members if w.lower() in pos]
        for a in ks:
            dist, prev = bfs(adj, a)
            for b in ks:
                steps = dist[b]
                if steps < 2 or steps > 3 or D[a, b] < 0.72:
                    continue
                path, c = [], b
                while c != -1:
                    path.append(c)
                    c = prev[c]
                path.reverse()
                widest = max(float(D[path[k], path[k + 1]]) for k in range(len(path) - 1))
                if widest <= 0.60:
                    found.append((steps, widest, float(D[a, b]), theme, a, b))

    # Nach den bisherigen Leveln kommen zuerst neue Themen an die Reihe.
    found.sort(key=lambda r: (r[1], r[0], r[2]))
    existing = {frozenset(pair): pair for pair in EXISTING_LEVELS}
    preferred = [r for r in found if frozenset((seed_words[r[4]], seed_words[r[5]])) in existing]
    quotas = {2: 18, 3: 12}
    used = {2: 0, 3: 0}
    per_theme, pairs, levels = {}, set(), []
    for theme_limit, candidates in ((2, preferred), (1, found), (2, found)):
        for steps, _, span, theme, a, b in candidates:
            if used[steps] >= quotas[steps] or per_theme.get(theme, 0) >= theme_limit:
                continue
            start, target = seed_words[a], seed_words[b]
            key = frozenset((start, target))
            if key in pairs:
                continue
            start, target = existing.get(key, (start, target))
            pairs.add(key)
            per_theme[theme] = per_theme.get(theme, 0) + 1
            used[steps] += 1
            levels.append(
                {
                    "start": start,
                    "target": target,
                    "minBridges": int(steps),
                    "distance": round(span, 3),
                }
            )
    levels.sort(key=lambda lv: (lv["minBridges"], lv["distance"]))
    return levels


def report(words, V, levels):
    n = len(words)
    print(f"vokabular: {n} wörter, dim {V.shape[1]}, schrittweite {STEP_DIST}")
    print(f"level: {len(levels)}")
    for lv in levels:
        print(f"  {lv['minBridges']}×  {lv['start']} → {lv['target']}  ({lv['distance']:.2f})")
    index = {w.lower(): i for i, w in enumerate(words)}
    for anchor in ["Hund", "Steuererklärung", "Wolke", "Tisch", "Angst", "Gold", "Schule", "König"]:
        i = index.get(anchor.lower())
        if i is None:
            continue
        d = 1.0 - V @ V[i]
        order = np.argsort(d)[:8]
        top = [f"{words[int(o)]}:{d[int(o)]:.2f}" for o in order]
        print(f"  {anchor:<16}→ " + " ".join(top))


def main():
    seeds, groups = read_seeds()
    if "--no-crawl" in sys.argv and os.path.exists(VOCAB_TXT):
        words = read_vocab()
        print(f"vokabular aus tools/vocab.txt: {len(words)}", file=sys.stderr)
    else:
        print(f"seeds: {len(seeds)}", file=sys.stderr)
        words = crawl_words()

    found, vecs, log = embed(words)
    print(log, file=sys.stderr)
    missing = [w for w in words if w not in vecs]
    if missing:
        print(f"ohne vektor: {len(missing)} (z. B. {', '.join(missing[:12])})", file=sys.stderr)
    words = [w for w in words if w in vecs]

    # Rohe Richtungen, nicht mittelwertzentriert: die Kosinusnähe bleibt so
    # nah an der Alltagssprache (Ball–Kugel, Hund–Katze). Zentrieren drückt
    # alle Ähnlichkeiten nach unten und macht die Nachbarschaft unerwartet.
    V = unit(np.stack([vecs[w] for w in words]).astype(np.float32))

    print("rechne layout und level …", file=sys.stderr)
    P = pca(V)
    levels = pick_levels(words, V, seeds, groups)

    if "--stats" in sys.argv:
        report(words, V, levels)
        return

    n = len(words)
    Q = np.clip(np.round(V * 127), -127, 127).astype(np.int8)
    blob = base64.b64encode(Q.tobytes()).decode("ascii")

    payload = {
        "dim": int(V.shape[1]),
        "maxDistance": STEP_DIST,
        "words": words,
        "pca": [[round(float(P[i][a]), 4) for a in range(3)] for i in range(n)],
        "vectors": blob,
        "levels": levels,
    }
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    js = "window.WB_DATA = " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n"
    path = os.path.join(ROOT, "data", "vocab.js")
    with open(path, "w", encoding="utf-8") as f:
        f.write(js)

    print(f"geschrieben: {os.path.getsize(path) // 1024 // 1024} MB, {n} wörter")
    for lv in levels[:8]:
        print("  ", lv)


if __name__ == "__main__":
    main()
