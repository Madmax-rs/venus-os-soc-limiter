# Venus OS Virtual SoC Limiter

[English](#english) | [Deutsch](#deutsch)

<p align="left">
  <img src="images/gui-v2-switches.png" alt="Venus OS GUI v2 SoC Limiter" width="60%">
</p>


## English

A lightweight virtual D-Bus switch device (`com.victronenergy.switch.soc_limiter`) for **Victron Venus OS (GUI v2 & GUI v1)** that limits battery charging to a configurable target State of Charge (SoC), includes a periodic 100% calibration cycle (**SoC BatteryLife**), and automatically adapts its UI language to your Venus OS system language (**German** or **English**).

### Features

* **Configurable Charge Limit (5–100%):** Pauses charging via DVCC (`MaxChargeCurrent = 0 A`) once the target SoC is reached and automatically resumes charging after a **2% hysteresis** drop.
* **Optional BMS Charge MOSFET Cutoff:** If your BMS exposes `/Io/ForceChargingOff` (e.g., JK BMS via `dbus-serialbattery`), the charge MOSFET is opened 5 seconds after DVCC limits the current to prevent inductive load dumps—and automatically re-enabled when charging resumes or if the script stops.
* **SoC BatteryLife (Periodic 100% Calibration):** Temporarily bypasses the SoC limit after a configurable interval (default: **14 days**) until the battery reaches a true full charge (`SoC >= 99.5%`, full absorption voltage, and tail current `0–2 A` sustained for 30 seconds).
* **Native Venus OS Notifications:** Sends a native Venus OS notification when a 100% calibration cycle becomes due.
* **Automatic Language Detection:** Follows `/Settings/Gui/Language` (`de` → German, all other languages → English) in real time.
* **Clean GUI v2 Integration:** Shows **Charge Limit** and **SoC BatteryLife** in the Switch tab under *Battery*, while keeping **Calibration Notification** and **Calibration Interval** hidden by default under *Settings → Devices → SoC Limiter* (can be toggled visible in the UI whenever needed).
* **Firmware-Update Safe:** Installed in `/data/soc_limiter.py` and autostarted via `/data/rc.local`.

### Prerequisites

* Victron Venus OS device (Cerbo GX, Ekrano GX, or Raspberry Pi)
* **DVCC enabled** (*Settings → DVCC → On*)

### Installation & Update

Connect via SSH to your Venus OS device and run:

```bash
wget -qO- [https://raw.githubusercontent.com/Madmax-rs/venus-os-soc-limiter/main/install.sh](https://raw.githubusercontent.com/Madmax-rs/venus-os-soc-limiter/main/install.sh) | bash
```

### Usage in Venus OS (GUI v2)

1. **Switch Tab (*Battery*):**
   * **Charge Limit (80 %):** Toggle the limiter on/off and set the target SoC slider (`5–100%`).
   * **SoC BatteryLife:** Toggle periodic 100% calibration on/off and view remaining days (`14 d left`, `100% due`, or `100% cycle active`).
2. **Changing Calibration Settings in GUI v2:**
   * Open **Settings → Devices → SoC Limiter**.
   * Select **Output 3: Calibration Notification** or **Output 4: Calibration Interval (14 days)** and temporarily enable **Show UI control**.
   * Adjust the setting in the Switch tab under *Settings*, then hide **Show UI control** again.

### D-Bus Settings Reference (`/Settings/SoCLimiter/`)

All settings persist in Venus OS (`com.victronenergy.settings`):

| D-Bus Path | Default | Description |
| :--- | :--- | :--- |
| `/Settings/SoCLimiter/Enabled` | `1` | Enable (`1`) or disable (`0`) the SoC limiter |
| `/Settings/SoCLimiter/TargetSoc` | `80` | Target charge limit in `%` (`5–100`) |
| `/Settings/SoCLimiter/BatteryLifeEnabled` | `1` | Enable (`1`) or disable (`0`) periodic 100% calibration |
| `/Settings/SoCLimiter/CalibrationDays` | `14` | Calibration interval in days (`1–90`) |
| `/Settings/SoCLimiter/NotifyCalibration` | `1` | Enable (`1`) or disable (`0`) native calibration notification |
| `/Settings/SoCLimiter/EnableBmsMosfet` | `1` | Also switch BMS charge MOSFET via `/Io/ForceChargingOff` (`1`/`0`) |
| `/Settings/SoCLimiter/FullVoltage` | `0.0` | Manual full-charge voltage threshold (`0.0` = auto from BMS `MaxChargeVoltage - 0.2 V`) |

### Optional: JK BMS Charge MOSFET Patch (`dbus-serialbattery`)

If you use `dbus-serialbattery` with a JK BMS and want the charge MOSFET to disconnect 5 seconds after reaching the SoC limit:

```bash
wget -qO- [https://raw.githubusercontent.com/Madmax-rs/venus-os-soc-limiter/main/optional/patch_jkbms_mosfet.py](https://raw.githubusercontent.com/Madmax-rs/venus-os-soc-limiter/main/optional/patch_jkbms_mosfet.py) | python3
```

*(Note: Re-run after updating `dbus-serialbattery`.)*

### Uninstall

```bash
wget -qO- [https://raw.githubusercontent.com/Madmax-rs/venus-os-soc-limiter/main/uninstall.sh](https://raw.githubusercontent.com/Madmax-rs/venus-os-soc-limiter/main/uninstall.sh) | bash
```
## License

This project is licensed under the [MIT License](LICENSE).---

## Deutsch

Ein schlankes virtuelles D-Bus-Schaltgerät (`com.victronenergy.switch.soc_limiter`) für **Victron Venus OS (GUI v2 & GUI v1)**, das die Batterieladung auf einen einstellbaren Ziel-SoC begrenzt, eine regelmäßige 100-%-Kalibrierung (**SoC BatteryLife**) integriert und seine Beschriftungen automatisch an die eingestellte Venus-OS-Systemsprache (**Deutsch** oder **Englisch**) anpasst.

### Funktionen

* **Einstellbares Ladelimit (5–100 %):** Pausiert die Ladung bei Erreichen des Ziel-SoC über DVCC (`MaxChargeCurrent = 0 A`) und gibt sie nach **2 % Hysterese** automatisch wieder frei.
* **Optionale BMS-MOSFET-Abschaltung:** Unterstützt das BMS `/Io/ForceChargingOff` (z. B. JK BMS über `dbus-serialbattery`), öffnet das Skript den Lade-MOSFET 5 Sekunden nach der DVCC-Abregelung – und gibt ihn beim Entladen oder Beenden des Skripts sofort wieder frei.
* **SoC BatteryLife (Regelmäßige 100-%-Kalibrierung):** Setzt das Ladelimit nach einem einstellbaren Intervall (Standard: **14 Tage**) vorübergehend aus, bis der Akku vollständig geladen ist (`SoC >= 99,5 %`, Ladeschlussspannung erreicht und Schweifstrom `0–2 A` für 30 Sekunden gehalten).
* **Native Venus-OS-Benachrichtigungen:** Sendet eine Systembenachrichtigung in Venus OS, sobald eine 100-%-Kalibrierung fällig ist.
* **Automatische Spracherkennung:** Übernimmt `/Settings/Gui/Language` (`de` → Deutsch, alle anderen Sprachen → Englisch) ohne Neustart.
* **Aufgeräumte GUI-v2-Integration:** Zeigt **Ladelimit** und **SoC BatteryLife** im Schalter-Tab unter *Batterie*, während **Kalibrierungs-Benachrichtigung** und **Kalibrierungs-Intervall** unter *Einstellungen → Geräte → SoC Limiter* standardmäßig ausgeblendet sind und bei Bedarf per *Steuerung anzeigen* eingeblendet werden können.
* **Updatesicher:** Installation unter `/data/soc_limiter.py` mit Autostart über `/data/rc.local`.

### Voraussetzungen

* Victron Venus OS (Cerbo GX, Ekrano GX oder Raspberry Pi)
* **DVCC aktiviert** (*Einstellungen → DVCC → Ein*)

### Installation & Update

Per SSH auf dem Venus-OS-Gerät verbinden und ausführen:

```bash
wget -qO- [https://raw.githubusercontent.com/Madmax-rs/venus-os-soc-limiter/main/install.sh](https://raw.githubusercontent.com/Madmax-rs/venus-os-soc-limiter/main/install.sh) | bash
```

### Bedienung in Venus OS (GUI v2)

1. **Schalter-Tab (*Batterie*):**
   * **Ladelimit (80 %):** Ladelimit ein-/ausschalten und Ziel-SoC per Schieberegler (`5–100 %`) festlegen.
   * **SoC BatteryLife:** Regelmäßige 100-%-Kalibrierung ein-/ausschalten und Resttage ablesen (`noch 14 T`, `100% fällig` oder `100%-Zyklus läuft`).
2. **Kalibrierungs-Einstellungen in GUI v2 ändern:**
   * **Einstellungen → Geräte → SoC Limiter** öffnen.
   * **Ausgang 3: Kalibrierungs-Benachrichtigung** oder **Ausgang 4: Kalibrierungs-Intervall (14 Tage)** auswählen und vorübergehend **Steuerung anzeigen** aktivieren.
   * Gewünschten Wert im Schalter-Tab unter *Einstellungen* ändern und **Steuerung anzeigen** danach wieder deaktivieren.

### D-Bus-Einstellungen (`/Settings/SoCLimiter/`)

Alle Werte werden dauerhaft in Venus OS (`com.victronenergy.settings`) gespeichert:

| D-Bus-Pfad | Standard | Beschreibung |
| :--- | :--- | :--- |
| `/Settings/SoCLimiter/Enabled` | `1` | Ladelimit ein- (`1`) oder ausschalten (`0`) |
| `/Settings/SoCLimiter/TargetSoc` | `80` | Ziel-SoC in `%` (`5–100`) |
| `/Settings/SoCLimiter/BatteryLifeEnabled` | `1` | Regelmäßige 100-%-Kalibrierung ein- (`1`) oder ausschalten (`0`) |
| `/Settings/SoCLimiter/CalibrationDays` | `14` | Kalibrierungs-Intervall in Tagen (`1–90`) |
| `/Settings/SoCLimiter/NotifyCalibration` | `1` | Systembenachrichtigung bei fälliger Kalibrierung (`1`/`0`) |
| `/Settings/SoCLimiter/EnableBmsMosfet` | `1` | BMS-Lade-MOSFET über `/Io/ForceChargingOff` mitschalten (`1`/`0`) |
| `/Settings/SoCLimiter/FullVoltage` | `0.0` | Manuelle Voll-Spannungsschwelle (`0.0` = automatisch aus BMS `MaxChargeVoltage - 0,2 V`) |

### Optional: JK-BMS-MOSFET-Patch (`dbus-serialbattery`)

Falls `dbus-serialbattery` mit einem JK BMS genutzt wird und der Lade-MOSFET 5 Sekunden nach Erreichen des Ladelimits ebenfalls abschalten soll:

```bash
wget -qO- [https://raw.githubusercontent.com/Madmax-rs/venus-os-soc-limiter/main/optional/patch_jkbms_mosfet.py](https://raw.githubusercontent.com/Madmax-rs/venus-os-soc-limiter/main/optional/patch_jkbms_mosfet.py) | python3
```

*(Hinweis: Nach einem Update von `dbus-serialbattery` erneut ausführen.)*

### Deinstallation

```bash
wget -qO- [https://raw.githubusercontent.com/Madmax-rs/venus-os-soc-limiter/main/uninstall.sh](https://raw.githubusercontent.com/Madmax-rs/venus-os-soc-limiter/main/uninstall.sh) | bash
```
## License

This project is licensed under the [MIT License](LICENSE).
