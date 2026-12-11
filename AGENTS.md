# AGENTS.md — word-bridge

Prototyp: Du rechnest dich mit möglichst wenigen Zügen von einem Startwort
zum exakten Zielwort. Jedes Wort ist ein Knoten im Netz um das Ziel, grün wenn
es näher kommt, rot wenn es sich entfernt.

Pro Zug addierst oder subtrahierst du Begriffe vom aktuellen Wort:
`+ Zug` ergibt aus `Gasse` die `Haltestelle`; `- Bus + Zug` führt von dort
zum `Bahnhof`. Das aktuelle Wort kann am Anfang der Rechnung mitgetippt werden.

Das aktuelle Wort dient nur als Ausgangspunkt. Das Spiel übernimmt das Wort
mit der größten Kosinusähnlichkeit zum berechneten Vektor. Die Begriffe aus
der Rechnung kommen als Ergebnis nicht infrage. Ein Ergebnis, das bereits
auf dem Weg liegt, zählt nicht als Zug.

Der Spieler tippt die Begriffe. Das berechnete Wort erscheint erst nach
dem Zug. Es gibt keine Kandidatenlisten, Geisterwörter, Chips oder
Autovervollständigung. Der Rest des Vektorraums bleibt eine unbeschriftete
Punktwolke.

Die Rechnungen nutzen den deutschen Wort-Vektorraum von Apple `NLEmbedding`
mit 300 Dimensionen. Nähe = Kosinusabstand. Kein Netz, kein Modell-Download, kein Ollama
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
| `tools/build.py` | Crawl, Vektoren normalisieren, PCA-Layout und Start-Ziel-Paare. |
| `data/vocab.js` | **Generiert.** Wörter, Vektoren, 3D-Lage, Start-Ziel-Paare. Nie von Hand ändern. |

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
   bestimmt (z. B. Animation), steht oben in
   `index.html` in einem `CONFIG`-Objekt mit Kommentar, nicht verstreut im Code.
6. Kommentare und UI-Text auf Deutsch. Bezeichner im Code englisch.
7. Keine toten Reste: keine auskommentierten Blöcke, keine Debug-Ausgaben im
   ausgelieferten Zustand, keine doppelten Wortschatz-Einträge.

## Benennung

| Was | Regel | Beispiel |
| --- | --- | --- |
| Dateien & Ordner | kebab-case | `vocab.js`, `build.py` |
| JS-Variablen, -Funktionen | camelCase, englisch | `currentWord`, `distanceToTarget()` |
| JS-Konstanten | UPPER_SNAKE | `CONFIG`, `INVERSE_LENGTHS` |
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
{ dim: 300, maxDistance: 0.65,
  words: ["Hund", …],        // Anzeigeform, so wie getippt wird
  pca:   [[0.42, 0.11, -0.3], …], // 3D-Lage je Wort (drei Hauptachsen)
  vectors: "<base64>",       // dim × n int8, normiert und quantisiert
  levels: [{ start, target, minBridges, distance }] }
```

Ein Vektor ist `dim` Bytes; Wort *i* beginnt bei `i * dim`. Für die Anzeige
gilt näherungsweise `Abstand = 1 - Kosinusähnlichkeit`, also 0 = gleich,
~1 = unverbunden. Für die Ergebniswahl berücksichtigt `index.html` die
Vektorlängen nach der Quantisierung.

`tools/build.py` wählt Start-Ziel-Paare anhand kurzer Nachbarwege.
`maxDistance` und `minBridges` stammen aus dieser Auswahl und sind keine
Spielregeln für die Vektorrechnung.

## Was der Prototyp nicht ist

Keine Ausstellungsreife, keine Nutzerkonten, keine Persistenz über den Tab
hinaus, keine englische Oberfläche. Erst spielbar machen, dann aufhübschen.
