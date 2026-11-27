#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Schreibt die Vaillant-Typbezeichnungen in die fuenf Schema-SVGs.

Die Geraete waren gezeichnet, aber unbeschriftet. Die Zeile steht im
freien Streifen zwischen der Trinkwasserleitung und den Platzhalter-
rahmen der vis-2-Kacheln (SVG-y 965..1005, gemessen: dort ist das Bild
ueber allen fuenf Kacheln reines Schwarz).

Die x-Mitten sind die der Platzhalterrahmen aus "vis2-label-placeholders",
damit Typ und Messwert buendig uebereinander stehen.

Aufruf:  python3 typen_labels.py <quellordner> <zielordner>
"""
import io, os, re, sys

# (Mitte x, Typbezeichnung) - Reihenfolge wie die Platzhalterrahmen
# Der Pufferspeicher war hier senkrecht auf den Zylinder beschriftet.
# Am 27.11.2026 hat Besitzer klargestellt, dass es ihn gar nicht gibt - er ist
# samt seiner Leitungen aus den Bildern heraus (anlage_korrigieren.py).
SENKRECHT = []

# Regelungs- und Busbauteile. Sie sind im Bild gezeichnet, waren aber
# unbeschriftet; der Buskoppler bekommt sein Schild AUF das Gehaeuse,
# weil rings um ihn Abgasrohr und eBUS-Leitung verlaufen.
REGELUNG = [
    ( 634, 168, "type-txt",      "sensoCOMFORT VRC 720/3"),
    ( 855,  66, "type-txt",      "VR 71"),
    (1225, 213, "type-txt-dark", "VR 32/3"),
]

LABELS = [
    ( 185, "aroTHERM Split VWL 75/5 AS S2"),
    ( 485, "VWL 77/5 IS"),
    ( 790, "uniSTOR plus VIH R 200/6 B"),
    (1107, "ecoVIT exclusiv VKK 226/4 E"),
    (1417, "Rohrgruppe 3-Wege-Mischer R1"),
]
Y = 995

STIL_DARK = ("    .type-txt-dark { font-family: 'Roboto Condensed', Arial, sans-serif; "
             "font-size: 12px; font-weight: 700; fill: #334155; text-anchor: middle; "
             "dominant-baseline: central; }\n")

STIL_VERT = ("    .type-txt-vert { font-family: 'Roboto Condensed', Arial, sans-serif; "
             "font-size: 15px; font-weight: 600; fill: #475569; text-anchor: middle; "
             "dominant-baseline: central; letter-spacing: 0.4px; }\n")

STIL = ("    .type-txt { font-family: 'Roboto Condensed', Arial, sans-serif; "
        "font-size: 16px; font-weight: 600; fill: #94a3b8; text-anchor: middle; "
        "dominant-baseline: central; letter-spacing: 0.2px; }\n")

def baue_gruppe():
    zeilen = ['  <!-- ================================================================== -->',
              '  <!-- 8b. VAILLANT-TYPBEZEICHNUNGEN (27.11.2026)                         -->',
              '  <!-- ================================================================== -->',
              '  <g id="device-type-labels">']
    for cx, text in LABELS:
        t = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        zeilen.append('    <text x="%d" y="%d" class="type-txt">%s</text>' % (cx, Y, t))
    for cx, cy, klasse, text in REGELUNG:
        t = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        zeilen.append('    <text x="%d" y="%d" class="%s">%s</text>' % (cx, cy, klasse, t))
    for cx, cy, text in SENKRECHT:
        t = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        zeilen.append('    <text x="%d" y="%d" class="type-txt-vert" '
                      'transform="rotate(-90, %d, %d)">%s</text>' % (cx, cy, cx, cy, t))
    zeilen.append('  </g>')
    return "\n".join(zeilen) + "\n\n"

def bearbeite(pfad_ein, pfad_aus):
    s = io.open(pfad_ein, encoding="utf-8").read()
    if 'id="device-type-labels"' in s:
        return "schon vorhanden"

    # 1) Stil ergaenzen - direkt hinter die .legend-txt-Regel
    m = re.search(r"^.*\.legend-txt \{[^\n]*\n", s, re.M)
    if not m:
        return "FEHLER: .legend-txt nicht gefunden"
    s = s[:m.end()] + STIL + STIL_VERT + STIL_DARK + s[m.end():]

    # 2) Fuehlerbeschriftung R -> S.
    # Die drei Fuehler haengen am Mischermodul VR 71 und heissen dort S1,
    # S2 und S9 (so auch die eBUS-Felder s1/s2/s9 und die Seitenleiste der
    # View). "R1" ist dagegen die Bezeichnung der MISCHER-ROHRGRUPPE aus der
    # Abschlussrechnung ("Rohrgruppe m.3-Wege-Mischer R1") - das Bild
    # verwechselte beides. Die Gruppen-IDs bleiben unveraendert, damit
    # nichts bricht, was auf sie verweist.
    for alt_t, neu_t in (("R1", "S1"), ("R2", "S2"), ("R9", "S9")):
        s = s.replace('class="sensor-txt">%s<' % alt_t,
                      'class="sensor-txt">%s<' % neu_t)

    # 3) Gruppe hinter die Platzhalterrahmen setzen
    i = s.find('id="vis2-label-placeholders"')
    if i < 0:
        return "FEHLER: Platzhaltergruppe nicht gefunden"
    ende = s.find("</g>", i) + len("</g>") + 1
    s = s[:ende] + "\n" + baue_gruppe() + s[ende:]

    io.open(pfad_aus, "w", encoding="utf-8").write(s)
    return "ok (%d Zeichen)" % len(s)

def main():
    quelle = sys.argv[1] if len(sys.argv) > 1 else "."
    ziel   = sys.argv[2] if len(sys.argv) > 2 else quelle
    os.makedirs(ziel, exist_ok=True)
    for name in sorted(os.listdir(quelle)):
        if name.startswith("hybridheizung_") and name.endswith(".svg"):
            print("%-36s %s" % (name, bearbeite(os.path.join(quelle, name),
                                                os.path.join(ziel, name))))

if __name__ == "__main__":
    main()
