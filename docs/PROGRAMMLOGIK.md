# Programmlogik im Detail

Diese Datei beschreibt, **was jedes Skript wann tut und warum**. Sie ist nach dem Stand der Skripte in `skripte/` geschrieben
(Zeilenangaben sind Orientierung, keine Garantie). Wer das Paket in ein eigenes Haus übertragen will, sollte sie vor dem Anpassen lesen.

Inhalt: [1 Gesamtbild](#1-gesamtbild) · [2 Heizung](#2-heizung-heizung_ccujs) · [3 Karten-Renderer](#3-karten-renderer-heizung_kartenjs) ·
[4 Rollladen](#4-rollladen-rollladen_zeitplanjs) · [5 Thermostat-Wächter](#5-thermostat-wächter-thermostat_waechterjs) ·
[6 Batterie-Ampel](#6-batterie-ampel-batterien_uebersichtjs) · [7 Zeitsteuerung (Cron)](#7-zeitsteuerung-cron-und-timer) ·
[8 Generatoren](#8-generatoren) · [9 Sicherheitsmodell](#9-sicherheitsmodell-der-bedienung) · [10 Datenpunkt-Übersicht](#10-datenpunkt-übersicht)

---

## 1 Gesamtbild

```
 HmIP-Geräte ──Funk──► CCU3 / RaspberryMatic
                          │  XML-RPC  Port 2010  (Geräte:  getParamset / setValue)
                          │  XML-RPC  Port 9292  (Heizgruppen "INT…": nur über /groups)
                          ▼
 ┌──────────────── ioBroker, Adapter "javascript" ────────────────┐
 │ heizung_ccu.js        liest Gruppen/Geräte, schreibt Befehle   │──► 0_userdata.0.<Heizung>.*
 │ rollladen_zeitplan.js Zeitplan + Fahrbefehle                    │──► 0_userdata.0.Rollladen_*.*
 │ batterien_uebersicht.js Batterieampel                           │──► 0_userdata.0.Batterien.*
 │ thermostat_waechter.js Fehlerüberwachung + Telegram             │──► 0_userdata.0.Heizung.*
 │ heizung_karten.js     rendert fertiges HTML je View-Widget      │──► 0_userdata.0.<Heizung>_Karten.kNN
 └─────────────────────────────────────────────────────────────────┘
                          │ Datenpunkte (Bindungen)
                          ▼
                     vis-2 Views  (Räume, Rollladen, Thermostate, Batterie)
```

**Warum direkt an die CCU statt über den Adapter `hm-rpc`?** Die Heizgruppen (virtuelle Geräte `INT0000001`, …) liefert `hm-rpc` nicht.
Sie sind nur über den Port 9292 (`/groups`) lesbar und schreibbar. Dort liegen der Sollwert, der Modus, das Wochenprofil und das
Fenster-Signal **für alle Thermostate eines Raums gemeinsam**. Das Skript schreibt deshalb an die Gruppe, und die CCU verteilt an die Geräte.
Geräte (Batterie, Erreichbarkeit, Fensterkontakt) liest `heizung_ccu.js` ebenfalls direkt (Port 2010), damit die Skripte auch dann funktionieren,
wenn die Zentrale nicht (oder noch nicht) als `hm-rpc`-Instanz angebunden ist. Der Thermostat-Wächter nutzt dagegen die `hm-rpc`-Datenpunkte der Haus-CCU
(siehe 5) – das ist die einzige Stelle, an der `hm-rpc` gebraucht wird.

**Grundmuster aller Skripte:**
1. Beim Start `init()`: fehlende Datenpunkte unter `0_userdata.0.…` anlegen (`createStateAsync`, nur wenn `existsState` falsch).
2. Erste Abfrage sofort, danach zyklisch (siehe Abschnitt 7).
3. Ergebnisse als **fertige, einfache Datenpunkte** ablegen (Zahlen, Texte, HTML). Die View rechnet fast nichts selbst.
4. Befehle kommen als **Schreibzugriff auf einen Datenpunkt mit `ack=false`** (`on({id, ack:false, change:'any'}, …)`), werden geprüft, ausgeführt
   und **protokolliert**. Die View schreibt nur diese „Befehls-Datenpunkte“, nie direkt an die CCU.

---

## 2 Heizung (`heizung_ccu.js`)

### 2.1 Konfiguration (Kopf des Skripts)
| Konstante | Bedeutung |
|---|---|
| `CCU_GROUPS`, `CCU_DEVICES` | URLs der CCU: Port 9292 `/groups` und Port 2010 |
| `P` | Präfix der Datenpunkte, z. B. `0_userdata.0.Schwiegereltern.` (die View-Generatoren benutzen dasselbe Präfix) |
| `ROOMS` | je Raum `id` (Datenpunktname ohne Umlaute), `name` (Anzeige), `group` (z. B. `INT0000001`) **oder** `device` (Thermostat-Adresse, wenn der Raum keine Heizgruppe hat) |
| `DEVICES` | alle Geräte mit Adresse, Typ und `fenster:true` bei Fensterkontakten |
| `SOLL_MIN/MAX/SCHRITT` | 8 / 26 / 0,5 °C |
| `SENDE_VERZOEGERUNG_MS` | 3000: Sammelzeit für mehrere Klicks |
| `ENTSPERR_MS` | 10000: so lange bleibt das Schloss offen |
| `MAX_BEFEHLE_10MIN` | 20 Schreibbefehle je Raum und 10 Minuten |

**Quelle eines Raums (`quelle(r)`):** hat der Raum eine Gruppe, wird `INT…:1` auf Port 9292 gelesen/geschrieben, sonst das Thermostat `<adr>:1` auf Port 2010.
Das ermöglicht Räume ohne Gruppe (z. B. Keller mit nur einem Thermostat).

### 2.2 XML-RPC von Hand
`rpcCall()` und `rpcSetValue()` bauen den XML-Text selbst und senden ihn mit `httpPost`. `parseStruct()` liest die Antwort mit einem regulären Ausdruck
(`<member><name>…</name><value><TYP>…</TYP></value></member>`) und wandelt `boolean` (`1/0`), `double`, `i4`, `int` in Zahlen/Wahrheitswerte.
Eine Antwort ohne `<methodResponse>` oder mit `<fault>` wird zum Fehler (Zeitüberschreitung 20 s). Es gibt **keine Abhängigkeit** von einer XML-RPC-Bibliothek.

### 2.3 Abfragen
| Funktion | Takt | Liest | Schreibt |
|---|---|---|---|
| `pollValues()` | `schedule('*/1 * * * *')` (jede Minute) und 4 s nach jedem Befehl | `VALUES` der Gruppe/des Thermostats | je Raum `Soll, Ist, Feuchte, Ventil, Ventilzustand, Fenster_Gruppe, Modus_Code, Sollmodus_Code, Betriebsart, Profil, Boost, Party, Frostschutz, Heizen_Kuehlen, Heizt`; `Allgemein.Aktualisiert/Verbindung/Fehler` |
| `pollDevices()` | `setInterval(30000)` | je Gerät Kanal `:0` (`UNREACH, LOW_BAT, OPERATING_VOLTAGE, RSSI_DEVICE`), bei Kontakten Kanal `:1` (`STATE`) | `Geraete.<adr>.*`, `Batterie_Status`, `Allgemein.Fenster_offen/Batterie_gelb/Batterie_rot` |
| `pollMaster()` | `schedule('3,13,23,33,43,53 * * * *')` (alle 10 min) | `MASTER` der Gruppe = Wochenprofile (`P1_…`–`P6_…`) | intern `master[raum]`, danach `aktualisiereProfil()` |

**Fehlerbehandlung von `pollValues()`:** Jeder Fehler (CCU nicht erreichbar, leere Antwort) erhöht `fehlerZaehler`, setzt `Allgemein.Verbindung=false` und
`Allgemein.Fehler` auf Zeit + Text. Ins Log (Warnung) kommt nur der **erste** Fehler und danach jeder 30. – so füllt ein Ausfall das Log nicht.
Beim nächsten Erfolg werden Zähler und Text zurückgesetzt. **Solange `Verbindung=false` ist, lehnt die Bedienung jeden Befehl ab** (siehe `sperrGrund`).

**Wichtig – Auto/Manuell:** `Modus_Code` wird aus `BOOST_MODE` und `SET_POINT_MODE` berechnet:
`Boost → 3`, `SET_POINT_MODE == 0 → 0 (Automatik)`, sonst `1 (Manuell)`. `CONTROL_MODE` ist ungeeignet: Heizgruppen melden ihn nicht, er bliebe 0
und der „Auto“-Knopf würde immer leuchten. `Sollmodus_Code` enthält den rohen `SET_POINT_MODE` (0 Auto, 1 Manuell, 2 Abwesend).
`betriebsart(v)` liefert den Text mit der Rangfolge **Boost > Abwesend/Party > Frostschutz > Automatik/Manuell**.

### 2.4 Das Tagesprofil (`segmenteHeute`, `aktualisiereProfil`, `zeichneTimeline`)
Das MASTER-Paket enthält je Profil `P<n>_ENDTIME_<WOCHENTAG>_<k>` (Minuten seit Mitternacht, Ende des k-ten Abschnitts) und
`P<n>_TEMPERATURE_<WOCHENTAG>_<k>` für k = 1…13. Der Algorithmus:

```
von = 0
für k = 1 … 13:
    end  = ENDTIME[k];  temp = TEMPERATURE[k]
    wenn eines fehlt: Abbruch
    wenn end > von: Abschnitt {von, bis=min(end,1440), temp} merken
    von = end
    wenn end >= 1440: Abbruch          # letzter Abschnitt reicht bis Mitternacht
```
`aktualisiereProfil` wählt das **aktive** Profil (Datenpunkt `Profil`), bestimmt den Abschnitt, der die aktuelle Minute enthält (`nowMin`),
und schreibt `Soll_laut_Profil`, `Profil_Tag` (deutscher Wochentag), `Profil_JSON` und `Timeline_SVG`. `zeichneTimeline` baut daraus ein SVG
(460 × 92): je Abschnitt ein Rechteck mit der Farbe nach `farbe(temp)` (≤ 8 blau … > 22 °C orange/rot), Beschriftung nur wenn der Abschnitt breiter als 34 px ist,
Stundenmarken alle 3 h und eine „jetzt“-Marke. Das SVG wird **jede Minute** neu erzeugt (weil `pollValues` es aufruft), damit die Marke wandert.
Die Profil-Auswahl 1–3 in der View ändert nur `ACTIVE_PROFILE`; die Profile selbst werden **nicht** vom Skript verändert (nur in der CCU/App).

### 2.5 Batterieampel je Gerät (`batterieStatus`)
`LOW_BAT` → rot (2). Sonst Spannung je Zelle = `OPERATING_VOLTAGE / zellen(typ)`; `zellen`: `SWDO` 1, `DLD` 3, alles andere 2.
< 1,10 V je Zelle → rot, < 1,25 V → gelb (1), sonst grün (0); ohne Spannungswert −1 (unbekannt).
Warum je Zelle? Ein Fensterkontakt mit einer Zelle meldet 1,3 V und ist gesund, ein Thermostat mit zwei Zellen bei 1,3 V dagegen fast leer.

### 2.6 Bedienung
Alle Befehle laufen durch dieselben Stufen:

```
Schreibzugriff (ack=false) auf  <Raum>.Stellen.Soll_Schritt | Soll_Ziel | Befehl
  → sperrGrund():  Bedienung_erlaubt == false → "Bedienung ist abgeschaltet"
                   Entsperrt == false          → "gesperrt: erst das Schloss entsperren"
                   Verbindung == false         → "CCU3 nicht erreichbar"
  → Grenzen/Rundung (nur Sollwert)
  → rateOk(raum): höchstens 20 Befehle je Raum in 600 s (gleitendes Fenster)
  → rpcSetValue() an Gruppe/Thermostat
  → status()/protokolliere()   (Stellen.Status, Protokoll_JSON/HTML, Log)
  → 4 s später pollValues()    (die View zeigt den tatsächlich gemeldeten Wert)
```

* **Soll ± 0,5 (`sollSchritt`):** Vorzeichen des Werts bestimmt die Richtung. Basis ist der **noch nicht gesendete Wunsch** (`pend[raum]`), falls vorhanden,
  sonst der gemeldete Soll. Ergebnis: auf 8…26 °C begrenzt, auf 0,5 gerundet (`Math.round(x*2)/2`). Jeder weitere Klick **ersetzt** den Timer; erst 3 s nach dem
  letzten Klick wird **einmal** gesendet (`sendeSoll`). So erzeugt „fünfmal +“ einen einzigen Funkbefehl. Wird die Grenze erreicht, steht „Grenze erreicht“ im Status.
* **Soll direkt (`sollZiel`):** für den Tacho-Regler (Ring klicken/ziehen). Gleiche Regeln, nur mit Zielwert statt Schritt; ungültige Werte (`!isFinite`) werden abgelehnt.
* **`befehl(raum, name)`:** Tabelle `BEFEHLE`: `auto`/`manuell` setzen `CONTROL_MODE` 0/1, `boost` setzt `BOOST_MODE=true` (die CCU beendet Boost nach 5 Minuten selbst),
  `profil1…3` setzen `ACTIVE_PROFILE`. Unbekannte Namen werden abgelehnt.
* **Schloss (`Allgemein.Entsperrt`):** Setzen auf `true` startet einen 10-s-Timer, danach springt es auf `false`. Nach **jedem Skriptstart** ist es `false`.
  `Bedienung_erlaubt` ist ein dauerhafter Hauptschalter (nur von Hand setzbar), Standard `true`.
* **Protokoll:** die letzten 40 Einträge in `Protokoll_JSON`, die letzten 6 als HTML. Überlebt Skript-Neustarts (beim Start wird `Protokoll_JSON` zurückgelesen).

---

## 3 Karten-Renderer (`heizung_karten.js`)

**Problem:** vis-2 wertet jede Bindung `{…}` bei jeder Datenpunktänderung neu aus. Eine Raumkarte hatte bis zu 33 Bindungen; die View brauchte 25–75 s zum Laden.

**Lösung:** Jedes HTML-Widget hat nur **eine** Bindung auf `0_userdata.0.<Projekt>_Karten.kNN`. Das Skript hält die **Vorlagen** (`TEMPLATES`, vom Generator eingesetzt,
Syntax wie bei vis-2) und schreibt das **fertige HTML** in `kNN`.

* **`parse(key, html)`** zerlegt eine Vorlage in Teile: reiner Text, einfacher Datenpunkt `{oid}` oder Formel `{a:oid1;b:oid2;ausdruck}`. Die Formel wird mit
  `new Function('a','b', 'return (ausdruck);')` einmal kompiliert. Gleichzeitig entsteht die Abhängigkeitstabelle `abh[oid] → [kNN…]`.
* **`render(key)`** setzt die Teile mit den aktuellen Werten (`getState`) zusammen. Fehlt ein Wert oder wirft die Formel, bleibt die Stelle leer (der Wert kommt kurz danach).
* **Ein einziges Abonnement** `on({id: /^0_userdata\.0\.(…)\./, change:'any'})` für alle Datenpunkte der Projekte; gefiltert wird über `abh`. Betroffene Karten kommen in die Menge `dirty`.
* **Entprellung:** 300 ms nach der ersten Änderung werden alle `dirty`-Karten gerendert und **nur geschrieben, wenn sich der Text geändert hat**.
* Beim Start werden alle Karten einmal gerendert. **Ohne laufendes Skript bleiben die Karten leer** – deshalb gehört das Skript zur Pflicht-Installation.
* **Regeln für Vorlagen** (Parser-Grenzen von vis-2): kein `:` und `#` in Formeln außer in der Variablendefinition, keine freien geschweiften Klammern, Farben in Formeln als **Namen**
  (`limegreen`, `tomato` …), keine Entities.

---

## 4 Rollladen (`rollladen_zeitplan.js`)

### 4.1 Modell
Je Rollladen (`ROOMS`) gibt es Datenpunkte unter `0_userdata.0.Rollladen_<Projekt>.<id>.*`:
`Position` (0 = zu … 100 = ganz offen, wie `LEVEL` der Aktoren), `Ziel`, `Fahrt` (−1 zu, 0 steht, +1 auf), `Status`, `Simuliert`, `Auto`, `Hoch_Min`/`Runter_Min`
(Minuten seit Mitternacht, Standard 450 = 07:30 und 1200 = 20:00), `Hoch_Text`/`Runter_Text`, `Letzte_Hoch`/`Letzte_Runter`, `Naechste`, `Heute`, `Meldung`, dazu die Befehlspunkte
`Befehl`, `Hoch_Schritt`, `Runter_Schritt`.

**Simulation oder echter Aktor:** `simuliert(r) = !AKTOR[r.id]`. Räume ohne Eintrag in `AKTOR` fahren als **Dummy** (30 s von 0 auf 100 %, 1-s-Takt).
Mit Eintrag `{adr:'<Gerät>:<Kanal>', max:75}` gehen die Befehle per `setValue(adr,'LEVEL', Ziel/100)` an die CCU; `max` ist eine optionale Obergrenze je Rollladen
(im Auslieferungsstand ist für keinen Raum eine gesetzt). Den Kanal mit `LEVEL` bei einem HmIP-BROLL liefert der `SHUTTER_VIRTUAL_RECEIVER` (Kanal 4); der Kanal muss je Gerät geprüft werden.

### 4.2 Fahren (`fahre`, `setzeZiel`)
`auf → Ziel 100`, `zu → 0`, `z0/z25/z50/z75/z100 → Ziel n`, `stopp → Ziel = aktuelle Position` und beim echten Aktor `STOP`. Das Ziel wird auf `0…max` begrenzt und gerundet.
HmIP-BROLL kennt keinen `STOP`-Parameter: `aktorStop` versucht zuerst `STOP`; schlägt das fehl, liest es die Position und setzt `LEVEL` auf genau diesen Wert (hält den Antrieb dort an).

### 4.3 Positions-Takt (`takt`, jede Sekunde)
* **Simuliert:** pro Sekunde `SCHRITT = 100/30` % in Richtung Ziel; `Fahrt` und `Status` ("fährt auf/zu", "steht") werden nachgeführt.
* **Echter Aktor:** die Position wird per `getParamset(…,'VALUES')` gelesen – **alle 3 s**, solange in den letzten 120 s ein Befehl gesendet wurde, sonst alle 30 s.
  `Fahrt` ergibt sich aus der Positionsänderung (steigt → +1, fällt → −1, gleich → 0). Bleibt die Position gleich, endet der „unterwegs“-Zustand.

### 4.4 Zeitplan (`pruefeZeitplan`, alle 20 s)
Pro Rollladen mit `Auto = true` und für `Hoch` (Befehl `auf`, Marker `Letzte_Hoch`) und `Runter` (`zu`, `Letzte_Runter`):

```
t = <Art>_Min
Marker-Formen:  <Datum>              gefahren
                <Datum>*             uebersprungen (siehe unten)
                <Datum>!<Minute>/<n> Versuch um <Minute> fehlgeschlagen, es war der n-te

wenn  Marker ist nicht "heute gefahren/uebersprungen"
und   jetzt >= t  und  jetzt <= t + NACHHOL_MIN (60)
und   (kein Fehlversuch heute  oder  letzter Versuch >= WIEDERHOL_MIN (5) Minuten her)
dann: Marker = heutiges Datum            # Laufsperre: keine zweite Fahrt im naechsten 20-s-Takt
      ok = fahre(raum, befehl, 'Zeitplan', still = (n > 1))
      wenn ok:    protokollieren ("nachgeholt, geplant HH:MM" wenn mehr als 2 min zu spaet,
                                  "(n. Versuch)" ab dem zweiten)
      sonst:      Marker = <Datum>!<jetzt>/<n>      # Laufsperre zuruecknehmen
```
* **Nachholen:** War ioBroker zur Schaltzeit aus (Neustart, Ausfall), wird innerhalb von 60 Minuten nachgeholt, danach nicht mehr.
* **Nachholen auch bei Funkfehlern (16.11.2026):** Lehnt die CCU den Befehl ab (`faultCode -1 … (UNREACH)`, bei
  schwachem Funk), gilt die Fahrt **nicht** als erledigt. Sie wird im selben 60-Minuten-Fenster wiederholt,
  gedrosselt auf `WIEDERHOL_MIN = 5` Minuten, also höchstens zwölf Versuche. **Ab dem zweiten Versuch
  protokolliert der Fehler nicht mehr** (Parameter `still` in `fahre`/`setzeZiel`), sonst füllt ein
  dauerhaft unerreichbarer Aktor Protokoll (40 Plätze) und Logdatei.

  > **Warum das nötig war:** Die Laufsperre wird **vor** der Fahrt gesetzt, damit der 20-Sekunden-Takt nicht
  > zweimal fährt. Wurde sie nach einem Fehlschlag nicht zurückgenommen, fiel die Fahrt für den **ganzen Tag**
  > aus, und die Anzeige zeigte trotzdem einen Haken. Eine Laufsperre, die vor der Arbeit gesetzt wird, muss
  > nach einem Fehlschlag zurückgenommen werden — sonst schützt sie nicht gegen Doppelausführung, sondern
  > gegen Ausführung.
* **Beim Einschalten (`autoUmschalten(an)`)** werden heute schon vergangene Zeiten **nicht** nachgeholt: der Marker wird `<Datum>*` ("übersprungen") gesetzt.
* **Zeit ändern (`zeitSchritt`):** `±n` Minuten, Ergebnis modulo 1440 (`((x % 1440) + 1440) % 1440`), also mit Überlauf über Mitternacht. Nur im entsperrten Zustand.
* **Anzeigetexte (`aktualisiereText`):** `Heute` zeigt je Art `✓ HH:MM` (erledigt), `übersprungen (… schon vorbei)`, `ausstehend HH:MM`, `nicht ausgeführt` oder — nach einem Funkfehler — `Funkfehler HH:MM, Wiederholung läuft` bzw. nach Fensterschluss `nicht ausgeführt (Funkfehler HH:MM)`. **Ein Haken erscheint nur, wenn wirklich gefahren wurde.**
  `Naechste` berechnet für Hoch und Runter die Minuten bis zum nächsten Auftreten (heute, wenn noch offen und nicht vorbei, sonst morgen = +1440) und nimmt das Kleinere.
* Es gibt **bewusst nur eine Hoch- und eine Runterzeit je Tag** (kein Wochenprogramm). Die Zeit selbst kann fest sein
  oder täglich aus dem Sonnenstand berechnet werden — siehe 4.6.

### 4.5 Bedienung
Befehle sind nur im **entsperrten** Zustand erlaubt (Schloss **60 s**, Konstante `ENTSPERR_MS`).
`Allgemein.Alle_Befehl` (`auf`/`zu`/`stopp`) fährt alle Rollläden. Jeder Befehl wird in `Protokoll_JSON/HTML` festgehalten. `Befehl` wird nach der Auswertung sofort wieder geleert.
`zaehle()` füllt die Kennzahlen (`Offen` ≥ 95 %, `Zu` ≤ 5 %, `Fahrend`, `Auto_Anzahl`, `Dummy`).

### 4.6 Sonnenzeiten (`sonnenZeiten`, beim Start und alle 5 Minuten)

Je Raum und Richtung drei Datenpunkte: `<Art>_Sonne` (an/aus), `<Art>_Versatz` (−180…+180 min), `<Art>_Quelle` (Text).
Steht `<Art>_Sonne` auf `true`, wird **nur `<Art>_Min` neu geschrieben** — Zeitplan (4.4), Anzeigetexte und der
Notlauf-Plan (4.7) lesen unverändert diesen einen Wert und erben die Zeit dadurch von selbst. Das ist der Grund,
warum die Kopplung ohne Änderung an `pruefeZeitplan` auskommt.

* **Quelle:** Adapter `followthesun`, Datenpunkte `...today.sunrise_time` / `sunset_time`, vom Adapter täglich um
  00:00:31 gesetzt. Der eigene Takt von 5 Minuten holt den Mitternachtswechsel also von selbst nach.
* **Abgesichert:** Ist der Zeitstempel der Quelle **nicht von heute** (Adapter steht), bleibt die alte Zeit stehen und
  `<Art>_Quelle` meldet „Wert fehlt“. Es gibt keine stille Fehlschaltung auf einen veralteten Wert.
* **Grenzen beim Hochfahren:** Reiner Sonnenaufgang ist unbrauchbar — er risse den Rollladen Ende Juni um 05:15 auf und
  ließe ihn Ende Dezember erst um 08:15 hoch. Deshalb begrenzen `Hoch_Frueh` und `Hoch_Spaet` das Ergebnis
  (voreingestellt 06:30 und 08:00, je Raum über ±15-Knöpfe verstellbar). Widersprüchliche Grenzen („nicht vor“ hinter
  „nicht nach“) werden **abgelehnt und gemeldet**, nicht stillschweigend geraten. Beim Runterfahren gibt es keine Grenzen.
* **Eine Rechenfunktion für beide Richtungen** (`sonnenZeitRaum(r, art, s, wort)`); die Grenzen greifen nur bei `art === 'Hoch'`.
* **Die ±-Knöpfe verschieben bei gekoppelten Räumen den Versatz**, nicht die Uhrzeit — sonst würde die Eingabe beim
  nächsten Durchlauf überschrieben.

### 4.7 Notlauf in der CCU (`notlauf/notlauf.rega`)

Der Zeitplan läuft in ioBroker. Fällt der Rechner aus oder reißt die Netzverbindung zur CCU ab, übernimmt ein
ReGa-Skript **in der Zentrale**:

| Teil | wo | Aufgabe |
|---|---|---|
| `rollladen_zeitplan.js` | ioBroker | schreibt alle 5 min `Rollladen_Lebenszeichen` (Minuten seit Mitternacht) und bei Änderung `Rollladen_Plan` |
| `Rollladen_Plan` | CCU-Systemvariable | `<adresse:kanal>\|<hoch_min>\|<runter_min>;…` je Raum mit Automatik |
| `notlauf.rega` | CCU-Programm, alle 15 min | springt ein, wenn das Lebenszeichen älter als **30 min** ist |
| `Rollladen_Notlauf` | CCU-Systemvariable | Statuszeile, bei **jedem** Lauf geschrieben |

* **Zustandslos:** Das Skript merkt sich nicht, ob heute schon gefahren wurde, sondern sieht die Position des Aktors an
  (`LEVEL < 0.9` für „noch nicht oben“). Steht der Rollladen schon richtig, passiert nichts. Damit ist es gegen jeden
  Neustart und gegen doppelte Ausführung unempfindlich.
* **Fahrfenster:** nur bis **90 Minuten** nach der Sollzeit, danach nicht mehr.
* **Statuszeile bei jedem Lauf** — ohne sie sieht ein arbeitender Notlauf genauso aus wie ein toter. Steht dort ein
  Zeitstempel, der höchstens 15 Minuten alt ist, arbeitet er.
* **ReGa rechnet ohne Punkt-vor-Strich:** `h * 60 + m` ergibt `h * (60 + m)`. Jede Multiplikation klammern.

Anlegen und prüfen: [`notlauf/ANLEITUNG.md`](../notlauf/ANLEITUNG.md). Was bei einem Ausfall zu tun ist, in Worten für
Laien: [`notlauf/NOTFALL-VERBINDUNG.md`](../notlauf/NOTFALL-VERBINDUNG.md).

---

### 4.8 Funkgüte je Aktor (`funkLesen`, alle 15 Minuten)

Jede Rollladenkarte zeigt unten links, wie gut der Aktor funkt. Der Wert entsteht in `funkLesen()`:

| Was | Wert |
|---|---|
| Takt | alle **15 Minuten** (`FUNK_TAKT_MS`), erstmals 30 s nach dem Start (`FUNK_START_MS`) |
| Quelle | `getParamset(<Adresse>:0, VALUES)` — die Felder `RSSI_DEVICE` und `RSSI_PEER` |
| Pause | 150 ms zwischen zwei Geräten, damit die Zentrale nicht geflutet wird |
| Datenpunkte je Raum | `Funk_dBm`, `Funk_Geraet`, `Funk_Zentrale`, `Funk_Stand` |
| Ampel | grün ab `FUNK_GUT` (−80), gelb bis `FUNK_MITTEL` (−90), darunter rot, ohne Messung grau |

* **`RSSI_DEVICE` steht im Wartungskanal `:0`, nicht im Fahrkanal `:4`.** Der Zeitplan spricht mit Kanal 4; die
  Funkgüte braucht deshalb eine eigene Abfrage auf Kanal 0 derselben Adresse.
* **Angezeigt wird der schlechtere der beiden Werte.** `RSSI_DEVICE` ist, wie gut das Gerät die Zentrale hört,
  `RSSI_PEER` die Gegenrichtung. Eine Funkstrecke ist nur so gut wie ihre schwächere Richtung — ein Aktor, der die
  Zentrale gut hört, aber selbst nicht durchkommt, fällt genauso aus (siehe 4.4, Nachholen beim Fehlschlag).
* **`0` heißt „unbekannt“, nicht „sehr gut“.** HomeMatic IP liefert für einen fehlenden Pegel `0` oder `128`. Ohne
  das Gültigkeitsfenster `FUNK_MIN`…`FUNK_MAX` (−120 bis −20 dBm) würde daraus die beste Note der Anlage.
* **Antwortet ein Gerät nicht, bleibt der alte Wert stehen**; `Funk_Stand` (Uhrzeit) verrät das Alter. Erst wenn
  **kein einziges** Gerät antwortet, schreibt das Skript eine Warnung ins Log.
* **Darstellung:** Die Zahl kommt als `-90` mit ASCII-Bindestrich, die Legende im Kopf der View ist gesetzt mit
  typografischem `−`. Das Feld gleicht das beim Anzeigen an (`String(d).replace('-','−')`), sonst stehen in
  derselben Zeile zwei verschiedene Minuszeichen.

---

## 5 Thermostat-Wächter (`thermostat_waechter.js`)

**Aufgabe:** Fehler an den Heizkörper-Thermostaten **melden**, bevor man sie friert: Ventil nicht angepasst, schwergängig, Batterie schwach, Funk weg.
Das Skript ist **nur lesend** an den Geräten.

**Eingänge je Thermostat (`THERMOSTATE[i].oid`):**
* Haus-CCU (Adapter `hm-rpc.0`): `1.VALVE_STATE`, `1.LEVEL`, `1.ACTUAL_TEMPERATURE`, `1.SET_POINT_TEMPERATURE`, `0.LOW_BAT`, `0.UNREACH`, `0.CONFIG_PENDING`.
* Zweite CCU (nur über die Datenpunkte von `heizung_ccu.js`, weil dort `hm-rpc` `VALVE_STATE` nicht liefert).
  Wer nur **eine** CCU hat, trägt nur Einträge mit `ort:'Haus'` ein.

**`VALVE_STATE`** (Gerätestatus des Ventilantriebs) wird so eingestuft (`VS`):
| Code | Name | Text | Farbe | sofort Fehler? |
|---|---|---|---|---|
| 0 | STATE_NOT_AVAILABLE | Status nicht verfügbar | orange | nein |
| 1 | RUN_TO_START | Adapterlauf steht an | orange | nein |
| 2 | WAIT_FOR_ADAPTION | Adapterlauf fehlt | orange | **ja** |
| 3 | ADAPTION_IN_PROGRESS | Adapterlauf läuft | orange | nein |
| 4 | ADAPTION_DONE | OK | grün | – |
| 5 | TOO_TIGHT | Ventil schwergängig | rot | **ja** |
| 6 | ADJUSTMENT_TOO_BIG | Ventilhub zu groß | rot | **ja** |
| 7 | ADJUSTMENT_TOO_SMALL | Ventilhub zu klein | rot | **ja** |
| 8 | ERROR_POSITION | Ventilposition fehlerhaft | rot | **ja** |

**Entscheidungslogik `pruefen()` je Thermostat:**
```
seit[key].vs   = Zeitpunkt, seit dem der aktuelle Nicht-OK-Code besteht (Reset bei Codewechsel oder OK)
seit[key].un   = Zeitpunkt, seit dem UNREACH besteht
Fehler, wenn  (vs != 4) UND (sofort-Code ODER seit >= GRACE_MIN=30 min)
              ODER UNREACH seit >= 30 min          → "nicht erreichbar", rot
              ODER LOW_BAT                          → "Batterie schwach"
Hinweis (kein Fehler): CONFIG_PENDING                → "Konfiguration ausstehend"
OK = (vs == 4) && !UNREACH && !LOW_BAT
```
Die **Karenzzeit** (30 min) verhindert Fehlalarme: Adapterlauf-Zwischenzustände (1, 3) und kurze Funkausfälle sind nach Änderungen normal.

**Benachrichtigung:** Für jeden Thermostat wird der Meldetext (Probleme, durch Komma getrennt) mit dem **zuletzt gemeldeten** verglichen (`letzteMeldung[key]`).
Nur bei **Änderung** wird gesendet: neuer Fehler → `⚠️ Heizung – <Name>: <Problem>`, Entwarnung → `✅ … wieder in Ordnung`. Dazu täglich um **09:00** eine Erinnerung,
solange `ThermostatFehler` wahr ist. Versand: `sendTo('telegram.0','send',{text, chatId})` an alle `TELEGRAM_CHATS`; ein Fehler bei einem Empfänger blockiert die anderen nicht.
Test: Datenpunkt `0_userdata.0.Heizung.TelegramTest` auf `true` setzen.

**Ausgaben:** je Thermostat `Status, Statuscode, Farbe, OK, Ventil, Ist, Soll, Batterie, Erreichbar, Standort, Name` (nur bei Änderung geschrieben), gesamt `ThermostatFehler,
ThermostatFehlerText, AnzahlFehler, AnzahlThermostate, Stand`, außerdem **`Seite`** (die komplette View als HTML, `renderSeite`) und **`Banner`**
(`renderBanner`, leer wenn alles in Ordnung – kann in jede beliebige View eingebaut werden).

**Auslöser:** Änderung eines der überwachten Datenpunkte (`on({id, change:'any'}, planen)`; `planen` fasst mit 1,5 s Verzögerung zusammen) **und** alle 5 Minuten
(`schedule('*/5 * * * *')`, nötig, damit die Karenzzeiten ablaufen, auch wenn sich nichts ändert).

---

## 6 Batterie-Ampel (`batterien_uebersicht.js`)

Erzeugt aus `generatoren/batterie/batterien_vorlage.js` mit der Geräteliste `CCUS` (Zentralen mit `host`, darunter Geräte `{adr, typ, ort, bez}`).
Alle **5 Minuten** (`2,7,12,…,57`) wird je Gerät Kanal `:0` per XML-RPC gelesen (`rpcGet`) und mit `batterieStatus` bewertet (gleiche Regel wie 2.5).
Ein nicht lesbares Gerät wird als „unbekannt“ (−1) und „nicht erreichbar“ eingetragen, der Fehlertext landet in `Allgemein.Fehler` und gekürzt im Log.
Die Tabellenzeilen werden **absteigend nach Dringlichkeit** sortiert: erst Status (rot vor gelb vor grün), dann niedrigste Spannung je Zelle, dann Ort.
Je Zentrale entstehen `Tabelle_HTML` (fertige HTML-Tabelle), `Gesamt/Gruen/Gelb/Rot/Unbekannt/Unerreichbar`, dazu die Summen unter `Allgemein.*`.
Bei roter Ampel wird eine Warnung ins Log geschrieben.
**Die Geräteliste ist fest**: ein neues Batteriegerät muss in `geraete.json` ergänzt und das Skript neu erzeugt werden (`bauen.py`).

---

## 7 Zeitsteuerung (Cron und Timer)

**Es ist kein Cron-Eintrag auf dem Betriebssystem nötig.** Alle zeitgesteuerten Abläufe laufen **im ioBroker-Javascript-Adapter**:
`schedule('<Cron-Ausdruck>', fn)` (Cron-Syntax des Adapters, 5 Felder) und `setInterval`/`setTimeout`.

| Skript | Auslöser | Zweck |
|---|---|---|
| `heizung_ccu.js` | `schedule('*/1 * * * *')` | Gruppenwerte, Profilgrafik |
| | `setInterval(30 s)` | Geräte (Batterie, Funk, Fensterkontakte) |
| | `schedule('3,13,23,33,43,53 * * * *')` | Wochenprofile (MASTER) |
| | `setTimeout(3 s)` | Sollwert nach der Sammelzeit senden |
| | `setTimeout(10 s)` | Schloss wieder schließen |
| | `setTimeout(4 s)` | nach einem Befehl neu lesen |
| `rollladen_zeitplan.js` | `setInterval(1 s)` | Position (Simulation oder Aktor lesen) |
| | `setInterval(20 s)` | Zeitplan prüfen |
| | `setTimeout(60 s)` | Schloss wieder schließen |
| `thermostat_waechter.js` | `schedule('*/5 * * * *')` | Karenzzeiten auswerten |
| | `schedule('0 9 * * *')` | tägliche Erinnerung per Telegram |
| | Datenpunkt-Änderung + 1,5 s | sofortige Auswertung |
| `batterien_uebersicht.js` | `schedule('2,7,…,57 * * * *')` | Batterien lesen |
| `heizung_karten.js` | Datenpunkt-Änderung + 300 ms | Karten neu rendern |

**Zeitzone:** Die Skripte benutzen die lokale Uhrzeit des ioBroker-Rechners (`new Date()`). Stellen Sie die Zeitzone des Betriebssystems richtig ein (`timedatectl`),
sonst laufen Zeitplan und 09:00-Erinnerung falsch.
**Neustarts:** Die Skripte halten den Zustand in Datenpunkten (`Letzte_Hoch`, `Protokoll_JSON`, …), nicht im Speicher – ein Neustart verliert nichts außer ausstehenden Sendetimern (Sollwunsch, Schloss).
Nach jedem Start ist die Bedienung **gesperrt**.

---

## 8 Generatoren

Ein Aufruf erzeugt alles: `python3 generatoren/bauen.py` → `generatoren/ausgabe/`.

| Schritt | Programm | Eingabe | Ausgabe |
|---|---|---|---|
| 1 | `heizung/build_schwiegereltern.py` | Liste `ROOMS`, `FLOORS` im Programm | View „Räume“ als Projekt-JSON (Karten mit Bindungen) |
| 2 | `rollladen/build_view.py` | `rollladen/raeume.json` | View „Rollladen“ |
| 3 | `rollladen/build_script.py` | `raeume.json`, `vorlage.js` | `rollladen_zeitplan.js` (Raumliste in `/*ROOMS*/` eingesetzt) |
| 4 | `bauen.py` (Zusammenführung) | beide Views | ein Projekt mit den Views `Raeume` und `Rollladen` |
| 5 | `heizung/build_karten.py` | Projekt | **Ladezeit-Umbau:** jedes Widget mit Bindungen erhält die eine Bindung `…_Karten.kNN`, die Vorlagen kommen in `heizung_karten.js` (`/*TEMPLATES*/`), Navigationsleiste (`sw_nav.py`) wird ergänzt |
| 6 | `batterie/build_batterien_script.py` | `geraete.json` | `batterien_uebersicht.js` |
| 7 | `batterie/build_batterie_view.py` | – | View „Batterie“ (Widget-Nummern ab 1; `view_einfuegen.py` nummeriert um) |

`view_einfuegen.py` fügt eine View in ein vorhandenes Projekt ein (Kollisionen von Widget-IDs werden behoben).
`heizung/deploy_raeume.py` und `heizung/cdp_steps.py` sind **Werkzeuge der ursprünglichen Installation** (Einspielen über SSH auf einen bestimmten Rechner bzw. Screenshots per Chrome);
sie enthalten Platzhalter und müssen angepasst werden – in der Regel genügen die Befehle aus `docs/CLAUDE-CODE-ANLEITUNG.md`.

**Erzeugte Raumkarte (Orientierung, Höhen in px):** Kopfzeile mit Name und Betriebsart, Tacho (Kreisbogen `pathLength=100`, `stroke-dasharray`, Marker für den Sollwert),
Sollwert/Profil/Feuchte/Ventil rechts, Fenster-/Türzeile ab 356, Bedienblock, Profil-Grafik, Geräteliste. Der Kreisbogen ist für 10–30 °C ausgelegt
(Bogenlänge `(Ist−10)/20·75`). Die Farbskala: unter 18° blau, 18–20° hellblau, 20–22° grün, 22–24° gelb, 24–26° orange, darüber rot.

**View „Thermostate“ hat keinen Generator:** Sie ist **ein einziges HTML-Widget**, das an `0_userdata.0.Heizung.Seite` hängt (das Skript baut die Seite). Die View-Datei `views/thermostate.json` kann unverändert importiert werden.

---

## 9 Sicherheitsmodell der Bedienung

Die vis-2-Views haben **keine Anmeldung**. Wer die Adresse erreicht, kann bedienen. Schutz in drei Schichten, alle **im Skript**, nicht in der View:
1. **Schloss:** Befehle nur nach „Entsperren“ (Heizung 10 s, Rollladen 60 s); nach jedem Start gesperrt.
2. **Grenzen:** Soll 8–26 °C, Rollladen `0…max`; Schrittweite 0,5 °C.
3. **Ratenbegrenzung:** höchstens 20 Heiz-Befehle je Raum in 10 Minuten (schützt Funkbudget/Duty Cycle und Batterien).
Dazu der **Hauptschalter** `Allgemein.Bedienung_erlaubt`. Wer die Views im Internet erreichbar macht, muss zusätzlich vorschalten (Reverse-Proxy mit Anmeldung, VPN).
Die CCU selbst wird nur an den dokumentierten Stellen geschrieben: `SET_POINT_TEMPERATURE`, `CONTROL_MODE`, `BOOST_MODE`, `ACTIVE_PROFILE` (Gruppe), `LEVEL`/`STOP` (Rollladen).

---

## 10 Datenpunkt-Übersicht

| Bereich | Präfix | Wichtigste Punkte |
|---|---|---|
| Heizung | `0_userdata.0.<Heizung>.<Raum>.*` | `Soll, Ist, Ventil, Betriebsart, Modus_Code, Sollmodus_Code, Fenster_Gruppe, Profil, Soll_laut_Profil, Timeline_SVG, Stellen.Soll_Schritt/Soll_Ziel/Befehl/Status` |
| | `…Geraete.<adr>.*` | `UNREACH, LOW_BAT, OPERATING_VOLTAGE, RSSI_DEVICE, Batterie_Status, STATE` |
| | `…Allgemein.*` | `Entsperrt, Bedienung_erlaubt, Verbindung, Fehler, Aktualisiert, Fenster_offen, Batterie_gelb/rot, Protokoll_*` |
| Karten | `0_userdata.0.<Heizung>_Karten.kNN` | fertiges HTML je Widget |
| Rollladen | `0_userdata.0.Rollladen_<Projekt>.<Raum>.*` | `Position, Ziel, Fahrt, Auto, Hoch_Min, Runter_Min, Befehl, Naechste, Heute, Funk_dBm, Funk_Geraet, Funk_Zentrale, Funk_Stand` |
| Batterie | `0_userdata.0.Batterien.<Zentrale>.*` | `Tabelle_HTML, Gesamt, Gruen, Gelb, Rot` |
| Wächter | `0_userdata.0.Heizung.*` | `ThermostatFehler(Text), AnzahlFehler, Seite, Banner, TelegramTest, <key>.*` |

Die Präfixe stehen **als Konstante `P` oben im jeweiligen Skript** und **als Text in den Generatoren** (`P = "0_userdata.0.Schwiegereltern."` usw.). Wer sie ändert,
muss Skript **und** Generator anpassen und die Views neu bauen.

---

# Hybridschema — Anlagenbild einer Gas-/Wärmepumpen-Heizung

**Skript:** `skripte/hybridschema.js` · **View:** `views/heizung_schema.json` ·
**Generator:** `generatoren/hybridschema/build_view.py` · **Bilder:** `bilder/hybridschema/*.svg`

Gedacht für eine Hybridheizung aus Luft/Wasser-Wärmepumpe und Gas-Brennwertkessel an einem
gemeinsamen Systemregler, die über **eBUS** mitgelesen wird (Adapter `ebus.1`). Die Anbindung ist
**ausschließlich lesend** — es wird nichts gesteuert.

## Die fünf Betriebsarten

Fünf deckungsgleiche SVG-Bilder liegen übereinander; sichtbar ist immer genau eines, gesteuert
über `0_userdata.0.Hybridschema.Modus` (ein sechstes Bild kommt als Auflage hinzu, siehe unten):

`standby` · `wp_heizen` · `wp_warmwasser` · `gas_heizen` · `gas_warmwasser`

Das Skript bestimmt den Modus alle 30 Sekunden:

1. Kein eBUS-Signal → `standby`.
2. Gaskessel über der Einschaltschwelle → je nach Speichertemperatur `gas_warmwasser` oder `gas_heizen`.
3. Sonst nach dem Statuscode der Wärmepumpe → `wp_warmwasser` oder `wp_heizen`.
4. Sonst `standby`.

Geschrieben wird **nur, solange `Automatik = true`** ist. Ein Knopfdruck in der View (Wert ohne
`ack`) schaltet die Automatik selbsttätig ab; der Knopf „Automatik" schaltet sie wieder ein.

## Ein sechstes Bild, das kein Modus ist: Umwälzung im Stillstand

Läuft die Heizkreispumpe, während **kein Erzeuger** arbeitet — Pumpennachlauf, Taktpause —, dann
zirkuliert der Heizkreis trotzdem und gibt die Restwärme aus dem Kesselinhalt ab. `standby` zeigt
aber **null Flusspfade**, das Bild behauptete also Stillstand.

Gelöst **ohne** sechsten Modus, damit die Zustandslogik des Skripts unberührt bleibt:
`umwaelzung.svg` ist `standby.svg` plus den **vollständigen** Heizkreis in eigener Klasse
`flow-circ`, eingeblendet von einem HTML-Widget mit `<img>` über den Schemabildern:

```
display:{a:…Hybridschema.Modus;b:…Hybridschema.Pumpe_Heizkreis;(a==='standby')?((b==='an')?'block':'none'):'none'}
```

Drei Dinge daran sind wichtig:

- **`z-index` und `pointer-events`.** Das Widget liegt deckungsgleich über den Bildern (`z-index 2`
  gegen 1), aber unter den Infokästen. Ohne **`pointer-events: none`** — am Rahmen *und* am Bild —
  fängt eine solche Auflage sämtliche Knöpfe darunter ab.
- **Verschachtelte Bedingung statt `&&`.** In einer vis-Bindung ist jedes `&` heikel, weil es als
  Beginn einer HTML-Entität gelesen werden kann; die Bindung bricht dann still. Die Schachtelung
  `(a===…)?((b===…)?x:y):y` kommt ohne `&` aus.
- **Der ganze Kreis, nicht nur der Teil nach dem Mischer.** Die Pumpe fördert durch Kessel,
  Mischer, Heizkörper und Rücklauf; wer nur die Leitungen nach dem Mischer einblendet, zeichnet
  einen Kreis, der nicht geschlossen ist.

> **Und die Farbe muss mitgedacht werden:** Ohne Erzeuger gibt es kaum Spreizung — gemessen
> 41,9 °C Vorlauf gegen 42,0 °C Rücklauf. Rot gegen Blau wäre hier eine Behauptung. Stattdessen
> einheitlich gedämpft (`#cdd9e5`) und mit **2 s** statt 1,2 s Umlaufzeit langsamer: es wird Wärme
> verteilt, nicht erzeugt.

## Woran erkannt wird, ob der Gaskessel brennt — drei Ebenen

Ein konventioneller Kessel hängt meist über einen **Buskoppler** am eBUS und liefert dort
**keine Kesseltemperatur**. Ob er brennt, beantwortet `gasBrennt()` in drei Stufen, jede mit
einer Altersgrenze — eine Antwort, die zu alt ist, wird verworfen statt geglaubt:

| Ebene | Quelle | gilt, wenn | Konstante |
|---|---|---|---|
| 1 | **Flammensignal des Geräts** (`v32.Flame`) | echter Wahrheitswert **und** höchstens 8 Min alt | `FLAMME_MAX_ALTER_MIN` |
| 2 | **Gasdurchfluss** aus dem Zähler | höchstens 15 Min alt | `FLUSS_MAX_ALTER_MIN` |
| 3 | **Leistungsaufnahme** (Zwischenstecker), Hysterese | immer | `Gas_Ein_W` / `Gas_Aus_W` |

Die Reihenfolge ist in zwei Schritten gewachsen, und beide Schritte lohnen das Nachlesen:

* **Der Strom allein taugt nicht.** Gemessen wurden **21,4 W im Betrieb** und **35–38 W im
  Stillstand** — die Schwelle von 26 W lag mitten in der Grundlast und zeigte das Gegenteil des
  Richtigen. Eine Taktpause sieht aus wie Betrieb.
* **Der Gaszähler hängt nach.** Er wird optisch nur alle 5 Minuten gelesen und mittelt über das
  Intervall. Nach dem Abschalten meldet er noch Durchfluss — im Betrieb gemessen: Flamme aus um
  10:32, Ventil zu um 10:42, Zähler meldet um 10:43 noch 0,49 m³/h. Das Flammensignal kommt im
  Mittel **2,3 Minuten früher** und hängt am Ende nicht nach.

> **Konsequenz für die Anzeige:** Eine Kachel darf aus einem Zählerwert **nicht** „Brenner läuft"
> folgern. Zeige den Wert und sage dazu, dass er nachhängt; das Urteil gehört zur Ebene 1.
> Genau dieser Fehler steckte hier bis zum 07.12.2026 in der Erklärkachel.

> **Nicht verwechseln:** Das Gerät meldet ein Flammen**signal**, aber keine Isttemperatur. Eine
> Kesselwassertemperatur gibt es als Messwert nicht.

## Überwachung der Regleruhr

Der Regler führt eine eigene Uhr, nach der **alle Zeitprogramme** laufen (Heizzeiten,
Warmwasser, Zirkulation). Geht sie falsch, heizt die Anlage zur falschen Zeit — ohne dass
irgendetwas als Störung erscheint. Das Skript rechnet den Versatz bei jedem Durchlauf nach:

| Datenpunkt | Inhalt |
|---|---|
| `Reglerzeit` | Datum und Uhrzeit, wie der Regler sie meldet |
| `Zeitversatz_Min` | Versatz in Minuten, positiv = Regler geht vor |
| `Zeitversatz_Text` | Klartext für die Anzeige |

Die View zeigt darüber ein Warnband, das ab fünf Minuten Abweichung von Grün auf Braun wechselt.

> **Der entscheidende Punkt:** Verglichen wird die Reglerzeit mit `…Time.lastup` — dem Zeitpunkt,
> zu dem der eBUS-Dienst sie **tatsächlich vom Bus geholt** hat — und **nicht** mit „jetzt".
> Der Regler wird nur alle paar Minuten abgefragt; gegen „jetzt" gerechnet schwankt der Versatz
> um genau diese Abfragelücke.

## Drei Fallen, die beim Bau Zeit gekostet haben

**1. `ts` ist kein Beleg für Frische.** Der ioBroker-Adapter schreibt einen unveränderten Wert
immer wieder neu und frischt damit den Zeitstempel `ts` auf, obwohl der eBUS-Dienst längst nichts
Neues geholt hat. Gemessen: `ts` eine Minute alt, `lastup` 71 Minuten. **Die richtige Prüfgröße
ist `<nachricht>.lastup`.** Umgekehrt gilt: ein alter `ts` ist ein sicherer Beleg für tot.

**2. Viele eBUS-Datenpunkte sind Karteileichen.** In der Beispielanlage lieferten von 56
Datenpunkten des Heizgeräts nur **fünf** noch frische Werte; sieben Anzeigen der View waren
42 Tage eingefroren und zeigten falsche Zahlen, ohne das kenntlich zu machen. **Vor jeder neuen
Bindung den Zeitstempel prüfen, nicht nur den Wert.** Mehrfeld-Nachrichten (Laufzeit und Starts
eines Verdichters) liegen unter `.fields.runtime.value` / `.fields.cycles.value` — wer nur nach
`.fields.value.value` sucht, findet sie nicht.

**3. Fühler und Rohrgruppe nicht verwechseln.** Die Fühler am Mischermodul heißen **S1, S2, S9**
(so auch die eBUS-Felder `s1`/`s2`/`s9`). **R1** ist dagegen die Bezeichnung der
**Mischer-Rohrgruppe** aus dem Lieferschein. Das Schemabild hatte die Fühler mit R beschriftet,
die Seitenleiste mit S — dieselbe Größe unter zwei Namen in einem Bild.

**4. HTML-Entities zerbrechen eine vis-2-Bindung.** Eine Entity endet auf `;`, und genau dieses
Zeichen trennt in der Bindung den Variablenteil vom Ausdruck:

```
{a:…Zeitversatz_Min;Math.abs(a)>5?"&#9888;":"&#10003;"}   → zeigt nur "0"
```

**In Bindungen nie `&…;` schreiben, sondern das Zeichen direkt einsetzen** (`⚠`, `✓`, `—`).
Außerhalb der geschweiften Klammern sind Entities unbedenklich.

## Ein Bauteil aus dem Schema nehmen

`generatoren/hybridschema/anlage_korrigieren.py` zeigt, wie das geht, ohne dass Rohre im Nichts
enden. In der Beispielanlage waren ein **Pufferspeicher** und eine **Fußbodenheizung**
eingezeichnet, die es gar nicht gibt.

**Ein Bauteil zu löschen genügt nicht** — seine Leitungen müssen mit:

* Der Puffer hatte einen Vorlauf **hinein** und einen **heraus**. Beide werden zu **einer**
  durchgehenden Leitung zusammengezogen (Hydraulikstation → Mischerkreis), der Rücklaufstutzen
  entfällt.
* Die Fußbodenheizung hatte je einen Vor- und Rücklaufstich; beide entfallen, der Heizkörper
  bleibt als einziger Verbraucher.

> **Ein Behälter *im* Gerät ist etwas anderes als ein Pufferspeicher.** Der oben entfernte Puffer
> war ein **eigenes Gerät**, das es in der Anlage nicht gab. Der Gaskessel hat davon unabhängig
> einen **Wasserinhalt, der als Heizwasserpuffer dient**; der ist seit 07.12.2026 im Kesselgehäuse
> eingezeichnet, mit Wärmeschichtung und Konvektionsblasen — **aber nur in den Bildern, in denen
> der Brenner wirklich läuft**. In Stillstand und Wärmepumpenbetrieb bleibt das Wasser kühl, sonst
> behauptet das Bild etwas Falsches.

## Flussrichtung, Ventile und Mischer — worauf es in den Schemabildern ankommt

**Die Fließrichtung steckt in der Reihenfolge der Koordinaten.** Die Animation ist
`@keyframes pipeFlow { from { stroke-dashoffset: 40; } to { stroke-dashoffset: 0; } }` — ein
fallender `dashoffset` schiebt das Strichmuster vom `M`-Punkt zum Pfadende. Wer eine Leitung
„nur verlängert" und dabei den Startpunkt vertauscht, dreht damit unbemerkt den Strom um. Beim
Nachziehen der Kesselanschlüsse ist genau das passiert: zwei Vorläufe liefen **in** den Puffer
hinein, während daneben der Vorlauf nach außen floss.

**Bauteile sollen ihren Zustand zeigen, und zwar in einer gemeinsamen Farbsprache:**

| Farbe | Bedeutung |
|---|---|
| `#ee2b2b` | heißer Zulauf |
| `#ef8b3c` | warmer Abgang, aktives Bauteil |
| `#5aa8d6` | Rücklauf |
| `#1e293b` | gesperrter Weg |
| `#f8fafc` | neutral, kein Durchfluss (Mischer) |
| `#cbd5e1` | neutral, kein Durchfluss (Umschaltventil) |
| `#cdd9e5` | Durchlass ohne Temperaturgefälle (Umwälzung) |

> **Zwei Töne für „kein Durchfluss“, und das mit Absicht** (Entscheidung des Besitzers 08.12.2026): Der
> Mischer steht auf hellem Grund und bekommt `#f8fafc`, das Umschaltventil hat ein schwarzes
> Gehäuse, auf dem der etwas dunklere Ton `#cbd5e1` besser sitzt. Die Bedeutung ist dieselbe;
> jedes Bauteil bleibt in sich bei **einem** Ton über alle Bilder. Wer prüft, muss beide als
> Ruhe-Farben gelten lassen — zusammen mit `#1e293b`.

So gelöst sind das **Umschaltventil** (`device-dhw-diverter`, drei Fassungen) und seit dem
07.12.2026 auch der **Mischer** (`device-mixer`: offen im Heizbetrieb, gesperrt im
Warmwasserbetrieb, neutral im Stillstand).

> **Farbe bekommt nur, wo auch ein Flusspfad anliegt.** Nach der Mischer-Korrektur entstand der
> Verdacht, das Umschaltventil sei in `gas_heizen`/`wp_heizen` falsch neutral: dort heizt die
> Anlage, also müsse doch Wasser hindurch. Der Verdacht war falsch. Das Ventil
> (`device-dhw-diverter`, 995/585) liegt **ausschließlich im Warmwasser-Ladeweg** — zwei
> Erzeugerzuläufe, Wärmepumpe von oben und ecoVIT von rechts, auf einen Abgang zur Rohrwendel.
> Es wählt, **welcher Erzeuger den Speicher lädt**, nicht zwischen Heizen und Warmwasser; das
> dafür zuständige Ventil ist ein anderes Bauteil und sitzt in der Wärmepumpe. Im Heizbetrieb
> trägt am Umschaltventil **kein einziger** `flow-`Pfad — der Heizungsvorlauf läuft auf einer
> ganz anderen Strecke zum Mischer. Neutral ist dort richtig; „angleichen" hätte genau den
> Fehler erzeugt, der am Mischer behoben wurde.
>
> **Die Regel:** Ob ein Bauteil Farbe zeigen darf, entscheidet **nicht der Betriebsmodus**,
> sondern ob an seinen Anschlusspunkten ein `flow-`Pfad anliegt. „Die Anlage heizt" ist kein
> Beleg dafür, dass ein **bestimmtes** Bauteil durchströmt wird. Das ist nachprüfbar statt zu
> vermuten: die Anschlusskoordinaten in den Pfaddaten suchen, Punkt für Punkt.
>
> Zu den **Ruhe-Farben** zählt dabei auch `#1e293b`: ein gesperrter Weg ist genau dann richtig,
> wenn nichts fließt. Eine Prüfung, die nur `#f8fafc` als Ruhe gelten lässt, meldet den Mischer
> in den Warmwasserbildern falsch an.

> **Sagen, was abgeleitet ist.** Die Mischerstellung ist **keine Messung** — der Regler meldet
> mit `Hc1MixerMovement` nur **Bewegung**, keine Position. Die Darstellung folgt dem
> Betriebsmodus: im Warmwasserbetrieb ist der Heizkreis gesperrt (`disablehc = 1`). Wer solche
> Ableitungen nicht dokumentiert, erzeugt ein Bild, dem man mehr glaubt, als es weiß.

> **Prüfen lässt sich das mit einem kleinen Skript** statt mit dem Auge: je Bild alle
> `<path class="flow-…">` auflisten und jede Bauteilgruppe über alle Bilder hinweg per Hash
> vergleichen. Gruppen, die in **allen** Zuständen gleich sind, zeigen ihren Zustand nicht —
> so fiel hier auf, dass der Mischer und der Heizkörper immer gleich aussahen.

> **Vorsicht bei der Sichtkontrolle:** ImageMagick rendert `fill="url(#…)"` nicht und ignoriert
> den `<style>`-Block. In so erzeugten PNGs fehlen **alle** Verlaufsfüllungen und **alle**
> Flusslinien — daraus darf man nicht schließen, dass ein Bauteil fehlt. Brauchbar ist das nur
> für Bauteile mit Inline-Attributen.
>
> **Vollständig rendert ein Browser ohne Oberfläche**, direkt auf die SVG-Adresse:
> ```
> chrome --headless=new --disable-gpu --hide-scrollbars \
>   --user-data-dir=<eigenes Profil> --window-size=1600,1200 \
>   --screenshot=<ziel.png> "http://<host>:8082/vis-2.0/<projekt>/img/<datei>.svg"
> ```
> **Einzelne SVGs** gehen damit einwandfrei. Die **komplette View** dagegen nicht — die bleibt im
> Ladebild hängen, weil die Websocket-Verbindung nicht fertig wird.

> **Jede Animation braucht ein Rohr darunter.** Zu jedem `<path class="flow-…">` muss ein
> gezeichnetes Rohr existieren, das **jeden einzelnen Eckpunkt** des Pfades trägt. Wird ein
> Bauteil aus dem Bild genommen, bleibt leicht die zugehörige Animation stehen — dann wandern
> Punkte durch leeren Raum, und niemand sieht es, weil dort ja nichts ist, was auffallen könnte.
> Die Prüfung muss **Punkt für Punkt** arbeiten, nicht „ein Rohr deckt den ganzen Pfad": lange
> Strecken bestehen aus mehreren Stücken, sonst meldet die Prüfung Fehlalarme.

Gearbeitet wird über die **`d`-Attribute**, nicht über die Klassen: Dieselbe Leitung kommt je
nach Betriebsart ein- oder zweimal vor — einmal als Rohr, einmal als Strömungsanimation.

> **Eine Zeichnung ist kein Beleg für den Bestand.** Was gezeichnet ist, muss es nicht geben;
> maßgeblich sind Rechnung und Augenschein. Im Zweifel nachfragen, bevor man ein Bauteil
> beschriftet — sonst steht ein Name an einem Behälter, den niemand je eingebaut hat.

## Die Bilder beschriften

`generatoren/hybridschema/typen_labels.py` schreibt die Gerätetypen in die fünf SVG-Bilder —
in den freien Streifen zwischen Rohrleitung und den Platzhalterrahmen der Messwert-Kacheln, mit
denselben x-Mitten, damit Typ und Messwert bündig übereinanderstehen. Die Typbezeichnungen stehen
oben im Skript und sind für die eigene Anlage anzupassen.

Ein Gerät ohne eigene Messwert-Kachel — in der Beispielanlage der Pufferspeicher — bekommt sein
Schild **senkrecht auf den Zylinder** (Liste `SENKRECHT`, `rotate(-90)`, dunkle Schrift auf hellem
Blech). Rings um einen solchen Behälter verlaufen meist Leitungen, und der freie Streifen unten
gehört schon den Kacheln.

**Wo Platz ist, wird gemessen statt geschätzt:** das SVG einmal rendern und die Helligkeit der
in Frage kommenden Rechtecke prüfen (reines Schwarz = frei). Die Gerätepositionen holt man sich
nicht per Regex aus der Datei — `transform`-Attribute verfälschen das —, sondern im Browser über
`getBBox()` der benannten Gruppen (`device-*`).
