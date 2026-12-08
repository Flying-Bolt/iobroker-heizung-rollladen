#!/usr/bin/env python3
"""Prueft je Schemabild, ob an einem Bauteil ueberhaupt etwas fliesst.

Hintergrund (08.12.2026): Beim Pruefen des Mischers entstand der Verdacht, das
Umschaltventil sei in den Heizbildern falsch neutral gefaerbt - "die Anlage
heizt doch, also geht da Wasser durch". Der Verdacht war falsch. Das Ventil
liegt ausschliesslich im Warmwasser-Ladeweg; im Heizbetrieb traegt dort kein
einziger flow-Pfad.

Die Regel daraus: Ob ein Bauteil Farbe zeigen darf, entscheidet NICHT der
Betriebsmodus, sondern ob an seinen Anschlusspunkten ein flow-Pfad anliegt.
Das ist nachpruefbar - genau das tut dieses Skript.

Aufruf:
    python3 -I fluss_am_bauteil.py <svg-ordner> [bauteil]

Ohne Bauteilangabe werden alle bekannten Bauteile geprueft. Das Skript liest
nur, es schreibt nichts.
"""
import os
import re
import sys

# Bauteil -> (Mittelpunkt, Anschlusspunkte im Weltkoordinatensystem des Bildes)
# Die Anschlusspunkte sind die Stellen, an denen Rohre das Bauteil beruehren.
BAUTEILE = {
    "umschaltventil": {
        "id": "device-dhw-diverter",
        "punkte": [(995, 585), (915, 585), (995, 328), (1080, 585)],
    },
    "mischer": {
        "id": "device-mixer",
        "punkte": [(1315, 680), (1293, 680), (1337, 680), (1315, 702)],
    },
}

FARBWORT = {
    "#ee2b2b": "heisser Zulauf",
    "#ef8b3c": "warmer Abgang / aktiv",
    "#5aa8d6": "Ruecklauf",
    "#1e293b": "gesperrter Weg",
    "#f8fafc": "neutral, kein Durchfluss (Mischer)",
    "#cbd5e1": "neutral, kein Durchfluss (Umschaltventil)",
    "#cdd9e5": "Durchlass ohne Temperaturgefaelle (Umwaelzung)",
}


def gruppe(text, kennung):
    """Gibt den Quelltext der Bauteilgruppe zurueck, oder None."""
    marke = 'id="%s"' % kennung
    if marke not in text:
        return None
    ab = text.index(marke)
    return text[ab:text.index("</g>", ab)]


def fluesse(text):
    """Alle Flusspfade als (Klasse, Pfaddaten)."""
    return re.findall(r'class="(flow-[a-z]+)"\s+d="([^"]*)"', text)


def beruehrt(pfad, punkt):
    """Liegt der Punkt auf einem Eckpunkt des Pfades? Punkt fuer Punkt, nicht
    'ein Rohr deckt die ganze Strecke' - dieselbe Lehre wie bei den verwaisten
    Fluessen."""
    zahlen = [float(z) for z in re.findall(r"-?\d+\.?\d*", pfad)]
    ecken = list(zip(zahlen[0::2], zahlen[1::2]))
    return any(abs(x - punkt[0]) < 1 and abs(y - punkt[1]) < 1 for x, y in ecken)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    ordner = sys.argv[1]
    auswahl = sys.argv[2:] or list(BAUTEILE)

    dateien = sorted(f for f in os.listdir(ordner) if f.endswith(".svg"))
    if not dateien:
        sys.exit("keine SVG-Dateien in " + ordner)

    for name in auswahl:
        if name not in BAUTEILE:
            sys.exit("unbekanntes Bauteil: %s (bekannt: %s)"
                     % (name, ", ".join(BAUTEILE)))
        bt = BAUTEILE[name]
        print("\n=== %s  (%s)" % (name.upper(), bt["id"]))
        print("%-26s %-9s %s" % ("Bild", "Fluss?", "Farben der Dreiecke"))
        print("-" * 78)

        for d in dateien:
            text = open(os.path.join(ordner, d), encoding="utf-8").read()
            g = gruppe(text, bt["id"])
            if g is None:
                print("%-26s %-9s (Bauteil nicht im Bild)" % (d, "-"))
                continue

            treffer = []
            for klasse, pfad in fluesse(text):
                for p in bt["punkte"]:
                    if beruehrt(pfad, p):
                        treffer.append("%s@%d,%d" % (klasse, p[0], p[1]))
            farben = re.findall(r'<polygon[^>]*fill="(#[0-9a-fA-F]{6})"', g)

            print("%-26s %-9s %s" % (d, "JA" if treffer else "nein",
                                     ", ".join(farben) or "(keine)"))
            if treffer:
                print("%-26s %-9s   -> %s" % ("", "", "; ".join(sorted(set(treffer)))))
            # Der eigentliche Befund: Farbe ohne Fluss, oder Fluss ohne Farbe.
            # RUHE sind alle Toene, die gerade KEINEN Durchlass behaupten:
            # die beiden Neutral-Toene und "gesperrter Weg". Letzterer gehoert
            # ausdruecklich dazu - er ist richtig, wenn nichts fliesst; ohne ihn
            # meldet die Pruefung den Mischer im Warmwasserbild falsch an.
            RUHE = ("#f8fafc", "#cbd5e1", "#1e293b")
            bunt = [f for f in farben if f.lower() not in RUHE]
            if bunt and not treffer:
                print("%-26s %-9s   !! Farbe, aber kein Flusspfad: %s"
                      % ("", "", ", ".join(bunt)))
            if treffer and not bunt:
                print("%-26s %-9s   !! Flusspfad, aber keine Farbe" % ("", ""))

    print("\nFarbsprache laut PROGRAMMLOGIK.md:")
    for k, v in FARBWORT.items():
        print("  %-9s %s" % (k, v))


if __name__ == "__main__":
    main()
