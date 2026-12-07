// ====================================================================
//  Hybridschema - Betriebsart der Hybridheizung aus den eBUS-Daten
//  ableiten und als Modus fuer die View main#Hybridschema hinterlegen.
//
//  Fuenf Modi:  standby | wp_heizen | wp_warmwasser
//               gas_heizen | gas_warmwasser
//
//  Das Skript schreibt den Modus NUR, solange
//  0_userdata.0.Hybridschema.Automatik = true ist. Ein Knopfdruck in
//  der View schaltet Automatik ab und setzt den Modus von Hand.
//
//  Quellen (nur lesend):
//    Waermepumpe   ebus.1.hmu...RunDataStatuscode   (eindeutig, live)
//    Gaskessel     Shelly "Gasheizung" (XXXXXXXXXXXX, Kanal 1)
//                  -> KEIN eBUS-Signal vorhanden, siehe Kopf unten
//  Angelegt 21.11.2026
// ====================================================================

const DP        = '0_userdata.0.Hybridschema.';
const TAKT_SEK  = 30;

// --- Quellen ---------------------------------------------------------
const Q_STATUS  = 'ebus.1.hmu.messages.RunDataStatuscode.fields.value.value';
const Q_GAS_W   = 'shelly.0.shellypro2pm#XXXXXXXXXXXX#1.Relay1.Power';
const Q_SPEICHER= 'ebus.1.ctlv3.messages.HwcStorageTemp.fields.value.value';
const Q_WW_SOLL = 'ebus.1.ctlv3.messages.HwcTempDesired.fields.value.value';
const Q_WW_HYST = 'ebus.1.ctlv3.messages.CylinderChargeHyst.fields.value.value';
const Q_HKPUMPE = 'ebus.1.ctlv3.messages.Hc1PumpStatus.fields.value.value';
const Q_SIGNAL  = 'ebus.1.global.signal';
// Gasdurchfluss aus dem Kamerazaehler - der einzige unabhaengige Beleg
// dafuer, ob der Brenner wirklich laeuft (Messabstand 5 Minuten).
const Q_GAS_FLUSS = 'mqtt.0.Gasmeter.main.rate_per_time_unit';

// Flammensignal AUS DEM GERAET (eigene 18.v32.csv, Adresse 18, alle 2 Min abgefragt).
// Seit 05.12.2026 die ERSTE Bedingung - Auftrag Besitzer "530 auch machen, flame als bedingung",
// gedeckt durch die vorab festgelegte Regel aus Handbuch 40.14:
//   Vorlauf im Mittel deutlich positiv UND Antwortquote ueber 90 %  ->  Flamme als Bedingung.
// Gemessen am 05.12.2026 ueber 16,7 Stunden (502 Messpunkte): Antwortquote 100,0 %,
// Vorlauf im Mittel +2,3 Min, Nachlauf des Gasflusses +3,9 Min, 4 von 5 Phasen positiv.
// Der Gasfluss bleibt Rueckfallebene, der Strom die letzte.
const Q_FLAMME        = 'ebus.1.v32.messages.Flame.fields.value.value';
const Q_FLAMME_LASTUP = 'ebus.1.v32.messages.Flame.lastup';

// Wie alt darf die Flammenantwort sein? Vier Abfragezyklen (4 x 2 Min).
// WARUM UEBERHAUPT EINE ALTERSGRENZE: Bleibt die Antwort des Geraetes aus, BEHAELT der
// Datenpunkt seinen alten Wert - ein "brennt" koennte also beliebig alt sein. Maszgeblich
// ist deshalb allein `lastup` (der echte Lesezeitpunkt vom Bus); `ts` taugt hier NICHT,
// weil der eBUS-Adapter seine States auch ohne neue Busdaten zyklisch neu schreibt.
const FLAMME_MAX_ALTER_MIN = 8;

// Reglerzeit (Befund 27.11.2026: die Regleruhr lief 59 Minuten vor, dadurch
// greifen alle Zeitprogramme eine Stunde zu frueh). Wird jetzt staendig
// nachgerechnet, damit ein Abdriften sofort auffaellt.
const Q_REG_ZEIT  = 'ebus.1.ctlv3.messages.Time.fields.value.value';
const Q_REG_DATUM = 'ebus.1.ctlv3.messages.Date.fields.value.value';
const Q_REG_LASTUP = 'ebus.1.ctlv3.messages.Time.lastup';
const ZEIT_TOLERANZ_MIN = 5;

// Wie alt darf die Angabe des Gaszaehlers sein, damit sie noch gilt? Drei
// Messabstaende (3 x 5 Min); danach gilt der Zaehler als stumm und es wird auf den
// Strom zurueckgefallen.
const FLUSS_MAX_ALTER_MIN = 15;

// Gedaechtnis fuer die Schalthysterese des Gaskessels (nur noch Rueckfallebene)
let gasLaeuft = false;
// Gedaechtnis fuer den Verlauf der Speichertemperatur (Ladeerkennung)
let speicherVorher = null;
let speicherVorherZeit = 0;

function zahl(id, ersatz) {
    const s = getState(id);
    if (!s || s.val === null || s.val === undefined) return ersatz;
    const v = parseFloat(s.val);
    return isNaN(v) ? ersatz : v;
}

function text(id) {
    const s = getState(id);
    return (s && s.val !== null && s.val !== undefined) ? String(s.val) : '';
}

// Alter eines eBUS-Datenpunktes in Minuten, gerechnet aus seinem `lastup`.
// `lastup` steht im deutschen Format "5.12.2026, 07:12:45"; ohne auswertbare
// Angabe gilt der Wert als uralt (1e9), damit auf die naechste Ebene gefallen wird.
function lastupAlterMin(id) {
    const s = getState(id);
    if (!s || s.val === null || s.val === undefined) return 1e9;
    const m = String(s.val).match(/(\d{1,2})\.(\d{1,2})\.(\d{4}),?\s+(\d{1,2}):(\d{2}):(\d{2})/);
    if (!m) return 1e9;
    const d = new Date(+m[3], +m[2] - 1, +m[1], +m[4], +m[5], +m[6]);
    if (isNaN(d.getTime())) return 1e9;
    return (Date.now() - d.getTime()) / 60000;
}

// --- Laeuft der Gaskessel? -------------------------------------------
// Der Kessel haengt nicht am eBUS. Einziger Anhalt ist die Leistung
// seines Stromzaehlers: gemessener Ruhewert 21,4 W, im Betrieb 26-92 W
// (ein Jahr Aufzeichnung, sql.0 "Gasheizung"). Zwei Schwellen gegen
// Flattern, beide ueber Datenpunkte veraenderbar.
// 04.12.2026 (Auftrag Besitzer "nimm den Gasfluss als Bedingung"):
// Der Gasdurchfluss entscheidet, nicht mehr der Strom. Grund: Der Kessel zieht
// dauerhaft 37-38 W Grundlast, die alte Schwelle von 26 W lag DARUNTER. Damit galt
// er immer als "in Betrieb" und verdeckte im Schema jeden Waermepumpen-Heizbetrieb
// (belegt in Handbuch 40.10: 9 von 9 Messpunkten ueber der Schwelle, 0 mit Gasfluss).
//
// Der Zaehler misst alle 5 Minuten und schreibt den Datenpunkt in diesem Takt AUCH
// DANN, wenn der Wert gleich bleibt. Deshalb ist `ts` das Lebenszeichen des Zaehlers
// und NICHT `lc`: bei Brennerruhe steht `lc` tagelang still (am 04.12. um 10:00 lag
// es 864 Minuten zurueck, waehrend `ts` 4 Minuten alt war).
function gasBrennt() {
    const w     = zahl(Q_GAS_W, 0);
    const f     = getState(Q_GAS_FLUSS);
    const fluss = (f && f.val !== null && f.val !== undefined) ? parseFloat(f.val) : NaN;
    const alter = (f && f.ts) ? (Date.now() - f.ts) / 60000 : 1e9;   // Minuten

    // EBENE 1 (seit 05.12.2026): das Flammensignal des Geraetes selbst.
    // Es meldet im Mittel 2,3 Minuten frueher als der Gaszaehler und haengt am Ende
    // nicht nach; der Zaehler erkennt optisch nur alle 5 Minuten. Nur verwendet, wenn
    // die Antwort frisch ist UND wirklich ein Wahrheitswert vorliegt - das Geraet
    // liefert bei manchen Registern auch Rohzahlen (siehe CirPump = 100).
    const flS     = getState(Q_FLAMME);
    const flAlter = lastupAlterMin(Q_FLAMME_LASTUP);
    if (flS && typeof flS.val === 'boolean' && flAlter <= FLAMME_MAX_ALTER_MIN) {
        gasLaeuft = flS.val === true;
        return { an: gasLaeuft, watt: w, fluss: fluss, quelle: 'flamme', alter: flAlter };
    }

    // EBENE 2: der Gasdurchfluss (bis 05.12.2026 die erste Bedingung).
    if (!isNaN(fluss) && alter <= FLUSS_MAX_ALTER_MIN) {
        gasLaeuft = fluss > 0;
        return { an: gasLaeuft, watt: w, fluss: fluss, quelle: 'fluss' };
    }

    // EBENE 3: Flamme stumm UND Zaehler stumm (Kamera aus, MQTT weg) -> wie vor dem 04.12.2026
    // ueber den Strom, mit der alten Hysterese. Taugt nur grob und wird im Grund
    // ausdruecklich als Rueckfall gekennzeichnet.
    const ein = zahl(DP + 'Gas_Ein_W', 26);
    const aus = zahl(DP + 'Gas_Aus_W', 23);
    if (!gasLaeuft && w >= ein) gasLaeuft = true;
    else if (gasLaeuft && w < aus) gasLaeuft = false;
    return { an: gasLaeuft, watt: w, fluss: NaN, quelle: 'strom' };
}

// --- Wird der Warmwasserspeicher gerade geladen? ---------------------
// Zwei unabhaengige Anhaltspunkte: die Temperatur steigt messbar,
// oder sie liegt unter dem Einschaltpunkt (Soll minus Hysterese).
function speicherLaedt() {
    const jetzt = Date.now();
    const t     = zahl(Q_SPEICHER, null);
    if (t === null) return false;

    let steigt = false;
    if (speicherVorher !== null && jetzt - speicherVorherZeit >= 120000) {
        steigt = (t - speicherVorher) >= 0.3;
        speicherVorher = t;
        speicherVorherZeit = jetzt;
    } else if (speicherVorher === null) {
        speicherVorher = t;
        speicherVorherZeit = jetzt;
    }

    const soll = zahl(Q_WW_SOLL, 60);
    const hyst = zahl(Q_WW_HYST, 6);
    const unterSchwelle = t < (soll - hyst);

    return steigt || unterSchwelle;
}

// --- Modus bestimmen --------------------------------------------------
// Der Stromzaehler unterscheidet Brennerbetrieb und Grundlast nicht: zwischen
// Ruhelast (37-38 W) und Betrieb liegen zu wenige Watt. Der Gaszaehler schon -
// fliesst Gas, brennt der Brenner. Der Text nennt immer die Quelle der Aussage,
// damit in der View nachvollziehbar bleibt, woher sie kommt.
function gasText(gas) {
    if (gas.quelle === 'flamme') {
        const zusatz = isNaN(gas.fluss) ? '' : ', Gaszaehler ' + (gas.fluss * 60).toFixed(2) + ' m3/h';
        return (gas.an ? 'brennt' : 'aus')
               + ' (Flammensignal vom Geraet' + zusatz + ', ' + gas.watt + ' W)';
    }
    if (gas.quelle === 'strom') {
        return gas.watt + ' W - Gaszaehler stumm, nur ueber den Strom geschaetzt';
    }
    if (gas.an) {
        return 'brennt (' + (gas.fluss * 60).toFixed(2) + ' m3/h, ' + gas.watt + ' W)';
    }
    return 'aus, kein Gasfluss (' + gas.watt + ' W Grundlast)';
}

function bestimmeModus() {
    if (getState(Q_SIGNAL) && getState(Q_SIGNAL).val === false) {
        return { modus: 'standby', grund: 'eBUS ohne Signal - Anzeige auf Standby' };
    }

    const code = text(Q_STATUS);
    const gas  = gasBrennt();

    // 1. Der Gaskessel hat Vorrang, wenn er WIRKLICH BRENNT - dann ist er die Quelle,
    //    die man im Schema sehen will. Stromaufnahme genuegt dafuer seit 04.12.2026 nicht
    //    mehr (die Grundlast des Kessels verdeckte jeden Waermepumpen-Heizbetrieb), und
    //    seit 05.12.2026 entscheidet nicht mehr der Gaszaehler, sondern das Flammensignal
    //    des Geraetes - es meldet im Mittel 2,3 Minuten frueher. Staffelung:
    //    Flamme -> Gasfluss -> Strom, jede Ebene nur, wenn die darueber stumm ist.
    if (gas.an) {
        if (speicherLaedt()) {
            return { modus: 'gas_warmwasser',
                     grund: 'Gaskessel ' + gasText(gas) + ', Speicher wird geladen' };
        }
        return { modus: 'gas_heizen',
                 grund: 'Gaskessel ' + gasText(gas) + ', Heizbetrieb' };
    }

    // 2. Sonst entscheidet der Statuscode der Waermepumpe.
    if (code.indexOf('hwc') === 0) {
        return { modus: 'wp_warmwasser', grund: 'Waermepumpe: ' + deutsch(code) };
    }
    if (code.indexOf('heat') === 0 || code === 'deicing_active') {
        return { modus: 'wp_heizen', grund: 'Waermepumpe: ' + deutsch(code) };
    }
    if (code.indexOf('cool') === 0) {
        return { modus: 'standby',
                 grund: 'Kuehlbetrieb (' + deutsch(code) + ') - dafuer gibt es kein Bild' };
    }

    return { modus: 'standby', grund: 'Waermepumpe: ' + deutsch(code || 'unbekannt') +
                                      ', Gaskessel ' + gasText(gas) };
}

// --- Statuscode auf Deutsch ------------------------------------------
function deutsch(code) {
    const m = {
        'standby'                      : 'Bereitschaft',
        'frost_protect'                : 'Frostschutz',
        'heat_prerun'                  : 'Heizen, Vorlauf',
        'heat_compressor_active'       : 'Heizen, Verdichter laeuft',
        'heat_compressor_blocked'      : 'Heizen, Verdichter gesperrt',
        'heat_compressor_shutdown'     : 'Heizen, Verdichter aus',
        'heat_overrun'                 : 'Heizen, Nachlauf',
        'heat_immersion_heater_active' : 'Heizen, Heizstab laeuft',
        'heat_immersion_heater_blocked': 'Heizen, Heizstab gesperrt',
        'heat_immersion_heater_shutdown':'Heizen, Heizstab aus',
        'hwc_prerun'                   : 'Warmwasser, Vorlauf',
        'hwc_compressor_active'        : 'Warmwasser, Verdichter laeuft',
        'hwc_compressor_blocked'       : 'Warmwasser, Verdichter gesperrt',
        'hwc_immersion_heater_active'  : 'Warmwasser, Heizstab laeuft',
        'hwc_immersion_heater_blocked' : 'Warmwasser, Heizstab gesperrt',
        'hwc_immersion_heater_shutdown': 'Warmwasser, Heizstab aus',
        'hwc_overrun'                  : 'Warmwasser, Nachlauf',
        'cool_compressor_active'       : 'Kuehlen, Verdichter laeuft',
        'cool_prerun'                  : 'Kuehlen, Vorlauf',
        'cool_overrun'                 : 'Kuehlen, Nachlauf',
        'deicing_active'               : 'Abtauen',
        'compressor_oil_heating_active': 'Oelvorwaermung Verdichter',
        'air_purging_program_active'   : 'Entlueftungsprogramm'
    };
    return m[code] || code;
}

// --- Reglerzeit gegen Systemzeit ------------------------------------
// WICHTIG: Verglichen wird die Reglerzeit mit dem Zeitpunkt, zu dem ebusd
// sie vom Bus geholt hat (Feld "lastup") - NICHT mit "jetzt". Der Regler
// wird nur alle paar Minuten abgefragt; gegen "jetzt" gerechnet schwankt
// der Versatz um genau diese Abfrageluecke (gemessen 51 statt 60 min).
function sekDesTages(text) {
    const m = String(text).match(/(\d{1,2}):(\d{2}):(\d{2})/);
    if (!m) return null;
    return parseInt(m[1], 10) * 3600 + parseInt(m[2], 10) * 60 + parseInt(m[3], 10);
}

function pruefeZeit() {
    const t = getState(Q_REG_ZEIT);
    const l = getState(Q_REG_LASTUP);
    const d = getState(Q_REG_DATUM);
    const regSek = t && t.val !== null ? sekDesTages(t.val) : null;
    const sysSek = l && l.val !== null ? sekDesTages(l.val) : null;

    if (regSek === null || sysSek === null) {
        setState(DP + 'Reglerzeit', '-', true);
        setState(DP + 'Zeitversatz_Text', 'Reglerzeit nicht lesbar', true);
        return;
    }

    let diff = regSek - sysSek;                 // Sekunden
    if (diff >  43200) diff -= 86400;           // Sprung ueber Mitternacht
    if (diff < -43200) diff += 86400;
    const min = Math.round(diff / 60);

    setState(DP + 'Reglerzeit', (d && d.val ? d.val + ' ' : '') + t.val, true);
    setState(DP + 'Zeitversatz_Min', min, true);

    let text;
    if (Math.abs(min) <= ZEIT_TOLERANZ_MIN) {
        text = 'Reglerzeit stimmt (' + min + ' min)';
    } else if (min > 0) {
        text = 'Regleruhr läuft ' + min + ' min VOR — Zeitprogramme greifen zu früh';
    } else {
        text = 'Regleruhr läuft ' + (-min) + ' min NACH — Zeitprogramme greifen zu spät';
    }
    setState(DP + 'Zeitversatz_Text', text, true);
}


// ======================================================================
//  PUMPEN: Zustand mit Alterspruefung, Zeitplan, Handbedienung
//  Auftrag Besitzer 05.12.2026: "die Pumpe im Alter pruefen lassen, ueber das
//  Skript. Zeige den Zeitplan in der Grafik an und einen schicken Knopf um
//  die Pumpe von Hand ein- und auszuschalten."
//
//  WARUM UEBER DAS SKRIPT: Die Pumpensymbole im Schema hingen direkt an den
//  eBUS-Datenpunkten. Bleibt die Antwort des Geraetes aus, BEHAELT so ein
//  Datenpunkt seinen letzten Wert -- eine drehende Pumpe haette dann bedeutet
//  "zuletzt lief sie", nicht "sie laeuft". In einer vis-Bindung laesst sich ein
//  Datumsvergleich nicht unterbringen, hier schon. Dritter Zustand: 'alt'.
// ======================================================================
const Q_HKPUMPE_LASTUP = 'ebus.1.ctlv3.messages.Hc1PumpStatus.lastup';
const Q_ZIRKPUMPE      = 'ebus.1.v32.messages.CirPump.fields.value.value';
const Q_ZIRKPUMPE_LASTUP = 'ebus.1.v32.messages.CirPump.lastup';
const Q_Z1_OPMODE      = 'ebus.1.ctlv3.messages.Z1OpMode.fields.value.value';
const Q_Z1_OPMODE_LASTUP = 'ebus.1.ctlv3.messages.Z1OpMode.lastup';

// Gemessen 05.12.2026: beide Pumpen werden rund alle 2 Minuten abgefragt
// (lastup stand 70 Sekunden lang still). 10 Minuten = fuenf Abfragezyklen.
const PUMPE_MAX_ALTER_MIN = 10;
// Die BETRIEBSART wird vom Adapter viel seltener geholt (gemessen 28 Minuten alt),
// sie aendert sich aber auch nur, wenn jemand sie aendert. Eigene, grosszuegige Grenze;
// nach jedem Schreibvorgang wird sie ohnehin aktiv nachgelesen.
const OPMODE_MAX_ALTER_MIN = 180;

// Handbetrieb des Heizkreises: nach dieser Zeit schaltet das Skript
// ZWANGSWEISE auf 'auto' zurueck. Besitzer hat am 05.12.2026 ausdruecklich den
// Heizkreis ueber Z1OpMode gewaehlt (der Regler kennt keinen direkten
// Pumpenschalter) -- aber niemand soll die Heizung versehentlich dauerhaft
// verstellen koennen.
const HAND_MINUTEN = 30;
const EBUSCTL = 'ebusctl -s 127.0.0.1 -p 8888 ';
// Weisze Liste: NUR diese drei Werte duerfen je geschrieben werden.
const ERLAUBT = { 'an': 'day', 'aus': 'off', 'auto': 'auto' };

// --- die neuen Datenpunkte anlegen -----------------------------------
// forceCreation=false: vorhandene bleiben unberuehrt. pruefePumpen() haelt
// still, bis alle da sind -- sonst schriebe der erste Durchlauf ins Leere.
const NEUE_DP = [
    ['Pumpe_Heizkreis',         'string', 'Heizkreispumpe: an | aus | alt'],
    ['Pumpe_Zirkulation',       'string', 'Zirkulationspumpe: an | aus | alt'],
    ['Pumpe_Heizkreis_Alter',   'number', 'Alter der Heizkreispumpen-Antwort (Minuten)'],
    ['Pumpe_Zirkulation_Alter', 'number', 'Alter der Zirkulationspumpen-Antwort (Minuten)'],
    ['Plan_Heizkreis',          'string', 'Zeitprogramm Zone 1 heute (Reglerzeit)'],
    ['Plan_Heizkreis_echt',     'string', 'Zeitprogramm Zone 1 heute (echte Uhrzeit)'],
    ['Plan_Zirkulation',        'string', 'Zeitprogramm Zirkulation heute (Reglerzeit)'],
    ['Plan_Zirkulation_echt',   'string', 'Zeitprogramm Zirkulation heute (echte Uhrzeit)'],
    ['Heizkreis_Betriebsart',   'string', 'Z1OpMode: auto | day | night | off'],
    ['Heizkreis_Befehl',        'string', 'Knopf schreibt hier: an | aus | auto'],
    ['Heizkreis_Hand_bis',      'number', 'Handbetrieb laeuft bis (ms); 0 = Automatik'],
    ['Heizkreis_Hand_Text',     'string', 'Anzeige des Handbetriebs'],
    ['Heizkreis_Meldung',       'string', 'Rueckmeldung des letzten Schreibversuchs']
];
let dpBereit = false;
(function legeDatenpunkteAn() {
    let offen = NEUE_DP.length;
    NEUE_DP.forEach(function (d) {
        createState(DP + d[0], d[1] === 'number' ? 0 : '', false,
            { name: d[2], type: d[1], role: 'value', read: true, write: true },
            function () {
                if (--offen === 0) {
                    dpBereit = true;
                    setTimeout(pruefePumpen, 500);
                    console.log('Hybridschema: Pumpen-Datenpunkte bereit');
                }
            });
    });
})();

// Die Betriebsart kommt aus ZWEI Quellen: dem Adapter (langsam, bis zu 28 Minuten alt)
// und dem aktiven Nachlesen nach einem Schreibvorgang (sofort). Ohne Buchfuehrung
// ueberschreibt der naechste Takt den frisch gelesenen Wert wieder mit dem alten
// Adapterwert -- genau das passierte beim Knopftest am 05.12.2026: der Regler stand
// auf 'day', die Anzeige behauptete weiter 'auto'. Es gewinnt die juengere Quelle.
let opmodeWert = '?';
let opmodeZeit = 0;
let opmodeGelesen = 0;
const OPMODE_NACHLESEN_MIN = 10;

function merkeOpmode(v) {
    const w = String(v || '').trim();
    if (!w || /ERR/i.test(w)) return false;
    opmodeWert = w;
    opmodeZeit = Date.now();
    setState(DP + 'Heizkreis_Betriebsart', w, true);
    return true;
}

function pumpenZustand(wertId, lastupId, istAn) {
    const alter = lastupAlterMin(lastupId);
    if (alter > PUMPE_MAX_ALTER_MIN) return 'alt';
    const s = getState(wertId);
    if (!s || s.val === null || s.val === undefined) return 'alt';
    return istAn(s.val) ? 'an' : 'aus';
}

// --- Zeitprogramme aus dem Regler ------------------------------------
// CcTimer = Zirkulationspumpe, Z1Timer = Zone 1 (und damit der Heizkreis).
// Je Wochentag bis zu drei Zeitfenster (_Monday0 .. _Monday2).
// ACHTUNG: Das sind REGLERZEITEN. Die Regleruhr laeuft vor (gemessen 52 min am
// 05.12.2026), die Programme greifen also entsprechend frueher -- deshalb wird
// zusaetzlich die umgerechnete echte Uhrzeit ausgegeben.
const WOCHENTAGE = ['Sunday', 'Monday', 'Tuesday', 'Wednesday',
                    'Thursday', 'Friday', 'Saturday'];

function minusMinuten(hhmm, min) {
    const m = String(hhmm).match(/(\d{1,2}):(\d{2})/);
    if (!m) return hhmm;
    let x = parseInt(m[1], 10) * 60 + parseInt(m[2], 10) - min;
    while (x < 0) x += 1440;
    x %= 1440;
    return ('0' + Math.floor(x / 60)).slice(-2) + ':' + ('0' + (x % 60)).slice(-2);
}

function zeitplan(praefix, versatzMin) {
    const tag = WOCHENTAGE[new Date().getDay()];
    const plan = [], echt = [];
    for (let i = 0; i < 3; i++) {
        const b = 'ebus.1.ctlv3.messages.' + praefix + '_' + tag + i + '.fields.';
        // Belegt ist in dieser Anlage nur das ERSTE Fenster je Tag; die Datenpunkte fuer
        // Fenster 2 und 3 legt der Adapter gar nicht erst an. Ohne diese Pruefung warnt
        // getState alle 30 Sekunden ("The state ... was not found").
        if (!existsState(b + 'htm.value') || !existsState(b + 'htm_1.value')) continue;
        const von = text(b + 'htm.value'), bis = text(b + 'htm_1.value');
        if (!von || !bis || von.indexOf(':') < 0 || bis.indexOf(':') < 0) continue;
        if (von === bis) continue;                       // leeres Fenster
        plan.push(von + '–' + bis);
        echt.push(minusMinuten(von, versatzMin) + '–' + minusMinuten(bis, versatzMin));
    }
    return { plan: plan.length ? plan.join(', ') : 'kein Zeitfenster',
             echt: echt.length ? echt.join(', ') : '' };
}

// --- Handbedienung des Heizkreises -----------------------------------
// Geschrieben wird NICHT ueber den Adapter: dessen Z1OpMode-State ist
// write=false. Der Weg geht ueber ebusd selbst (ebusctl write).
function schreibeZ1(wert, zweck, fertig) {
    if (['day', 'off', 'auto'].indexOf(wert) < 0) {          // doppelter Boden
        console.error('Hybridschema: unerlaubter Wert fuer Z1OpMode: ' + wert);
        if (fertig) fertig(false);
        return;
    }
    const befehl = EBUSCTL + 'write -c ctlv3 Z1OpMode ' + wert;
    exec(befehl, function (fehler, aus, err) {
        const antwort = String(aus || err || '').trim();
        const schlecht = fehler || /ERR/i.test(antwort);
        const stand = formatDate(new Date(), 'TT.MM. hh:mm:ss');
        if (schlecht) {
            setState(DP + 'Heizkreis_Meldung',
                     stand + ' FEHLGESCHLAGEN (' + zweck + '): ' + antwort, true);
            console.error('Hybridschema: Z1OpMode=' + wert + ' fehlgeschlagen: ' + antwort);
        } else {
            setState(DP + 'Heizkreis_Meldung', stand + ' ' + zweck + ' → ' + wert, true);
            console.log('Hybridschema: Z1OpMode=' + wert + ' (' + zweck + ') ok');
            // Betriebsart sofort vom Bus nachlesen, damit die Anzeige nicht bis zur
            // naechsten Adapter-Abfrage (die kam zuletzt erst nach 28 Min) alt bleibt.
            exec(EBUSCTL + 'read -f -c ctlv3 Z1OpMode', function (f2, a2) {
                opmodeGelesen = Date.now();
                merkeOpmode(a2);
            });
        }
        if (fertig) fertig(!schlecht);
    });
}

function pruefePumpen() {
    if (!dpBereit) return;
    // 1) Zustaende mit Alterspruefung
    const hk   = pumpenZustand(Q_HKPUMPE,   Q_HKPUMPE_LASTUP,   function (v) { return parseFloat(v) > 0; });
    const zirk = pumpenZustand(Q_ZIRKPUMPE, Q_ZIRKPUMPE_LASTUP, function (v) { return v === true || v === 'true' || parseFloat(v) > 0; });
    setState(DP + 'Pumpe_Heizkreis',   hk,   true);
    setState(DP + 'Pumpe_Zirkulation', zirk, true);
    setState(DP + 'Pumpe_Heizkreis_Alter',
             Math.round(lastupAlterMin(Q_HKPUMPE_LASTUP) * 10) / 10, true);
    setState(DP + 'Pumpe_Zirkulation_Alter',
             Math.round(lastupAlterMin(Q_ZIRKPUMPE_LASTUP) * 10) / 10, true);

    // 2) Zeitplaene fuer heute
    const vs = getState(DP + 'Zeitversatz_Min');
    const versatz = (vs && vs.val !== null) ? parseInt(vs.val, 10) || 0 : 0;
    const zp = zeitplan('Z1Timer', versatz), cp = zeitplan('CcTimer', versatz);
    setState(DP + 'Plan_Heizkreis',        zp.plan, true);
    setState(DP + 'Plan_Heizkreis_echt',   zp.echt, true);
    setState(DP + 'Plan_Zirkulation',      cp.plan, true);
    setState(DP + 'Plan_Zirkulation_echt', cp.echt, true);

    // 3) Betriebsart der Zone 1 (der Knopf verstellt genau diese)
    const baAlt = lastupAlterMin(Q_Z1_OPMODE_LASTUP);
    if (baAlt <= OPMODE_MAX_ALTER_MIN) {
        // Zeitpunkt, zu dem der Adapterwert vom Bus kam
        const adapterZeit = Date.now() - baAlt * 60000;
        if (adapterZeit > opmodeZeit) merkeOpmode(text(Q_Z1_OPMODE));
    }
    // Damit eine Aenderung AM REGLER SELBST nicht stundenlang unbemerkt bleibt,
    // wird hoechstens alle 10 Minuten einmal aktiv nachgelesen.
    if (Date.now() - opmodeGelesen > OPMODE_NACHLESEN_MIN * 60000) {
        opmodeGelesen = Date.now();
        exec(EBUSCTL + 'read -f -c ctlv3 Z1OpMode', function (f3, a3) { merkeOpmode(a3); });
    }
    if (!opmodeWert || opmodeWert === '?') setState(DP + 'Heizkreis_Betriebsart', '?', true);

    // 4) Handbetrieb beenden. Das laeuft BEI JEDEM TAKT, nicht per Timer:
    //    schlaegt das Zurueckschalten fehl, wird es 30 Sekunden spaeter erneut
    //    versucht -- so bleibt die Heizung nicht aus Versehen verstellt.
    const bis = getState(DP + 'Heizkreis_Hand_bis');
    const bisMs = (bis && bis.val) ? parseInt(bis.val, 10) || 0 : 0;
    if (bisMs > 0) {
        if (Date.now() >= bisMs) {
            // Erst wenn der Bus das Zurueckschalten BESTAETIGT hat, gilt der Handbetrieb
            // als beendet. Scheitert es (Bus belegt -- beim Test am 05.12. ging der erste
            // Schreibversuch daneben, der zweite klappte), bleibt Hand_bis stehen und der
            // naechste Takt versucht es erneut. An der gelesenen Betriebsart darf das
            // NICHT haengen: steht die auf '?', wuerde sonst bei jedem Takt neu auf den
            // Bus geschrieben.
            schreibeZ1('auto', 'Handbetrieb abgelaufen, zurueck auf Automatik',
                       function (ok) {
                           if (ok) {
                               setState(DP + 'Heizkreis_Hand_bis', 0, true);
                               setState(DP + 'Heizkreis_Hand_Text', '', true);
                           }
                       });
        } else {
            setState(DP + 'Heizkreis_Hand_Text',
                     'Hand bis ' + formatDate(new Date(bisMs), 'hh:mm'), true);
        }
    } else {
        setState(DP + 'Heizkreis_Hand_Text', '', true);
    }
}

// Der Knopf in der View schreibt hier hinein (ack=false).
on({ id: DP + 'Heizkreis_Befehl', change: 'any', ack: false }, function (obj) {
    const b = String(obj.state.val || '').trim();
    if (!b) return;
    const wert = ERLAUBT[b];
    setState(DP + 'Heizkreis_Befehl', '', true);          // Knopf entprellen
    if (!wert) {
        setState(DP + 'Heizkreis_Meldung', 'unbekannter Befehl: ' + b, true);
        return;
    }
    if (wert === 'auto') {
        setState(DP + 'Heizkreis_Hand_bis', 0, true);
        schreibeZ1('auto', 'von Hand auf Automatik');
    } else {
        setState(DP + 'Heizkreis_Hand_bis', Date.now() + HAND_MINUTEN * 60000, true);
        schreibeZ1(wert, 'von Hand ' + (wert === 'day' ? 'EIN' : 'AUS'));
    }
    setTimeout(pruefePumpen, 1500);
});

// --- Durchlauf --------------------------------------------------------
function pruefe() {
    const auto = getState(DP + 'Automatik');
    const an   = auto ? auto.val === true : false;

    const e = bestimmeModus();
    const stand = formatDate(new Date(), 'TT.MM.JJJJ hh:mm:ss');

    // Die Gasleistung noch einmal als eigener Datenpunkt: die Shelly-ID
    // enthaelt '#', damit kommt eine vis-2-Bindung nicht zurecht.
    const g = gasBrennt();
    setState(DP + 'Gas_W', Math.round(g.watt * 10) / 10, true);
    setState(DP + 'Gas_Status', g.an ? 'in Betrieb' : 'Bereitschaft', true);

    if (an) {
        const ist = getState(DP + 'Modus');
        if (!ist || ist.val !== e.modus) setState(DP + 'Modus', e.modus, true);
        setState(DP + 'Grund', e.grund, true);
    } else {
        setState(DP + 'Grund', 'Handbetrieb - Automatik ist aus (Vorschlag: ' +
                               e.modus + ')', true);
    }
    setState(DP + 'Stand', stand, true);
    pruefeZeit();
    pruefePumpen();
}

// Ein Knopf in der View schaltet die Automatik ab; der Knopf
// "Automatik" schaltet sie wieder ein und rechnet sofort nach.
on({ id: DP + 'Modus', change: 'any', ack: false }, function () {
    const auto = getState(DP + 'Automatik');
    if (auto && auto.val === true) {
        setState(DP + 'Automatik', false, true);
        setState(DP + 'Grund', 'Handbetrieb - von Hand umgeschaltet', true);
    }
});

on({ id: DP + 'Automatik', change: 'any' }, function (obj) {
    if (obj.state.val === true) setTimeout(pruefe, 200);
});

schedule('*/' + TAKT_SEK + ' * * * * *', pruefe);
pruefe();

console.log('Hybridschema: Automatik gestartet, Takt ' + TAKT_SEK + ' s');

