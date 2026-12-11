// word-bridge / tools/embed.swift
// Apple NLEmbedding (German, 300-dim, on-device) als Wort-Vektorraum.
//
//   swift embed.swift vectors < words.txt > vectors.tsv
//   swift embed.swift check   < words.txt          (nur fehlende Wörter)
//   swift embed.swift near Hund 8
//
// TSV: wort <TAB> fundform <TAB> base64(int8, 300) <TAB> maxabs

import Foundation
import NaturalLanguage

guard let emb = NLEmbedding.wordEmbedding(for: .german) else {
    FileHandle.standardError.write("keine deutsche Wort-Embedding vorhanden\n".data(using: .utf8)!)
    exit(1)
}

func lookup(_ w: String) -> (String, [Double])? {
    if let v = emb.vector(for: w) { return (w, v) }
    let cap = w.prefix(1).uppercased() + w.dropFirst()
    if let v = emb.vector(for: cap) { return (cap, v) }
    let low = w.lowercased()
    if let v = emb.vector(for: low) { return (low, v) }
    return nil
}

func quantize(_ v: [Double]) -> (String, Double) {
    let maxAbs = max(v.map { abs($0) }.max() ?? 0, 1e-9)
    var bytes = [UInt8]()
    bytes.reserveCapacity(v.count)
    for x in v {
        let q = (x / maxAbs * 127.0).rounded()
        bytes.append(UInt8(bitPattern: Int8(max(-127, min(127, q)))))
    }
    return (Data(bytes).base64EncodedString(), maxAbs)
}

let args = CommandLine.arguments

switch args.count > 1 ? args[1] : "vectors" {

case "near":
    let word = args.count > 2 ? args[2] : "Hund"
    let n = args.count > 3 ? Int(args[3]) ?? 8 : 8
    guard let (form, v) = lookup(word) else {
        print("nicht im Vokabular: \(word)")
        exit(1)
    }
    print("\(word) → \(form)   dim=\(v.count)  vocab=\(emb.vocabularySize)")
    for (w, d) in emb.neighbors(for: form, maximumCount: n) {
        print(String(format: "  %.3f  %@", d, w))
    }

case "check":
    var missing = 0
    while let line = readLine() {
        let w = line.trimmingCharacters(in: .whitespaces)
        if w.isEmpty || w.hasPrefix("#") { continue }
        if lookup(w) == nil {
            print(w)
            missing += 1
        }
    }
    FileHandle.standardError.write("fehlend: \(missing)\n".data(using: .utf8)!)

default:
    var found = 0, missing = 0
    while let line = readLine() {
        let w = line.trimmingCharacters(in: .whitespaces)
        if w.isEmpty || w.hasPrefix("#") { continue }
        guard let (form, v) = lookup(w) else {
            FileHandle.standardError.write("fehlt: \(w)\n".data(using: .utf8)!)
            missing += 1
            continue
        }
        let (b64, maxAbs) = quantize(v)
        print("\(w)\t\(form)\t\(b64)\t\(String(format: "%.6f", maxAbs))")
        found += 1
    }
    FileHandle.standardError.write("gefunden: \(found), fehlend: \(missing)\n".data(using: .utf8)!)
}
