# AGENTS.md — word-bridge

Prototyp: Du tippst dich mit möglichst wenigen Brückenwörtern von einem Startwort
zu einem Zielwort. Jedes Wort ist ein Knoten im Netz um das Ziel, grün wenn es
näher kommt, rot wenn es sich entfernt.

Zwei Züge sind erlaubt, beide werden getippt:

- **Nachbarwort** — gehört zu den nächsten Nachbarn des aktuellen Worts.
- **Gleichung** — semantische Algebra im Vektorraum, immer ausgehend vom
  aktuellen Wort: `König - Mann + Frau = Königin`. Das Ergebnis muss unter den
  nächsten `ANALOGY_RANK` Wörtern des berechneten Vektors liegen.

Die Algebra ist der eigentliche Trick: sie springt über den Nachbargraphen
hinweg, kostet aber nur eine Brücke. Wer nur Nachbarn tippt, läuft weiter.

**Getippt wird vom Spieler, nie vorgeschlagen.** Das Spiel zeigt keinen einzigen
Kandidaten: keine Geisterwörter, keine Chips, keine Autovervollständigung. Sichtbar
sind nur das Ziel und die Wörter, die schon auf dem Weg liegen. Der Rest des
Vektorraums ist eine Punktwolke ohne Beschriftung.

Die Nachbarschaft ist **kein** kuratiertes Rezeptbuch (Little Alchemy), sondern
ein echter Wort-Vektorraum: Apple `NLEmbedding` deutsch, 300 Dimensionen,
on-device. Nähe = Kosinusabstand. Kein Netz, kein Modell-Download, kein Ollama
zur Laufzeit. Das Vokabular ist der per Graph-Crawl geerntete Wortschatz des
Embeddings (~41k Wörter), nicht eine handverlesene Liste.

## Start

`index.html` doppelklicken. Läuft ohne Server, weil die Wortdaten als
`<script>` geladen werden (nicht per `fetch`) — `file://` blockiert `fetch`.

Daten neu bauen (braucht macOS + Xcode-CLT, `swift` im PATH):

```sh
python3 tools/build.py            # crawl + Vektoren + data/vocab.js
python3 tools/build.py --no-crawl # tools/vocab.txt wiederverwenden
python3 tools/build.py --stats    # Abstände und Nachbarn prüfen, schreibt nichts
```

Der Crawl braucht ~25 s, der Rest ~20 s. `data/vocab.js` ist danach ~25 MB.

## Dateien

| Datei | Inhalt |
| --- | --- |
| `index.html` | Das ganze Spiel: Markup, CSS, Vanilla JS in einer Datei. |
| `tools/words.txt` | Die kuratierten Startwörter, ein Wort pro Zeile, `#` gruppiert Themen. **Die Quelle** für Vokabular und Level. |
| `tools/crawl.swift` | Erntet den Wortschatz: BFS durch die Embedding-Nachbarn, schreibt `wort<TAB>gewicht<TAB>tiefe`. |
| `tools/vocab.txt` | **Generiert.** Das volle gecrawlte Vokabular (~41k), alphabetisch. Eingabe für `embed.swift`. |
| `tools/embed.swift` | Liest Wörter, gibt Vektoren (int8, base64) oder Nachbarn aus. |
| `tools/build.py` | Crawl, Vektoren, zentrieren/normalisieren, Nachbarschaft, PCA-Layout und Level. |
| `data/vocab.js` | **Generiert.** Wörter, Vektoren, Nachbarschaft, 3D-Lage, Level. Nie von Hand ändern. |

## Code-Regeln

1. **Vanilla, offline, ein Datei-Spiel.** Kein Framework, kein Bundler, kein
   `npm install`, keine CDN-URLs. `index.html` bleibt allein lauffähig.
2. **Python und Swift nur mit Standardbibliothek** (Ausnahme: `numpy` in
   `build.py`, weil es auf dem Rechner da ist).
3. **Kein Netzzugriff zur Laufzeit.** Wenn etwas Laufzeitdaten braucht, gehören
   sie vorher in `data/`.
4. **Generierte Dateien nie editieren.** Änderungen am Wortschatz gehen über
   `tools/words.txt` und dann `build.py`; `tools/vocab.txt` schreibt der Crawl.
5. **Spielgefühl lebt in Zahlen.** Jede Zahl, die Tempo, Härte oder Optik
   bestimmt (Nachbar-Schwelle, Sieg-Distanz, Animation), steht oben in
   `index.html` in einem `CONFIG`-Objekt mit Kommentar, nicht verstreut im Code.
6. Kommentare und UI-Text auf Deutsch. Bezeichner im Code englisch.
7. Keine toten Reste: keine auskommentierten Blöcke, keine Debug-Ausgaben im
   ausgelieferten Zustand, keine doppelten Wortschatz-Einträge.

## Benennung

| Was | Regel | Beispiel |
| --- | --- | --- |
| Dateien & Ordner | kebab-case | `vocab.js`, `build.py` |
| JS-Variablen, -Funktionen | camelCase, englisch | `currentWord`, `distanceToTarget()` |
| JS-Konstanten | UPPER_SNAKE | `CONFIG`, `ANALOGY_RANK` |
| Klassen (falls je nötig) | PascalCase | `WordNode` |
| CSS-Klassen | kebab-case, ein Name pro Komponente | `.node`, `.node.is-green`, `.edge.is-far` |
| CSS-Variablen | `--kebab-case` | `--ink`, `--green`, `--line` |
| DOM-IDs | kebab-case | `#word-input`, `#network` |
| Python | snake_case, Konstanten UPPER_SNAKE | `pick_levels`, `HERE` |
| Swift | camelCase, Typen PascalCase | `lookup(_:)`, `quantize` |
| JSON-Datenfelder | englisch, camelCase | `start`, `target`, `minBridges` |
| Wortdaten / UI / Levels | Deutsch | `Steuererklärung`, „zu weit weg“ |

Zustandsklassen am Knoten sind `is-*` (`is-green`, `is-red`, `is-current`),
Zustand nie über Inline-Styles, außer für Position und Animation (das ist
Rechnen, keine Gestaltung).

## Datenvertrag

`data/vocab.js` setzt `window.WB_DATA`:

```js
{ dim: 300, k: 25, maxDistance: 0.70,
  words: ["Hund", …],        // Anzeigeform, so wie getippt wird
  pca:   [[0.42, 0.11, -0.3], …], // 3D-Lage je Wort (drei Hauptachsen)
  vectors: "<base64>",       // dim × n int8, mittelwertzentriert, normiert
  neighbors: [[12, 4, …], …],// symmetrische Nachbarschaft, nach Abstand sortiert
  levels: [{ start, target, minBridges, distance }] }
```

Ein Vektor ist `dim` Bytes; Wort *i* beginnt bei `i * dim`. Skalarprodukt zweier
Wörter = Kosinusähnlichkeit (die Vektoren sind schon Einheitslänge).
Abstand = `1 - ähnlichkeit`, also 0 = gleich, ~1 = unverbunden.

Die Regel „nur Nachbarn“ steht **einmal** in `tools/build.py` (`K_NEIGHBORS`,
`MAX_DIST`) und wird als `neighbors` eingefroren. Der Browser sortiert nichts nach
und entscheidet nichts nach — er schlägt nach, ob ein getipptes Wort Nachbar des
letzten ist. Wer die Regel ändert, baut neu, sonst passen Level und Spiel nicht
mehr zusammen.

Die Algebra-Regel steht **einmal** in `index.html`: `CONFIG.ANALOGY_RANK` (60)
sagt, bis zu welchem Rang das getippte Ergebnis als Lösung der Gleichung gilt.
Der Rang ist die Zahl der Wörter, die dem berechneten Vektor näher liegen als das
getippte. Kein Kandidat wird angezeigt, auch nicht das naheliegendste Wort — der
Spieler muss das Ergebnis selbst tippen.

## Was der Prototyp nicht ist

Keine Ausstellungsreife, keine Nutzerkonten, keine Persistenz über den Tab
hinaus, keine englische Oberfläche. Erst spielbar machen, dann aufhübschen.
