#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Nimmt Pufferspeicher und Fussbodenheizung aus den Schema-SVGs heraus.

Beides war gezeichnet, gibt es in der Anlage aber nicht (Besitzer, 27.11.2026).
Ein Bauteil zu loeschen genuegt nicht - die Leitungen dorthin muessen mit
weg, sonst enden Rohre im Nichts:

  Puffer   : Vorlauf von der Hydraulikstation IN den Puffer und Vorlauf
             AUS dem Puffer zum Mischer werden zu EINER durchgehenden
             Leitung; der Ruecklaufstutzen unten entfaellt.
  Fussboden: Vor- und Ruecklaufstich entfallen, der Heizkoerper bleibt
             als einziger Verbraucher am Mischerkreis.

Es wird ueber die d-Attribute gearbeitet, nicht ueber die Klassen - dieselbe
Leitung kommt je nach Betriebsart ein- oder zweimal vor (einmal als Rohr,
einmal als Stroemungsanimation).

Aufruf:  python3 anlage_korrigieren.py <quellordner> <zielordner>
"""
import io, os, re, sys

# Leitungen, die ersatzlos verschwinden (alle Vorkommen, jede Klasse)
WEG = [
    "M 647.5 845 L 647.5 918",              # Ruecklaufstutzen des Puffers
    "M 1388 680 L 1388 755 L 1405 755",     # Vorlaufstich zur Fussbodenheizung
    "M 1542 858 L 1568 858",                # Ruecklaufstich von der Fussbodenheizung
]

# Leitung, die den Puffer ersetzt: Hydraulikstation -> Mischerkreis, direkt
VL_IN  = "M 550 515 L 574 515 L 574 415 L 647.5 415 L 647.5 455"
VL_AUS = "M 695 505 L 722 505 L 722 890 L 1252 890 L 1252 680 L 1293 680"
VL_NEU = "M 550 515 L 722 515 L 722 890 L 1252 890 L 1252 680 L 1293 680"

GRUPPEN = ["device-buffer-tank", "device-ufh"]


def gruppe_entfernen(s, gid):
    """Schneidet <g id="gid"> ... </g> heraus, Verschachtelung beachtet."""
    i = s.find('id="%s"' % gid)
    if i < 0:
        return s, False
    start = s.rfind("<g", 0, i)
    tiefe, j = 0, start
    while j < len(s):
        a = s.find("<g", j)
        b = s.find("</g>", j)
        if b < 0:
            return s, False
        if 0 <= a < b:
            tiefe += 1
            j = a + 2
        else:
            tiefe -= 1
            j = b + 4
            if tiefe == 0:
                return s[:start] + s[j:], True
    return s, False


def element_entfernen(s, d_wert):
    """Entfernt JEDES <path .../> mit genau diesem d-Attribut."""
    muster = re.compile(r'\s*<path\b[^>]*d="' + re.escape(d_wert) + r'"[^>]*/>')
    s, n = muster.subn("", s)
    return s, n


def bearbeite(ein, aus):
    s = io.open(ein, encoding="utf-8").read()
    bericht = []

    for gid in GRUPPEN:
        s, ok = gruppe_entfernen(s, gid)
        bericht.append("%s %s" % (gid, "raus" if ok else "FEHLT"))

    # Die beiden Puffer-Vorlaufstuecke zu einem zusammenziehen:
    # das erste Stueck faellt weg, das zweite beginnt nun an der Station.
    s, n = element_entfernen(s, VL_IN)
    bericht.append("VL-in x%d" % n)
    s = s.replace('d="%s"' % VL_AUS, 'd="%s"' % VL_NEU)

    for d in WEG:
        s, n = element_entfernen(s, d)
        bericht.append("x%d" % n)

    io.open(aus, "w", encoding="utf-8").write(s)
    return ", ".join(bericht)


def main():
    quelle = sys.argv[1]
    ziel = sys.argv[2]
    os.makedirs(ziel, exist_ok=True)
    for name in sorted(os.listdir(quelle)):
        if name.startswith("hybridheizung_") and name.endswith(".svg"):
            print("%-34s %s" % (name, bearbeite(os.path.join(quelle, name),
                                                os.path.join(ziel, name))))


if __name__ == "__main__":
    main()
