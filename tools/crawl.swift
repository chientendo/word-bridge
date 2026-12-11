// word-bridge / tools/crawl.swift
// Läuft den Wortgraphen des Apple-Embeddings ab und sammelt das Vokabular ein.
// NLEmbedding gibt keine Wortliste heraus, aber jeden Nachbarn als String —
// also BFS über die Nachbarschaft, Häufigkeit als Gewicht (Nähe zum Kern).
//
//   swift crawl.swift [maxCount] [seedfile] > crawl.tsv
//   TSV: wort <TAB> gewicht <TAB> tiefe
//
// build.py ruft das auf und schreibt die Wörter nach tools/vocab.txt.

import Foundation
import NaturalLanguage

guard let emb = NLEmbedding.wordEmbedding(for: .german) else {
    FileHandle.standardError.write("keine deutsche Wort-Embedding vorhanden\n".data(using: .utf8)!)
    exit(1)
}

let args = CommandLine.arguments
let maxCount = args.count > 1 ? Int(args[1]) ?? 60 : 60
let seedPath = args.count > 2 ? args[2] : "words.txt"

func lookup(_ w: String) -> String? {
    if emb.contains(w) { return w }
    let cap = w.prefix(1).uppercased() + w.dropFirst()
    if emb.contains(cap) { return cap }
    let low = w.lowercased()
    if emb.contains(low) { return low }
    return nil
}

let allowed = CharacterSet.letters.union(CharacterSet(charactersIn: "ß-"))

func normalize(_ raw: String) -> String? {
    let w = raw.trimmingCharacters(in: .whitespacesAndNewlines)
    if w.count < 2 || w.count > 32 { return nil }
    if w.contains(where: { $0.isWhitespace }) { return nil }
    for scalar in w.unicodeScalars where !allowed.contains(scalar) { return nil }
    return w
}

var seedWords: [String] = []
if let text = try? String(contentsOfFile: seedPath, encoding: .utf8) {
    for line in text.split(separator: "\n") {
        let w = line.trimmingCharacters(in: .whitespaces)
        if w.isEmpty || w.hasPrefix("#") { continue }
        seedWords.append(w)
    }
}
if seedWords.isEmpty {
    FileHandle.standardError.write("keine startwörter in \(seedPath)\n".data(using: .utf8)!)
    exit(1)
}

var weight: [String: Int] = [:]
var display: [String: String] = [:]
var depth: [String: Int] = [:]
var queue: [String] = []
var head = 0

func remember(_ word: String, at level: Int) -> Bool {
    let key = word.lowercased()
    if display[key] == nil {
        display[key] = word
        depth[key] = level
        queue.append(word)
        return true
    }
    return false
}

for seed in seedWords {
    guard let form = lookup(seed) else { continue }
    let key = form.lowercased()
    _ = remember(form, at: 0)
    weight[key, default: 0] += 1000
}

let start = Date()
while head < queue.count {
    let word = queue[head]
    head += 1
    let level = depth[word.lowercased()] ?? 1
    for (neighbor, _) in emb.neighbors(for: word, maximumCount: maxCount) {
        guard let form = normalize(neighbor) else { continue }
        let key = form.lowercased()
        weight[key, default: 0] += 1
        _ = remember(form, at: level + 1)
    }
    if head % 5000 == 0 {
        let line = "  \(head) wörter abgelaufen, \(display.count) gesammelt, \(Int(Date().timeIntervalSince(start)))s\n"
        FileHandle.standardError.write(line.data(using: .utf8)!)
    }
}

FileHandle.standardError.write(
    "fertig: \(display.count) wörter in \(Int(Date().timeIntervalSince(start)))s\n".data(using: .utf8)!)

let rows = weight.keys.compactMap { key -> (String, Int, Int)? in
    guard let word = display[key] else { return nil }
    return (word, weight[key] ?? 0, depth[key] ?? 0)
}.sorted { a, b in
    if a.1 != b.1 { return a.1 > b.1 }
    return a.0.lowercased() < b.0.lowercased()
}

for (word, w, d) in rows {
    print("\(word)\t\(w)\t\(d)")
}
