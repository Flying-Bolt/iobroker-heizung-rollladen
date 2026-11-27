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

// Reglerzeit (Befund 27.11.2026: die Regleruhr lief 59 Minuten vor, dadurch
// greifen alle Zeitprogramme eine Stunde zu frueh). Wird jetzt staendig
// nachgerechnet, damit ein Abdriften sofort auffaellt.
const Q_REG_ZEIT  = 'ebus.1.ctlv3.messages.Time.fields.value.value';
const Q_REG_DATUM = 'ebus.1.ctlv3.messages.Date.fields.value.value';
const Q_REG_LASTUP = 'ebus.1.ctlv3.messages.Time.lastup';
const ZEIT_TOLERANZ_MIN = 5;

// Gedaechtnis fuer die Schalthysterese des Gaskessels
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

// --- Laeuft der Gaskessel? -------------------------------------------
// Der Kessel haengt nicht am eBUS. Einziger Anhalt ist die Leistung
// seines Stromzaehlers: gemessener Ruhewert 21,4 W, im Betrieb 26-92 W
// (ein Jahr Aufzeichnung, sql.0 "Gasheizung"). Zwei Schwellen gegen
// Flattern, beide ueber Datenpunkte veraenderbar.
function gasBrennt() {
    const w   = zahl(Q_GAS_W, 0);
    const ein = zahl(DP + 'Gas_Ein_W', 26);
    const aus = zahl(DP + 'Gas_Aus_W', 23);
    if (!gasLaeuft && w >= ein) gasLaeuft = true;
    else if (gasLaeuft && w < aus) gasLaeuft = false;
    return { an: gasLaeuft, watt: w };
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
// Der Stromzaehler unterscheidet Brennerbetrieb und Taktpause nicht: zwischen
// Ruhelast (~21 W) und Betrieb liegen nur wenige Watt. Der Gaszaehler schon -
// fliesst Gas, brennt der Brenner. Weil er nur alle 5 Minuten misst, ist eine
// Null aber kein Beweis, sondern ein Hinweis; der Text sagt das auch so.
function gasZusatz() {
    const f = getState(Q_GAS_FLUSS);
    if (!f || f.val === null || f.val === undefined) return '';
    const fluss = parseFloat(f.val);
    if (isNaN(fluss)) return '';
    if (fluss > 0) return ' - Gas fliesst (' + (fluss * 60).toFixed(2) + ' m3/h)';
    return ' - kein Gasfluss, vermutlich Taktpause';
}

function bestimmeModus() {
    if (getState(Q_SIGNAL) && getState(Q_SIGNAL).val === false) {
        return { modus: 'standby', grund: 'eBUS ohne Signal - Anzeige auf Standby' };
    }

    const code = text(Q_STATUS);
    const gas  = gasBrennt();

    // 1. Der Gaskessel hat Vorrang: wenn er brennt, ist er die Quelle,
    //    die man im Schema sehen will.
    if (gas.an) {
        if (speicherLaedt()) {
            return { modus: 'gas_warmwasser',
                     grund: 'Gaskessel ' + gas.watt + ' W, Speicher wird geladen' + gasZusatz() };
        }
        return { modus: 'gas_heizen',
                 grund: 'Gaskessel ' + gas.watt + ' W, Heizbetrieb' + gasZusatz() };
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
                                      ', Gaskessel ' + gas.watt + ' W (Ruhe)' };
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

