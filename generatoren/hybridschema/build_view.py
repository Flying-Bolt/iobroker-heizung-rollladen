#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Baut die vis-2-View  main#Hybridschema.

Eingabe : vv.json      (Abzug von vis-2.0/main/vis-views.json)
Ausgabe : vv_neu.json  (mit der neuen View; vorhandene wird ersetzt)

Das Schema besteht aus fuenf uebereinanderliegenden SVG-Bildern. Sichtbar
ist immer genau eines - gesteuert ueber 0_userdata.0.Hybridschema.Modus.

Geometrie: die SVG sind 1600 x 1200 und liegen 1:1 bei (BX, BY).
Alle Ueberlagerungen rechnen in SVG-Koordinaten + (BX, BY), damit sie
auf den im Bild vorgesehenen Platzhalterfeldern sitzen.
"""
import json, sys, copy

VIEW   = "Heizung"            # 21.11.2026: die neue View heisst jetzt Heizung,
                              # die alte wurde zu Heizung_Schema_alt (des Besitzers Link)
BX, BY = 40, 200          # linke obere Ecke des Schemabildes
SVGW, SVGH = 1600, 1200

DP = "0_userdata.0.Hybridschema."

MODI = [
    ("standby",        "Standby"),
    ("wp_heizen",      "WP Heizen"),
    ("wp_warmwasser",  "WP Warmwasser"),
    ("gas_heizen",     "Gas Heizen"),
    ("gas_warmwasser", "Gas Warmwasser"),
]

# ---------------------------------------------------------------- Hilfen
_n = [3200]
def wid():
    _n[0] += 1
    return "w%05d" % _n[0]

def grund():
    """Pflichtfelder, die jedes vis-Widget mitbringt."""
    d = {
        "g_fixed": False, "g_visibility": False, "g_css_font_text": False,
        "g_css_background": False, "g_css_shadow_padding": False,
        "g_css_border": False, "g_gestures": False, "g_signals": False,
        "g_last_change": False,
        "visibility-cond": "==", "visibility-val": 1,
        "visibility-groups-action": "hide",
        "refreshInterval": "0",
    }
    for i in range(3):
        d["signals-cond-%d" % i] = "=="
        d["signals-val-%d" % i] = True
        d["signals-icon-%d" % i] = "/vis/signals/lowbattery.png"
        d["signals-icon-size-%d" % i] = 0
        d["signals-blink-%d" % i] = False
        d["signals-horz-%d" % i] = 0
        d["signals-vert-%d" % i] = 0
        d["signals-hide-edit-%d" % i] = False
    d["lc-type"] = "last-change"; d["lc-is-interval"] = True
    d["lc-is-moment"] = False; d["lc-format"] = ""
    d["lc-position-vert"] = "top"; d["lc-position-horz"] = "right"
    d["lc-offset-vert"] = 0; d["lc-offset-horz"] = 0
    d["lc-font-size"] = "12px"; d["lc-font-family"] = ""
    d["lc-font-style"] = ""; d["lc-bkg-color"] = ""; d["lc-color"] = ""
    d["lc-border-width"] = "0"; d["lc-border-style"] = ""
    d["lc-border-color"] = ""; d["lc-border-radius"] = 10; d["lc-zindex"] = 0
    d["bindings"] = []
    return d

def stil(l, t, w, h, z=2, **extra):
    s = {"left": "%dpx" % l, "top": "%dpx" % t,
         "width": "%dpx" % w, "height": "%dpx" % h,
         "z-index": z, "bindings": []}
    s.update(extra)
    return s

W = {}
def lege(tpl, data, style, widgetset="basic"):
    i = wid()
    W[i] = {"tpl": tpl, "data": data, "style": style, "widgetSet": widgetset}
    return i

def html(text, l, t, w, h, z=4):
    d = grund(); d["html"] = text
    return lege("tplHtml", d, stil(l, t, w, h, z))

# ---------------------------------------------------------------- Schrift
SCHRIFT = "RobotoCondensed-Light,'Roboto Condensed',Roboto,sans-serif"

def kachel(titel, zeile1, zeile2=None):
    """Inhalt eines Platzhalterfeldes im Bild (Hintergrund bleibt frei,
       den Rahmen zeichnet schon das SVG)."""
    z2 = ('<div style="font-size:12.5px;color:#7c8899;line-height:1.1">%s</div>'
          % zeile2) if zeile2 else ""
    return ('<div style="width:100%%;height:100%%;display:flex;flex-direction:column;'
            'align-items:center;justify-content:center;font-family:%s;'
            'box-sizing:border-box;padding:2px 6px">'
            '<div style="font-size:12.5px;color:#94a3b8;letter-spacing:.3px;'
            'line-height:1.15">%s</div>'
            '<div style="font-size:19px;color:#e8edf3;font-weight:700;'
            'line-height:1.2">%s</div>%s</div>') % (SCHRIFT, titel, zeile1, z2)

def chip(inhalt):
    return ('<div style="width:100%%;height:100%%;display:flex;align-items:center;'
            'justify-content:center;font-family:%s;font-size:15px;font-weight:700;'
            'color:#e8edf3;background:rgba(15,23,42,.85);border:1px solid #64748b;'
            'border-radius:6px;box-sizing:border-box">%s</div>') % (SCHRIFT, inhalt)

def zeile(bez, wert):
    return ('<div style="display:flex;justify-content:space-between;'
            'font-family:%s;font-size:15px;line-height:1.55;'
            'border-bottom:1px solid #22272e">'
            '<span style="color:#8f9bab">%s</span>'
            '<span style="color:#e8edf3;font-weight:700">%s</span></div>'
            ) % (SCHRIFT, bez, wert)

# ================================================================ Aufbau
def baue(alt):
    # ---------------------------------------------------------- Kopfzeile
    nav = copy.deepcopy(alt["Heizung_Schema_alt"]["widgets"]["w00319"])
    nav["style"] = stil(2, 3, 1050, 28, 1)
    W[wid()] = nav

    # Datum und Uhr aus der alten View uebernehmen. WICHTIG: den Stil der
    # Quelle behalten und nur Lage/Groesse ueberschreiben - stil() baut ein
    # frisches Dict, dabei gingen font-size/color/text-align verloren und die
    # Uhr erbte eine Riesenschrift quer ueber dem Untertitel (21.11.2026).
    for quelle, (l, t, w, h) in (("w00345", (1700, 11, 200, 24)),
                                 ("w00344", (1740, 36, 160, 20))):
        c = copy.deepcopy(alt["Heizung_Schema_alt"]["widgets"][quelle])
        s_alt = dict(c.get("style") or {})
        s_alt.update(stil(l, t, w, h, 1))
        c["style"] = s_alt
        W[wid()] = c

    html('<div style="font-family:%s;color:#fff">'
         '<span style="font-size:52px">Hybridheizung &mdash; Anlagenschema</span>'
         '<span style="font-size:22px;color:#8f8f8f;margin-left:18px">'
         'Fünf Betriebsarten, umschaltbar von Hand oder selbsttätig aus den eBUS-Daten'
         '</span><div style="border-bottom:3px solid #ee2b2b;margin-top:6px"></div>'
         '</div>' % SCHRIFT, 40, 42, 1900, 100, 2)

    # ------------------------------------------------------------ Knöpfe
    def knopf(l, t, w, h, beschriftung, oid, wert, aktiv_bindung, farbe_an):
        d = grund()
        d.update({
            "oid": oid, "value": wert,
            "buttontext": beschriftung,
            "buttonStyle": "raised",
            "vibrateOnMobilDevices": "50",
            "textFontFamily": "RobotoCondensed-Regular",
            "textFontSize": "17",
            "mdwButtonPrimaryColor": aktiv_bindung,
            "mdwButtonSecondaryColor": "#ffffff",
            "lockEnabled": False,
        })
        return lege("tplVis-materialdesign-Button-State", d,
                    stil(l, t, w, h, 6), "vis-2-widgets-materialdesign")

    bx, bw, lu = 40, 196, 14
    # Automatik zuerst
    knopf(bx, 118, bw, 46, "Automatik",
          DP + "Automatik", "true",
          "{a:%sAutomatik;a===true?'#1b5e20':'#39414d'}" % DP, None)
    for i, (schl, bez) in enumerate(MODI):
        l = bx + (i + 1) * (bw + lu)
        knopf(l, 118, bw, 46, bez, DP + "Modus", schl,
              "{a:%sModus;b:%sAutomatik;(a==='%s'&&b!==true)?'#0d47a1':(a==='%s'?'#37474f':'#39414d')}"
              % (DP, DP, schl, schl), None)

    # ------------------------------------------------- Zustandsfeld rechts
    html('<div style="width:100%%;height:100%%;background:#12161c;'
         'border:1px solid #2b323b;border-radius:8px;box-sizing:border-box;'
         'padding:8px 14px;font-family:%s">'
         '<div style="font-size:13px;color:#8f9bab;letter-spacing:.4px">BETRIEBSART</div>'
         '<div style="font-size:21px;color:#e8edf3;font-weight:700;line-height:1.25">'
         '{a:%sModus;a===\'standby\'?\'Bereitschaft\':(a===\'wp_heizen\'?\'Wärmepumpe heizt\':'
         '(a===\'wp_warmwasser\'?\'Wärmepumpe macht Warmwasser\':(a===\'gas_heizen\'?\'Gaskessel heizt\':'
         '(a===\'gas_warmwasser\'?\'Gaskessel macht Warmwasser\':a))))}</div>'
         '<div style="font-size:14px;color:#8f9bab;line-height:1.35;margin-top:2px">'
         '{a:%sGrund;a}</div>'
         '<div style="font-size:12.5px;color:#64748b;margin-top:2px">'
         '{a:%sAutomatik;a===true?\'Automatik ein\':\'Handbetrieb\'} &middot; Stand {a:%sStand;a}</div>'
         '</div>' % (SCHRIFT, DP, DP, DP, DP), 1290, 112, 670, 86, 6)

    # ------------------------------------------------- die fünf Schemabilder
    for schl, _bez in MODI:
        d = grund()
        d["src"] = "/vis-2.0/main/img/hybrid_%s.svg" % schl
        d["g_visibility"] = True
        d["visibility-oid"] = DP + "Modus"
        d["visibility-cond"] = "=="
        d["visibility-val"] = schl
        lege("tplImage", d, stil(BX, BY, SVGW, SVGH, 1))

    # --------------------------------- Platzhalterfelder (SVG y = 1010, h 62)
    felder = [
        (55, 260, "W\u00e4rmepumpe",
         "{a:ebus.1.hmu.messages.PowerConsumptionHmu.fields.value.value;Math.round(a*1000)} W",
         "{a:ebus.1.hmu.messages.RunDataStatuscode.fields.value.value;a==='standby'?'Bereitschaft':a}"),
        (365, 240, "Hydraulikstation",
         "{a:ebus.1.ctlv3.messages.SystemFlowTemp.fields.value.value;a.toFixed(1)} \u00b0C",
         "Druck {a:ebus.1.ctlv3.messages.WaterPressure.fields.value.value;a.toFixed(2)} bar"),
        (655, 270, "Warmwasserspeicher",
         "{a:ebus.1.ctlv3.messages.HwcStorageTemp.fields.value.value;a.toFixed(1)} \u00b0C",
         "Soll {a:ebus.1.ctlv3.messages.HwcTempDesired.fields.value.value;a} \u00b0C"),
        (975, 265, "Gaskessel",
         "{a:0_userdata.0.Hybridschema.Gas_W;Math.round(a)} W",
         "{a:0_userdata.0.Hybridschema.Gas_Status;a}"),
        (1290, 255, "Heizkreis Vorlauf",
         "{a:ebus.1.ctlv3.messages.Hc1FlowTemp.fields.value.value;a.toFixed(1)} \u00b0C",
         "Soll {a:ebus.1.ctlv3.messages.Hc1ActualFlowTempDesired.fields.value.value;a.toFixed(1)} \u00b0C"),
    ]
    for sx, sw, titel, z1, z2 in felder:
        html(kachel(titel, z1, z2), BX + sx, BY + 1010, sw, 62, 5)

    # ------------------------------------------- Fühlerwerte an R1, R2, R9
    # R9 rechts neben dem Fühlerkreis, R1/R2 darüber
    html(chip("{a:ebus.1.vr_71.messages.SensorData2.fields.s9.value;a.toFixed(1)} °C"),
         BX + 980, BY + 492, 80, 26, 5)
    html(chip("{a:ebus.1.vr_71.messages.SensorData1.fields.s1.value;a.toFixed(1)} °C"),
         BX + 1232, BY + 566, 80, 26, 5)
    html(chip("{a:ebus.1.vr_71.messages.SensorData1.fields.s2.value;a.toFixed(1)} °C"),
         BX + 1322, BY + 566, 80, 26, 5)

    # ------------------------------------------------ Tafeln rechts
    # 27.11.2026: Sieben Bindungen waren seit 42 Tagen eingefroren
    # (hmu.FlowTemp, FlowPressure, RunDataFan1Speed, CurrentConsumedPower,
    #  CurrentYieldPower, CopHc, CopHwc). Von 56 hmu-Datenpunkten leben nur
    # fuenf. Ersetzt durch die lebenden Werte aus dem Reglerkreis ctlv3.
    # REGEL: jede neue Bindung vorher mit "iobroker state get" auf den
    # Zeitstempel pruefen, nicht nur auf den Wert.
    wp = [
        ("Betriebszustand",  "{a:ebus.1.hmu.messages.RunDataStatuscode.fields.value.value;a==='standby'?'Bereitschaft':a}"),
        ("Aufnahme",         "{a:ebus.1.hmu.messages.PowerConsumptionHmu.fields.value.value;(a*1000).toFixed(0)} W"),
        ("Verdichter",       "{a:ebus.1.hmu.messages.RunDataCompressorSpeed.fields.value.value;Math.round(a*60)} U/min"),
        ("Luft am Verdampfer","{a:ebus.1.hmu.messages.RunDataAirInletTemp.fields.value.value;a.toFixed(1)} \u00b0C"),
        ("Zirkulationspumpe","{a:ebus.1.hmu.messages.StatusCirPump.fields.value.value;a?'l\u00e4uft':'aus'}"),
        ("Au\u00dfentemperatur",  "{a:ebus.1.ctlv3.messages.DisplayedOutsideTemp.fields.value.value;a.toFixed(1)} \u00b0C"),
        ("Mittel \u00fcber 24 h",  "{a:ebus.1.ctlv3.messages.OutsideTempAvg.fields.value.value;a.toFixed(1)} \u00b0C"),
        # Die Aufnahme wird vom Bus nur sporadisch nachgeliefert (im Standby
        # teils stundenlang nicht). Der ioBroker-Zeitstempel taeuscht Frische
        # vor, weil der Adapter den alten Wert neu schreibt - deshalb steht
        # hier der ECHTE Lesezeitpunkt aus "lastup" daneben.
        ("Aufnahme gemessen", "{a:ebus.1.hmu.messages.PowerConsumptionHmu.lastup;a}"),
    ]
    anlage = [
        ("Systemvorlauf",    "{a:ebus.1.ctlv3.messages.SystemFlowTemp.fields.value.value;a.toFixed(1)} \u00b0C"),
        ("Heizkreisvorlauf", "{a:ebus.1.ctlv3.messages.Hc1FlowTemp.fields.value.value;a.toFixed(1)} \u00b0C"),
        ("Vorlauf-Soll HK1", "{a:ebus.1.ctlv3.messages.Hc1ActualFlowTempDesired.fields.value.value;a.toFixed(1)} \u00b0C"),
        ("Heizkreispumpe",   "{a:ebus.1.ctlv3.messages.Hc1PumpStatus.fields.value.value;a?'l\u00e4uft':'aus'}"),
        ("Anlagendruck",     "{a:ebus.1.ctlv3.messages.WaterPressure.fields.value.value;a.toFixed(2)} bar"),
        ("Systemvorlauf S1", "{a:ebus.1.vr_71.messages.SensorData1.fields.s1.value;a.toFixed(1)} \u00b0C"),
        ("Nach Mischer S2",  "{a:ebus.1.vr_71.messages.SensorData1.fields.s2.value;a.toFixed(1)} \u00b0C"),
        ("Speicher S9",      "{a:ebus.1.vr_71.messages.SensorData2.fields.s9.value;a.toFixed(1)} \u00b0C"),
        ("Warmwasser-Soll",  "{a:ebus.1.ctlv3.messages.HwcTempDesired.fields.value.value;a} \u00b0C"),
    ]
    bus = [
        ("eBUS-Signal",      "{a:ebus.1.global.signal;a?'erfasst':'FEHLT'}"),
        ("Letzte Daten",     "{a:ebus.1.global.lastup;a}"),
        ("St\u00f6rung Regler",   "{a:ebus.1.ctlv3.messages.Currenterror.fields.error.value;(a===null||a===undefined||a==='')?'keine':a}"),
        ("St\u00f6rung W\u00e4rmepumpe","{a:ebus.1.hmu.messages.Currenterror.fields.error.value;(a===null||a===undefined||a==='')?'keine':a}"),
    ]

    def kopf(t):
        return ('<div style="font-family:%s;font-size:13px;color:#8f9bab;'
                'letter-spacing:.4px;border-bottom:2px solid #ee2b2b;'
                'padding-bottom:4px;margin-bottom:6px">%s</div>' % (SCHRIFT, t))

    def tafel(titel, teil, l, t, w, h):
        inhalt = kopf(titel) + "".join(zeile(b, v) for b, v in teil)
        html('<div style="width:100%%;height:100%%;background:#12161c;'
             'border:1px solid #2b323b;border-radius:8px;box-sizing:border-box;'
             'padding:10px 14px;overflow:hidden">%s</div>' % inhalt,
             l, t, w, h, 4)

    tafel("W\u00c4RMEPUMPE",            wp,     1680, BY,       280, 296)
    tafel("ANLAGE UND HEIZKREIS",  anlage, 1680, BY + 308, 280, 328)
    tafel("EBUS UND ST\u00d6RUNGEN",    bus,    1680, BY + 648, 280, 172)

    # ------------------------------------------------ Hinweis zum Gaskessel
    html('<div style="width:100%%;height:100%%;background:#1a1410;'
         'border:1px solid #5a4630;border-radius:8px;box-sizing:border-box;'
         'padding:10px 14px;font-family:%s;font-size:13px;color:#c8b9a4;'
         'line-height:1.4;overflow:hidden">'
         '<b style="color:#e0a85a">Wie der Gaskessel erkannt wird</b><br>'
         'Der Kessel (ecoVIT exclusiv VKK 226/4 E) h\u00e4ngt \u00fcber den Buskoppler '
         'VR 32/3 am Bus und sendet <b>keine eigenen Messwerte</b>. Ob er brennt, '
         'wird aus seinem Stromz\u00e4hler geschlossen &mdash; Shelly Pro 2PM '
         '<i>XXXXXXXXXXXX</i>, Kanal 1. Ruhewert 21,4&nbsp;W, Betrieb 26&ndash;92&nbsp;W; '
         'Schwellen \u00fcber <i>Gas_Ein_W</i> / <i>Gas_Aus_W</i>.<br>'
         '<b style="color:#e0a85a">Das ist ein Schluss, kein Messwert.</b> '
         'Zwischen Ruhe und Betrieb liegen nur 7&nbsp;W, eine Taktpause sieht aus '
         'wie Betrieb. Der <b>Gasz\u00e4hler unten ist der einzige harte Beleg</b>: '
         'flie\u00dft Gas, brennt der Brenner.'
         '<div style="margin-top:8px;border-top:1px solid #3a2f22;padding-top:6px">'
         '<span style="color:#8f9bab">Kessel jetzt</span> '
         '<b style="color:#e8edf3">{a:0_userdata.0.Hybridschema.Gas_W;Math.round(a)} W '
         '&middot; {a:0_userdata.0.Hybridschema.Gas_Status;a}</b><br>'
         '<span style="color:#8f9bab">Gasdurchfluss</span> '
         '<b style="color:#e8edf3">{a:mqtt.0.Gasmeter.main.rate_per_time_unit;a>0?(a*60).toFixed(2)+" m\u00b3/h - Brenner L\u00c4UFT":"0 - kein Gasfluss"}</b>'
         '</div></div>' % SCHRIFT, 1680, BY + 832, 280, 368, 4)

    # ================================================== unterhalb des Bildes
    UY = 1430          # Oberkante des neuen Bereichs (Bild endet bei 1400)

    # ---- Warnband Reglerzeit -------------------------------------------
    # Der Versatz wird im Skript gegen den LESEZEITPUNKT gerechnet
    # (ebus.1.ctlv3.messages.Time.lastup), nicht gegen "jetzt" - sonst
    # schwankt er um die Abfrageluecke des Reglers.
    html('<div style="width:100%%;height:100%%;box-sizing:border-box;'
         'border-radius:8px;padding:12px 18px;font-family:%s;'
         'display:flex;align-items:center;gap:18px;'
         'background:{a:0_userdata.0.Hybridschema.Zeitversatz_Min;Math.abs(a)>5?"#2a1a10":"#101a12"};'
         'border:1px solid {a:0_userdata.0.Hybridschema.Zeitversatz_Min;Math.abs(a)>5?"#8a5a2a":"#2a5a3a"}">'
         '<div style="font-size:26px">'
         '{a:0_userdata.0.Hybridschema.Zeitversatz_Min;Math.abs(a)>5?"\u26a0":"\u2713"}</div>'
         '<div style="flex:1">'
         '<div style="font-size:18px;font-weight:700;'
         'color:{a:0_userdata.0.Hybridschema.Zeitversatz_Min;Math.abs(a)>5?"#e0a85a":"#7fd1a0"}">'
         '{a:0_userdata.0.Hybridschema.Zeitversatz_Text;a}</div>'
         '<div style="font-size:13px;color:#8f9bab;margin-top:2px">'
         'Regleruhr {a:0_userdata.0.Hybridschema.Reglerzeit;a} &nbsp;&middot;&nbsp; '
         'die Anlage kennt nur ihre eigene Uhr &mdash; \u00fcber den eBUS ist sie '
         '<b>nicht</b> stellbar, das geht nur am Reglerdisplay oder in der App.'
         '</div></div></div>' % SCHRIFT, 40, UY, 1920, 72, 6)

    # ---- drei Tafeln nebeneinander --------------------------------------
    TY, TH, TW = UY + 88, 318, 620

    # (1) Anlage: Typbezeichnungen - rein statisch, keine Bindungen
    typen = [
        ("W\u00e4rmepumpe au\u00dfen",   "aroTHERM Split VWL 75/5 AS S2"),
        ("Hydraulikstation",   "VWL 77/5 IS"),
        ("Gas-Brennwertkessel","ecoVIT exclusiv VKK 226/4 E"),
        ("Buskoppler",         "VR 32/3"),
        ("Systemregler",       "sensoCOMFORT VRC 720/3"),
        ("Mischermodul",       "VR 71"),
        ("Internetmodul",      "sensoNET VR 921"),
        ("Warmwasserspeicher", "uniSTOR plus VIH R 200/6 B, 200 l"),
        ("Heizleistung WP",    "5,78 kW bei A7/W35, COP 4,58"),
        ("Leistung Kessel",    "6,3 bis 21,3 kW (80/60 \u00b0C)"),
        ("Eingebaut",          "2024, Hydraulikschema 16"),
    ]
    tafel("ANLAGE \u2014 VAILLANT-TYPEN", typen, 40, TY, TW, TH)

    # (2) Regelung und Zeiten
    regelung = [
        ("Raumtemp. Zone 1 (Regler)","{a:ebus.1.ctlv3.messages.Z1RoomTemp.fields.value.value;a.toFixed(1)} \u00b0C"),
        ("Raum-Soll",          "{a:ebus.1.ctlv3.messages.Z1ActualRoomTempDesired.fields.value.value;a} \u00b0C"),
        ("Betriebsart Heizen", "{a:ebus.1.ctlv3.messages.Z1OpMode.fields.value.value;a==='auto'?'Automatik':a}"),
        ("Betriebsart Wasser", "{a:ebus.1.ctlv3.messages.HwcOpMode.fields.value.value;a==='auto'?'Automatik':a}"),
        ("Heizkurve",          "{a:ebus.1.ctlv3.messages.Hc1HeatCurve.fields.value.value;a}"),
        ("Vorlauf min / max",  "{a:ebus.1.ctlv3.messages.Hc1MinFlowTempDesired.fields.value.value;a} / {b:ebus.1.ctlv3.messages.Hc1MaxFlowTempDesired.fields.value.value;b} \u00b0C"),
        ("Reglerzeit",         "{a:0_userdata.0.Hybridschema.Reglerzeit;a}"),
        ("Zeitversatz",        "{a:0_userdata.0.Hybridschema.Zeitversatz_Min;a>0?'+'+a+' min':a+' min'}"),
    ]
    tafel("REGELUNG UND ZEITEN", regelung, 40 + TW + 20, TY, TW, TH)

    # (3) Zaehlwerke
    zaehler = [
        ("Verdichter Heizen",  "{a:ebus.1.hmu.messages.CompressorHc.fields.runtime.value;Math.round(a/60)} h"),
        ("Starts Heizen",      "{a:ebus.1.hmu.messages.CompressorHc.fields.cycles.value;a}"),
        ("Verdichter Wasser",  "{a:ebus.1.hmu.messages.CompressorHwc.fields.runtime.value;Math.round(a/60)} h"),
        ("Starts Wasser",      "{a:ebus.1.hmu.messages.CompressorHwc.fields.cycles.value;a}"),
        ("Gasz\u00e4hler",         "{a:mqtt.0.Gasmeter.main.value;a.toFixed(3)} m\u00b3"),
        ("Gasdurchfluss",      "{a:mqtt.0.Gasmeter.main.rate_per_time_unit;(a*60).toFixed(2)} m\u00b3/h"),
    ]
    tafel("Z\u00c4HLWERKE", zaehler, 40 + 2 * (TW + 20), TY, TW, TH)

    # Fussnote: was die Anlage NICHT misst
    html('<div style="width:100%%;height:100%%;box-sizing:border-box;'
         'font-family:%s;font-size:13px;color:#7c8899;padding:6px 4px;'
         'line-height:1.45">'
         '<b style="color:#8f9bab">Was die Anlage nicht misst:</b> Es gibt '
         '<b>keinen W\u00e4rmemengenz\u00e4hler</b> &mdash; die tats\u00e4chliche Jahresarbeitszahl '
         'ist damit nicht berechenbar; die oben genannte Leistungszahl ist ein '
         'Pr\u00fcfstandswert des Herstellers. Der <b>Bivalenzpunkt</b> (ab welcher '
         'Au\u00dfentemperatur der Kessel \u00fcbernimmt) ist \u00fcber den eBUS nicht lesbar und '
         'steht nur im Installateurmen\u00fc. Von 56 Datenpunkten der W\u00e4rmepumpe '
         'liefern nur <b>f\u00fcnf</b> noch frische Werte &mdash; die \u00fcbrigen sind Karteileichen '
         'und werden hier bewusst nicht angezeigt.<br>'
         '<b style="color:#8f9bab">Zwei Werte, die man leicht falsch liest:</b> '
         'Die <i>Raumtemperatur Zone 1</i> stammt vom F\u00fchler <b>im Regler</b> '
         '(Heizungsraum) &mdash; sie ist <b>nicht</b> die Raumtemperatur der Wohnr\u00e4ume, '
         'die \u00fcber Homematic IP geregelt werden, und darf nicht mit ihnen verglichen '
         'werden. Und <i>Gaskessel in Betrieb</i> hei\u00dft nur, dass der Kessel Strom '
         'zieht; ob der Brenner wirklich l\u00e4uft, sagt allein der <b>Gasdurchfluss</b>.'
         '</div>' % SCHRIFT, 40, TY + TH + 12, 1920, 112, 4)

    return {
        "settings": {
            "style": {"background_class": "", "background": "#000000"},
            "sizex": "2000", "sizey": "2000",
            "theme": "redmond",
        },
        "widgets": W,
        "name": VIEW,
    }


def main():
    alt = json.load(open("vv.json", encoding="utf-8"))
    alt[VIEW] = baue(alt)
    json.dump(alt, open("vv_neu.json", "w", encoding="utf-8"),
              ensure_ascii=False, separators=(",", ":"))
    print("View %s gebaut: %d Widgets" % (VIEW, len(W)))

if __name__ == "__main__":
    main()
