#!/usr/bin/env python3
# Generator fuer die View "Rollladen" im Projekt "Schwiegereltern" (Dummy mit Zeitplan), 02.10.2026, Claude.
# Aufruf: build_view.py <ausgabe.json>     -> {"widgets": {...}, "sizey": n}
import json, sys
P = "0_userdata.0.Rollladen_Schwiegereltern."
FONT = "'Roboto Condensed','Arial Narrow',Arial,sans-serif"
LABEL = "font-size:12px;letter-spacing:1.6px;color:#7f8b95;"
rooms = json.load(open("raeume.json", encoding="utf-8"))
def B(*parts): return "{" + ";".join(parts) + "}"
def V(var, oid): return var + ":" + oid
ENT = P + "Allgemein.Entsperrt"
OP = B(V("e", ENT), "e&&1||0.38")                       # Knoepfe blass, solange gesperrt

def btn(left, top, w, label, oid, val, bg, fs=15, hh=34):
    v = ("'%s'" % val) if isinstance(val, str) else str(val)
    return ('<div onclick="vis.setValue(\'%s\',%s)" style="position:absolute;left:%dpx;top:%dpx;width:%dpx;height:%dpx;line-height:%dpx;text-align:center;border-radius:8px;'
            'border:1px solid rgba(255,255,255,0.2);background:%s;color:#e9eef2;font-size:%dpx;font-weight:700;cursor:pointer;user-select:none;opacity:%s;">%s</div>'
            % (oid, v, left, top, w, hh, hh, bg, fs, OP, label))

def root(inner, h, rund, rand):
    return ('<div style="position:relative;width:500px;height:%dpx;box-sizing:border-box;font-family:%s;color:#e9eef2;background:#161b20;%sborder-radius:%s;overflow:hidden;">%s</div>'
            % (h, FONT, rand, rund, inner))

def teil_bedienung(r):
    pid = P + r["id"] + "."
    pos, fa, st, si = pid + "Position", pid + "Fahrt", pid + "Status", pid + "Simuliert"
    zl = pid + "Ziel"
    o = ['<div style="position:absolute;left:0;top:0;width:500px;height:6px;background:%s;"></div>' % r["accent"],
         '<div style="position:absolute;left:24px;top:%dpx;font-size:%dpx;font-weight:700;letter-spacing:0.5px;">%s</div>'
         % ((20 if r.get("titel_px", 32) >= 32 else 24), r.get("titel_px", 32), r["name"])]      # lange Namen kleiner setzen, sonst laufen sie in die LIVE-Marke (01.11.2026)
    chip = B(V("s", si), "s&&'DUMMY'||'LIVE'"); chipc = B(V("s", si), "s&&'orange'||'limegreen'")
    o.append('<div style="position:absolute;right:24px;top:26px;padding:4px 14px;border-radius:15px;background:rgba(255,255,255,0.07);border:1px solid rgba(255,255,255,0.2);font-size:14px;font-weight:700;color:%s;">%s</div>' % (chipc, chip))
    h = B(V("p", pos), "((100-Math.max(0,Math.min(100,p)))/100*130).toFixed(1)")
    hy = B(V("p", pos), "(10+(100-Math.max(0,Math.min(100,p)))/100*130-5).toFixed(1)")
    pat = "sl_" + r["id"]
    o.append('<svg style="position:absolute;left:22px;top:76px;" width="124" height="156" viewBox="0 0 124 156">'
             '<defs><pattern id="%s" width="100" height="10" patternUnits="userSpaceOnUse"><rect width="100" height="8" fill="#8b97a1"/><rect y="8" width="100" height="2" fill="#4f5963"/></pattern>'
             '<linearGradient id="gl_%s" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2a5a7e"/><stop offset="1" stop-color="#16324a"/></linearGradient></defs>'
             '<rect x="4" y="4" width="116" height="146" rx="5" fill="#1f262c" stroke="#56616a" stroke-width="4"/>'
             '<rect x="10" y="10" width="104" height="134" fill="url(#gl_%s)"/><rect x="12" y="10" width="100" height="%s" fill="url(#%s)"/>'
             '<rect x="10" y="%s" width="104" height="6" rx="2" fill="#aab4bd"/></svg>' % (pat, r["id"], r["id"], h, pat, hy))
    pcol = B(V("p", pos), "p>=95&&'mediumseagreen'||p<=5&&'#8a96a0'||'gold'")
    ptxt = B(V("p", pos), "p>=95&&'ganz offen'||p<=5&&'geschlossen'||'teilweise offen'")
    o.append('<div style="position:absolute;left:170px;top:70px;%s">POSITION</div>' % LABEL)
    o.append('<div style="position:absolute;left:170px;top:84px;font-size:56px;font-weight:700;line-height:62px;color:%s;">%s<span style="font-size:24px;color:#9aa5ad;"> %%</span></div>' % (pcol, B(V("p", pos), "Math.round(p)")))
    o.append('<div style="position:absolute;left:170px;top:146px;font-size:15px;color:#cfd6dc;">%s</div>' % ptxt)
    o.append('<div style="position:absolute;left:170px;top:168px;font-size:14px;font-weight:700;color:#9aa5ad;">%s</div>' % B(V("s", st), V("z", zl), V("f", fa), "s+(f!=0&&(' · Ziel '+z+' %')||'')"))
    bf = pid + "Befehl"
    o.append(btn(170, 192, 100, "▲ Auf", bf, "auf", "rgba(61,220,132,0.22)"))
    o.append(btn(276, 192, 100, "■ Stopp", bf, "stopp", "rgba(242,193,78,0.22)"))
    o.append(btn(382, 192, 100, "▼ Zu", bf, "zu", "rgba(76,155,232,0.25)"))
    for i, pz in enumerate((0, 25, 50, 75, 100)):
        bg = B(V("z", zl), "z==%d&&'rgba(76,195,138,0.38)'||'rgba(255,255,255,0.08)'" % pz)
        o.append(btn(170 + i * 63, 232, 58, "%d %%" % pz, bf, "z%d" % pz, bg, 13, 28))
    # Funkguete unten links, unter der Rollladen-Zeichnung (16.11.2026). Der Platz dort ist frei:
    # die SVG endet bei y=232, die Knopfreihe beginnt erst bei x=170. Farbe nach Ampel, Werte aus
    # dem Skript Schwiegereltern_Rollladen (alle 15 Minuten per XML-RPC aus dem Wartungskanal).
    fd, fg, fz, fst = pid + "Funk_dBm", pid + "Funk_Geraet", pid + "Funk_Zentrale", pid + "Funk_Stand"
    fbg = B(V("d", fd), "d?(d>=-80?'#2e7d32':(d>=-90?'#b07d12':'#b3382e')):'#4a545c'")
    ftx = B(V("d", fd), "d?String(d).replace('-','\u2212')+' dBm':'kein Funkwert'")
    tip = ("Funkg\u00fcte " + B(V("d", fd), "d&&d+' dBm'||'ohne Messung'")
           + " \u2013 Ger\u00e4t h\u00f6rt Zentrale " + B(V("g", fg), "g&&g+' dBm'||'?'")
           + ", Zentrale h\u00f6rt Ger\u00e4t " + B(V("z", fz), "z&&z+' dBm'||'?'")
           + " \u2013 gemessen {" + fst + "}")
    o.append('<div title="%s" style="position:absolute;left:22px;top:236px;width:124px;height:26px;border-radius:5px;'
             'background:%s;border:1px solid rgba(255,255,255,0.18);font-size:14px;font-weight:700;line-height:24px;'
             'text-align:center;color:#ffffff;letter-spacing:0.3px;">%s</div>' % (tip, fbg, ftx))
    return root("".join(o), 272, "18px 18px 0 0", "border:1px solid #2b333b;border-bottom:none;")

def teil_zeitplan(r):
    pid = P + r["id"] + "."
    bf = pid + "Befehl"
    auto = pid + "Auto"
    o = ['<div style="position:absolute;left:24px;top:6px;%s">ZEITPLAN · EINMAL HOCH, EINMAL RUNTER</div>' % LABEL]
    o.append('<div style="position:absolute;left:24px;top:36px;font-size:15px;line-height:34px;color:#cfd6dc;">Automatik</div>')
    an = B(V("a", auto), "a&&'rgba(61,220,132,0.38)'||'rgba(255,255,255,0.08)'")
    aus = B(V("a", auto), "a&&'rgba(255,255,255,0.08)'||'rgba(238,108,77,0.38)'")
    o.append(btn(120, 36, 70, "AN", bf, "auto_an", an, 15))
    o.append(btn(196, 36, 70, "AUS", bf, "auto_aus", aus, 15))
    # Je Richtung: Uhrzeit, darunter die Sonnen-Kopplung. Beim Hochfahren folgen die GRENZEN (09.11.2026) --
    # ohne sie waere der Sonnenaufgang Ende Juni 05:15 und Ende Dezember erst 08:15.
    # Kein Sonnenzeichen in den Ueberschriften: "▼ RUNTER ☀" laeuft bei 13 px unter die 36-px-Uhrzeit.
    def zeitzeile(art, y, sym):
        s = ['<div style="position:absolute;left:24px;top:%dpx;font-size:13px;letter-spacing:1px;line-height:40px;color:#9aa5ad;">%s</div>' % (y, sym),
             '<div style="position:absolute;left:112px;top:%dpx;font-size:36px;font-weight:700;line-height:40px;">%s</div>' % (y, B(pid + art + "_Text"))]
        sx = pid + art + "_Schritt"
        for i, (lab, d) in enumerate((("−30", -30), ("−5", -5), ("+5", 5), ("+30", 30))):
            s.append(btn(228 + i * 64, y + 3, 58, lab, sx, d, "rgba(255,255,255,0.08)", 14))
        return "".join(s)

    # 09.11.2026: Knoepfe ab 156 statt 132 -- "Sonnenuntergang" (15 Zeichen, 15 px Schrift) endet bei 143
    # und lag vorher praktisch am AN-Knopf an (gemessen: 1 px Luft). "Sonnenaufgang" ist zwei Zeichen kuerzer,
    # daran faellt es nicht auf. Wer das Wort aendert, misst die Breite nach.
    def sonnenzeile(y, wort, sonne, an_bef, aus_bef, quelle):
        ja = B(V("s", sonne), "s&&'rgba(242,193,78,0.42)'||'rgba(255,255,255,0.08)'")
        nein = B(V("s", sonne), "s&&'rgba(255,255,255,0.08)'||'rgba(130,140,150,0.3)'")
        return "".join((
            '<div style="position:absolute;left:24px;top:%dpx;font-size:15px;line-height:34px;color:#cfd6dc;">%s</div>' % (y, wort),
            btn(156, y, 64, "AN", bf, an_bef, ja, 14),
            btn(226, y, 64, "AUS", bf, aus_bef, nein, 14),
            '<div style="position:absolute;left:300px;top:%dpx;width:176px;height:34px;line-height:34px;font-size:13px;'
            'color:#9aa5ad;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">%s</div>' % (y, B(quelle))))

    # 09.11.2026 (Besitzer: "die neuen Knoepfe sonnenaufgang usw. sind zu dicht zusammen"):
    # Vorher standen BEIDE Grenzen in EINER Zeile (y 164) -- die Knoepfe waren dadurch nur 40 px breit
    # mit 4 px Abstand und damit die kleinsten und engsten der ganzen View (alle anderen: 58-106 px, 6 px).
    # Jetzt eine Grenze je Zeile, Knoepfe 58 px mit 6 px Abstand wie ueberall sonst. Kostet 40 px Kartenhoehe.
    def grenze(y, wort, zeit, schritt):
        return "".join((
            '<div style="position:absolute;left:24px;top:%dpx;font-size:13px;line-height:34px;color:#9aa5ad;">%s</div>' % (y, wort),
            '<div style="position:absolute;left:112px;top:%dpx;font-size:15px;font-weight:700;line-height:34px;">%s</div>' % (y, B(zeit)),
            btn(186, y, 58, "−15", schritt, -15, "rgba(255,255,255,0.08)", 14),
            btn(250, y, 58, "+15", schritt, 15, "rgba(255,255,255,0.08)", 14)))

    # Senkrechte Abstaende (09.11.2026, Besitzer: "es passen die Abstaende nicht"): Knoepfe sind 34 px hoch,
    # die Zeilen stehen darum 44 px auseinander -> ueberall 10 px Luft. Vorher lag die Zeile "nicht vor"
    # nur 36 px unter "Sonnenaufgang", also 2 px unter dessen Knoepfen -- derselbe Fehler wie waagerecht,
    # nur senkrecht. In zeitzeile() sitzen die Knoepfe bei y+3, deshalb stehen HOCH/RUNTER 3 px hoeher.
    o.append(zeitzeile("Hoch", 80, "▲ HOCH"))
    o.append(sonnenzeile(127, "Sonnenaufgang", pid + "Hoch_Sonne", "sonne_hoch_an", "sonne_hoch_aus", pid + "Hoch_Quelle"))
    o.append(grenze(171, "nicht vor", pid + "Hoch_Frueh_Text", pid + "Hoch_Frueh_Schritt"))
    o.append(grenze(215, "nicht nach", pid + "Hoch_Spaet_Text", pid + "Hoch_Spaet_Schritt"))
    o.append(zeitzeile("Runter", 256, "▼ RUNTER"))
    o.append(sonnenzeile(303, "Sonnenuntergang", pid + "Runter_Sonne", "sonne_an", "sonne_aus", pid + "Runter_Quelle"))
    o.append('<div style="position:absolute;left:24px;top:347px;font-size:14px;color:#cfd6dc;">%s</div>' % B(pid + "Heute"))
    o.append('<div style="position:absolute;left:24px;top:369px;font-size:14px;font-weight:700;color:gold;">%s</div>' % B(pid + "Naechste"))
    o.append('<div style="position:absolute;left:24px;top:393px;width:452px;font-size:12px;color:#9aa5ad;white-space:nowrap;overflow:hidden;">%s</div>' % B(pid + "Meldung"))
    return root("".join(o), 420, "0 0 18px 18px", "border:1px solid #2b333b;border-top:none;")

def header():
    G = P + "Allgemein."
    dm = B(V("d", G + "Dummy"), "d&&'TEILWEISE DUMMY – Rollläden ohne Aktor (Kennzeichen DUMMY) werden nur simuliert'||'LIVE – echte Rollladenaktoren'")
    dc = B(V("d", G + "Dummy"), "d&&'orange'||'limegreen'")
    return ('<div style="position:relative;width:1540px;height:92px;font-family:%s;color:#ffffff;">'
            '<div style="position:absolute;left:0;top:10px;font-size:46px;font-weight:700;letter-spacing:1px;">Rollladen</div>'
            '<div style="position:absolute;left:2px;top:62px;font-size:17px;color:#8a96a0;letter-spacing:0.5px;">Haus der Schwiegereltern · Zeitplan: je Rollladen einmal am Tag hoch und einmal runter</div>'
            '<a href="/vis-2/index.html?Schwiegereltern#Raeume" style="position:absolute;right:0;top:70px;font-size:14px;color:#4c9be8;text-decoration:none;">‹ Raumklima</a>'
            '<div style="position:absolute;left:0;top:90px;width:1540px;height:2px;background:linear-gradient(90deg,#f2a93b,#4c9be8,#b07be0,rgba(176,123,224,0));"></div>'
            # Legende der Funkampel (16.11.2026). Sie steht im freien Streifen rechts der Unterzeile
            # (links davon endet der Text bei ~720 px, rechts beginnt der Raumklima-Verweis erst oben).
            '<div style="position:absolute;left:730px;top:64px;font-size:14px;color:#8a96a0;letter-spacing:0.2px;white-space:nowrap;">Funk<span style="display:inline-block;width:10px;height:10px;border-radius:3px;background:#2e7d32;margin:0 4px 0 11px;vertical-align:-1px;"></span>gut ab −80 dBm<span style="display:inline-block;width:10px;height:10px;border-radius:3px;background:#b07d12;margin:0 4px 0 11px;vertical-align:-1px;"></span>mittel bis −90<span style="display:inline-block;width:10px;height:10px;border-radius:3px;background:#b3382e;margin:0 4px 0 11px;vertical-align:-1px;"></span>kritisch darunter<span style="display:inline-block;width:10px;height:10px;border-radius:3px;background:#4a545c;margin:0 4px 0 11px;vertical-align:-1px;"></span>ohne Messung</div>'
            '</div>' % (FONT,))

def tile(label, value, caption, valcol="#ffffff", extra=""):
    return ('<div style="position:relative;width:370px;height:108px;font-family:%s;color:#e9eef2;background:linear-gradient(160deg,#1b2127,#12161a);border:1px solid #2b333b;border-radius:16px;box-shadow:0 6px 18px rgba(0,0,0,0.4);">'
            '<div style="position:absolute;left:20px;top:14px;%s">%s</div>'
            '<div style="position:absolute;left:20px;top:30px;font-size:46px;font-weight:700;line-height:54px;color:%s;">%s</div>'
            '<div style="position:absolute;left:20px;top:84px;font-size:13px;color:#8a96a0;">%s</div>%s</div>' % (FONT, LABEL, label, valcol, value, caption, extra))

def tiles():
    G = P + "Allgemein."
    n = B(V("n", G + "Anzahl"), "n")
    out = [tile("GANZ OFFEN", B(V("o", G + "Offen"), "o") + '<span style="font-size:24px;color:#9aa5ad;"> von %s</span>' % n, "Position 95 % und mehr", "mediumseagreen"),
           tile("IN FAHRT", B(V("f", G + "Fahrend"), "f"), "Rollläden, die gerade fahren", B(V("f", G + "Fahrend"), "f>0&&'gold'||'#ffffff'"))]
    def ab(left, label, val, bg):
        return btn(left, 50, 104, label, G + "Alle_Befehl", val, bg, 16, 40)
    out.append('<div style="position:relative;width:370px;height:108px;font-family:%s;color:#e9eef2;background:linear-gradient(160deg,#1b2127,#12161a);border:1px solid #2b333b;border-radius:16px;box-shadow:0 6px 18px rgba(0,0,0,0.4);">'
               '<div style="position:absolute;left:20px;top:14px;%s">ALLE ROLLLÄDEN</div>%s</div>'
               % (FONT, LABEL, ab(20, "▲ Alle auf", "auf", "rgba(61,220,132,0.22)") + ab(132, "■ Stopp", "stopp", "rgba(242,193,78,0.22)") + ab(244, "▼ Alle zu", "zu", "rgba(76,155,232,0.25)")))
    lockbg = B(V("e", ENT), "e&&'rgba(61,220,132,0.3)'||'rgba(255,255,255,0.1)'")
    locktxt = B(V("e", ENT), "e&&'🔓 entsperrt (60 s)'||'🔒 Entsperren'")
    sch = ('<div onclick="vis.setValue(\'%s\',true)" style="position:absolute;left:20px;top:34px;width:200px;height:34px;line-height:34px;text-align:center;border-radius:17px;border:1px solid rgba(255,255,255,0.25);'
           'background:%s;color:#ffffff;font-size:15px;font-weight:700;cursor:pointer;user-select:none;">%s</div>'
           '<div style="position:absolute;left:20px;top:78px;font-size:13px;color:#8a96a0;">Zeitplan aktiv bei %s von %s Rollläden</div>' % (ENT, lockbg, locktxt, B(V("a", G + "Auto_Anzahl"), "a"), n))
    out.append('<div style="position:relative;width:370px;height:108px;font-family:%s;color:#e9eef2;background:linear-gradient(160deg,#1b2127,#12161a);border:1px solid #2b333b;border-radius:16px;box-shadow:0 6px 18px rgba(0,0,0,0.4);">'
               '<div style="position:absolute;left:20px;top:12px;%s">SCHLOSS</div>%s</div>' % (FONT, LABEL, sch))
    return out

SCROLL = ("overflow-y:auto;overflow-x:hidden;padding-right:10px;"
          "scrollbar-width:thin;scrollbar-color:#3a444d transparent;-webkit-overflow-scrolling:touch;")
# 23.11.2026 (Besitzer: "mach das mal so das man bei den letzten aktion im View scrollen kann"):
# Das Skript legt jetzt ALLE Protokollzeilen ins HTML (40 Fahrten, 30 Bedienungen vor Ort) --
# vorher waren es 6 bzw. 8, da haette Scrollen nichts gebracht. Sichtbar bleibt dasselbe
# Fenster wie bisher, der Rest ist mit dem Mausrad erreichbar. Die Flaeche braucht dafuer
# eine FESTE Hoehe (Panelhoehe minus 38 px Kopf minus 14 px Luft), sonst waechst sie ueber
# das Widget hinaus und ist nicht erreichbar -- genau die Falle aus Kapitel 12.16.

def protokoll():
    return ('<div style="position:relative;width:1540px;height:180px;font-family:%s;color:#cfd6dc;box-sizing:border-box;background:linear-gradient(160deg,#1b2127,#12161a);border:1px solid #2b333b;border-radius:16px;box-shadow:0 6px 18px rgba(0,0,0,0.4);">'
            '<div style="position:absolute;left:22px;top:14px;%s">LETZTE AKTIONEN<span style="color:#6d7780;letter-spacing:0;"> &nbsp;die letzten 40 \u2014 zum Blättern mit dem Mausrad scrollen</span></div>'
            '<div style="position:absolute;left:22px;top:38px;width:1500px;height:128px;%s">%s</div></div>'
            % (FONT, LABEL, SCROLL, B(P + "Allgemein.Protokoll_HTML")))

def handprotokoll():
    # 23.11.2026 (Auftrag Besitzer): zeigt, was jemand VOR ORT an den Rollladen getan hat -- getrennt von
    # "LETZTE AKTIONEN", wo die eigenen Befehle stehen. Erkannt wird das an der Position, nicht an der
    # Taste: die Tasten am Aktor sind nur mit dem eigenen Fahrkanal verknuepft und melden der Zentrale
    # nichts (in 57 Tagen CCU-Laufzeit kein einziges Tastenereignis). Sichtbar sind 8 Zeilen a 23 px
    # ab top 38 (bis 222, Panel 240 hoch), die weiteren 22 Eintraege sind scrollbar.
    # Die Knoepfe NACHFAHREN schalten Allgemein.Nachfahren ueber Alle_Befehl (mit Schloss-Pruefung
    # im Skript, wie alle anderen Befehle auch) -- AUS, wenn das Nachfahren jemandem im Haus in die
    # Quere kommt. Knoepfe 24 px hoch ab top 8: sie enden bei 32 und damit UEBER der Textflaeche.
    G = P + "Allgemein."
    nf = G + "Nachfahren"
    ja = B(V("n", nf), "n&&'rgba(90,180,120,0.42)'||'rgba(255,255,255,0.08)'")
    nein = B(V("n", nf), "n&&'rgba(255,255,255,0.08)'||'rgba(130,140,150,0.3)'")
    return ('<div style="position:relative;width:1540px;height:240px;font-family:%s;color:#cfd6dc;box-sizing:border-box;background:linear-gradient(160deg,#241f1a,#15120f);border:1px solid #4a3a28;border-radius:16px;box-shadow:0 6px 18px rgba(0,0,0,0.4);">'
            '<div style="position:absolute;left:22px;top:14px;%s">BEDIENUNG VOR ORT<span style="color:#f2a93b;letter-spacing:0;"> &nbsp;%s insgesamt</span></div>'
            '<div style="position:absolute;left:300px;top:14px;font-size:12px;color:#6d7780;letter-spacing:0.2px;">erkannt an der Position, nicht an der Taste \u2014 ein Tastendruck am Aktor erreicht die Zentrale nicht</div>'
            '<div style="position:absolute;left:1000px;top:8px;width:330px;height:24px;line-height:24px;text-align:right;font-size:13px;color:#9aa5ad;white-space:nowrap;">unvollständige Fahrt automatisch nachfahren</div>'
            '%s%s'
            '<div style="position:absolute;left:22px;top:38px;width:1500px;height:188px;%s">%s</div></div>'
            % (FONT, LABEL, B(V("h", G + "Hand_Anzahl"), "h"),
               btn(1340, 8, 64, "AN", G + "Alle_Befehl", "nachfahren_an", ja, 13, 24),
               btn(1410, 8, 64, "AUS", G + "Alle_Befehl", "nachfahren_aus", nein, 13, 24),
               SCROLL, B(G + "Hand_HTML")))

def footer():
    return ('<div style="position:relative;width:1540px;height:150px;font-family:%s;font-size:13px;color:#7f8b95;">'
            '<span style="position:absolute;left:0;top:4px;width:1540px;display:block;">Rollläden mit Kennzeichen LIVE fahren den echten Aktor, die mit DUMMY werden simuliert (30 s von zu bis offen). Aktoren trägt man im Skript Schwiegereltern_Rollladen in der Tabelle AKTOR ein, neue Räume in raeume.json. '
            'Der Zeitplan läuft auf ioBroker-Rechner: bei Ausfall zur Schaltzeit wird bis 60 Minuten später nachgeholt. '
            'Steht „Sonnenuntergang“ auf AN, rechnet das Skript die Runter-Zeit jeden Tag neu (heute dunkel um 16:45, im Juni erst um 21:30); die Knöpfe −30/−5/+5/+30 verschieben dann den Abstand zum Sonnenuntergang. Ebenso „Sonnenaufgang“ für das Hochfahren (09.11.2026) – dort halten die Grenzen „nicht vor“ und „nicht nach“ die Zeit im Rahmen, weil die Sonne Ende Juni um 05:15 und Ende Dezember erst um 08:15 aufgeht. Das Feld „Bedienung vor Ort“ (23.11.2026) meldet zwei Dinge: dass sich ein Rollladen bewegt hat, ohne dass der Zeitplan etwas gesendet hat, und dass eine eigene Fahrt abseits ihres Ziels endete – dann wurde sie unterwegs gestoppt. Die Tasten am Aktor selbst lassen sich nicht auslesen: sie sind nur mit dem eigenen Fahrkanal verknüpft und melden der Zentrale nichts. Endet eine Fahrt abseits ihres Ziels, fährt das Skript einmal nach, sofern „unvollständige Fahrt automatisch nachfahren“ auf AN steht – das zählt nur einen Versuch je Fahrt, damit es sich nicht mit jemandem im Haus überkreuzt, der den Rollladen absichtlich angehalten hat. In beiden Protokollfeldern kann man mit dem Mausrad blättern (40 Fahrten, 30 Bedienungen vor Ort).</span></div>' % FONT)

def widget(html, left, top, width, height):
    return {"tpl": "tplHtml",
            "data": {"g_fixed": True, "g_visibility": False, "g_css_font_text": False, "g_css_background": False, "g_css_shadow_padding": False, "g_css_border": False,
                     "g_gestures": False, "g_signals": False, "g_last_change": False, "visibility-cond": "==", "visibility-val": 1, "visibility-groups-action": "hide",
                     "html": html, "bindings": ["html"]},
            "style": {"left": "%dpx" % left, "top": "%dpx" % top, "width": "%dpx" % width, "height": "%dpx" % height, "z-index": "1", "bindings": []},
            "widgetSet": "basic"}

if __name__ == "__main__":
    out = sys.argv[1]; widgets = {}; n = [1]
    def add(html, l, t, w, h):
        widgets["w%05d" % n[0]] = widget(html, l, t, w, h); n[0] += 1
    add(header(), 30, 14, 1540, 92)
    for i, t in enumerate(tiles()): add(t, 30 + i * 390, 124, 370, 108)
    X = [30, 550, 1070]
    ZEILEN = (len(rooms) + 2) // 3; ZH = 272 + 420 + 16          # 3 Karten je Zeile (Zeitplan 400 px seit 09.11.2026 nachmittags: Grenzen auf zwei Zeilen)
    for i, r in enumerate(rooms):
        yy = 252 + (i // 3) * ZH
        add(teil_bedienung(r), X[i % 3], yy, 500, 272)
        add(teil_zeitplan(r), X[i % 3], yy + 272, 500, 420)
    y = 252 + (ZEILEN - 1) * ZH + 272 + 420 + 28
    add(protokoll(), 30, y, 1540, 180); y += 180 + 16
    add(handprotokoll(), 30, y, 1540, 240); y += 240 + 16
    add(footer(), 30, y, 1540, 150)      # 23.11.2026: 116 -> 150, der Text um Nachfahren/Scrollen braucht eine Zeile mehr
    json.dump({"widgets": widgets, "sizey": y + 150 + 30}, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("Rollladen (Schwiegereltern):", len(widgets), "Widgets, sizey", y + 150 + 30)
