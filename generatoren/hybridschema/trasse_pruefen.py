#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Prueft eine Kandidatentrasse fuer die Signalleitung auf Kreuzungen und Naehe.

Alle Rohre im Schema laufen rechtwinklig. Zwei Strecken kreuzen sich, wenn eine
waagerechte und eine senkrechte sich schneiden. Zusaetzlich gemeldet wird, wenn
die Trasse einem Rohr zu nahe kommt (unter 8 px parallel laeuft) - das sieht im
Bild aus wie ein Doppelstrich und ist schwerer zu lesen als eine klare Kreuzung.
"""
import os
import re
import sys

# Ohne Argument wird das Schemabild aus diesem Repository geprueft;
# ein Pfad als erstes Argument gewinnt (z. B. die Live-Fassung in einer Arbeitskopie).
STANDARD = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "..", "..", "bilder", "hybridschema", "hybridheizung_gas_heizen.svg",
)
DATEI = sys.argv[1] if len(sys.argv) > 1 else STANDARD


def segmente(d):
    """Zerlegt Pfaddaten in Strecken [(x1,y1,x2,y2), ...]."""
    z = [float(x) for x in re.findall(r"-?\d+\.?\d*", d)]
    p = list(zip(z[0::2], z[1::2]))
    return [(p[i][0], p[i][1], p[i + 1][0], p[i + 1][1]) for i in range(len(p) - 1)]


def alle_rohre(text):
    aus = []
    for kl, d in re.findall(r'class="(pipe-[a-z]+)"\s+d="([^"]*)"', text):
        for s in segmente(d):
            aus.append((kl, s))
    return aus


def kreuzt(a, b):
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    a_waag = abs(ay1 - ay2) < 0.5
    b_waag = abs(by1 - by2) < 0.5
    if a_waag == b_waag:
        return None
    if a_waag:
        w, s = a, b
    else:
        w, s = b, a
    wy = w[1]
    sx = s[0]
    if min(w[0], w[2]) - 0.5 <= sx <= max(w[0], w[2]) + 0.5 \
       and min(s[1], s[3]) - 0.5 <= wy <= max(s[1], s[3]) + 0.5:
        return (sx, wy)
    return None


def naehe(a, b, grenze=8.0):
    """Parallel und dichter als <grenze> beieinander, mit Ueberlappung?"""
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    a_waag = abs(ay1 - ay2) < 0.5
    b_waag = abs(by1 - by2) < 0.5
    if a_waag != b_waag:
        return None
    if a_waag:
        if abs(ay1 - by1) >= grenze:
            return None
        if min(ax1, ax2) > max(bx1, bx2) or max(ax1, ax2) < min(bx1, bx2):
            return None
        return abs(ay1 - by1)
    if abs(ax1 - bx1) >= grenze:
        return None
    if min(ay1, ay2) > max(by1, by2) or max(ay1, ay2) < min(by1, by2):
        return None
    return abs(ax1 - bx1)


def main():
    text = open(DATEI, encoding="utf-8").read()
    rohre = alle_rohre(text)
    print("Rohrsegmente im Bild: %d\n" % len(rohre))

    kandidaten = {
        "A rechts herunter zum Gehaeuse (x=1020, Ende 1010/575)":
            "M 1225 108 L 1020 108 L 1020 575 L 1010 575",
        "B rechts herunter zum Stellmotor (x=1020, Ende 1006/618)":
            "M 1225 108 L 1020 108 L 1020 618 L 1006 618",
        "C enger an der Kaltwasserspur (x=1032, Ende 1010/575)":
            "M 1225 108 L 1032 108 L 1032 575 L 1010 575",
    }

    for name, d in kandidaten.items():
        print("=== " + name)
        print("    " + d)
        ks, ns = [], []
        for s in segmente(d):
            for kl, r in rohre:
                p = kreuzt(s, r)
                if p:
                    ks.append((kl, p))
                n = naehe(s, r)
                if n is not None:
                    ns.append((kl, round(n, 1)))
        if ks:
            for kl, p in ks:
                print("    KREUZT %-14s bei (%.0f, %.0f)" % (kl, p[0], p[1]))
        else:
            print("    keine Kreuzung")
        if ns:
            for kl, n in sorted(set(ns)):
                print("    nah an %-14s Abstand %.1f px" % (kl, n))
        else:
            print("    kein Rohr naeher als 8 px")
        print()


if __name__ == "__main__":
    main()
