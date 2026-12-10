1. German
2. English

# Victron Venus OS – SoC Ladebegrenzung (GUI v2 & VRM)

Ein leichtgewichtiger Hintergrunddienst für **Victron Venus OS** (Raspberry Pi & Cerbo GX), der einen virtuellen Schalter mit Prozent-Schieberegler in der **GUI v2** und im **VRM-Portal** bereitstellt. Sobald der eingestellte Ziel-SoC erreicht ist, wird der Ladestrom zentral über **DVCC** auf `0 A` begrenzt und nach Unterschreiten der Hysterese (2 %) automatisch wieder freigegeben.

## Funktionen

* **Nahtlose GUI v2 & VRM Integration:** Erscheint als dimmbarer Schalter unter *Schalter → Batterie* sowie im VRM-Portal unter *Tasten*.
* **Live-Status im Namen:** Zeigt Zustand und Zielwert direkt an (z. B. `Ladebegrenzung (80 %) · Bereit`, `· Aktiv` oder `· Aus`) und ergänzt den BMS-Namen in der Kurzübersicht bei aktiver Begrenzung um `· Limit aktiv (80 %)`.
* **DVCC-Steuerung:** Setzt `MaxChargeCurrent` auf `0 A` und stellt beim Deaktivieren, Ausschalten oder Neustarten den zuvor eingestellten Maximalstrom automatisch wieder her.
* **Updatesicher:** Läuft komplett unter `/data/` und überlebt Venus-OS-Firmware-Updates.
* **Optional – Zweistufige BMS-MOSFET-Abschaltung:** Wenn das BMS den D-Bus-Pfad `/Io/ForceChargingOff` unterstützt (oder über das optionale Patch-Skript für JK BMS freigeschaltet wird), sperrt der Dienst **5 Sekunden nach dem DVCC-Stopp** zusätzlich den Lade-MOSFET im BMS. Dadurch stoppen auch externe Ladequellen ohne Datenverbindung zum GX-Gerät (z. B. 230V-Ladegeräte oder nicht vernetzte Ladebooster), während der Entladepfad für Verbraucher aktiv bleibt.

---

## Voraussetzungen

1. **Venus OS** (getestet mit GUI v2).
2. **DVCC muss aktiviert sein:** In der GUI v2 unter *Einstellungen → DVCC → DVCC* auf **Ein** stellen.
3. Ein BMS oder Batteriemonitor (z. B. SmartShunt oder `dbus-serialbattery`), der den SoC an Venus OS meldet.

---

## Installation

Per SSH mit dem Venus-OS-Gerät verbinden und folgende Befehle ausführen:

```bash
cd /data
wget -O soc_limiter.py https://raw.githubusercontent.com/Madmax-rs/venus-os-soc-limiter/main/soc_limiter.py
wget -O install.sh https://raw.githubusercontent.com/Madmax-rs/venus-os-soc-limiter/main/install.sh
chmod +x install.sh
./install.sh
```

Nach der Installation erscheint das Gerät **SoC Ladebegrenzung** sofort auf der Schalter-Seite unter **Batterie**.

---

## Optional: BMS Lade-MOSFET Abschaltung einbinden (inkl. JK-BMS Patch)

Standardmäßig regelt `soc_limiter.py` alle über VE.Direct / VE.Can / VE.Bus verbundenen Victron-Ladegeräte (z. B. MPPT-Solarladeregler) über DVCC ab. **Externe Ladegeräte ohne Datenkabel** (z. B. 230V-Netzladegeräte oder einfache Ladebooster) laufen dabei weiter, weil sie das DVCC-Signal nicht empfangen.

Um auch diese Ladequellen zu stoppen, kann zusätzlich der **Lade-MOSFET im BMS** geschaltet werden (Entladen bleibt dabei aktiv):

* **Stufe 1 (sofort bei Ziel-SoC):** DVCC setzt `MaxChargeCurrent = 0 A` (MPPT regelt lastfrei herunter).
* **Stufe 2 (5 Sekunden verzögert):** `/Io/ForceChargingOff` wird auf `1` gesetzt – das BMS sperrt den Ladepfad.
* **Wiedereinschalten:** Zuerst wird `/Io/ForceChargingOff` wieder auf `0` gesetzt (Akku hängt wieder als Puffer am Netz), anschließend wird `MaxChargeCurrent` freigegeben.

> **Wichtiger Hinweis zur Hardware:** Das Öffnen des Lade-MOSFETs unter voller Ladeleistung eines 230V-Laders oder starken Ladeboosters erzeugt einen Lastabwurf im Bordnetz, bis das Ladegerät selbst abschaltet. Vor dem Dauerbetrieb sollte das Verhalten unter Beobachtung der Systemspannung getestet werden.

### Freischaltung für JK BMS (`dbus-serialbattery` v2.0)

In `dbus-serialbattery` (getestet mit `2.0.20250729` und JK BMS B2A8S20P / `0x4E 0x57`-Protokoll) ist der D-Bus-Pfad `/Io/ForceChargingOff` für das JK BMS standardmäßig nicht verdrahtet. Mit dem optionalen Patch-Skript wird dieser Schalter im JK-BMS-Treiber aktiviert:

```bash
wget -O /data/patch_jkbms_mosfet.py https://raw.githubusercontent.com/Madmax-rs/venus-os-soc-limiter/main/optional/patch_jkbms_mosfet.py
python3 /data/patch_jkbms_mosfet.py
```

1. Das Skript legt automatisch eine Sicherung (`jkbms.py.bak`) an, ergänzt den seriellen Schaltbefehl (`Register 0xAB`) in `bms/jkbms.py` und startet `dbus-serialbattery` neu.
2. In den **JK-BMS-Einstellungen** in Venus OS erscheint danach ein neuer Schalter zum Erzwingen der Ladeabschaltung (`/Io/ForceChargingOff`).
3. `soc_limiter.py` erkennt diesen Schalter automatisch und nutzt ihn ab sofort ohne weitere Anpassung.

**Patch rückgängig machen:**
```bash
python3 /data/patch_jkbms_mosfet.py --revert
```

**MOSFET-Steuerung im SoC-Limiter deaktivieren (nur DVCC nutzen):**
```bash
dbus -y com.victronenergy.settings /Settings/SoCLimiter/EnableBmsMosfet SetValue 0
```
*(Mit `1` wird die automatische MOSFET-Steuerung wieder aktiviert. Hinweis: Nach einem Update von `dbus-serialbattery` muss der Treiber-Patch bei Bedarf erneut ausgeführt werden.)*

---

## Deinstallation

```bash
/data/install.sh --uninstall
```
