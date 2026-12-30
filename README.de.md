# DEEBOT Sperrflächeneditor – Version 0.3.0-alpha.2

Diese Erweiterung dient zur lokalen Bearbeitung von Sperrflächen des DEEBOT 900 (Modell-ID `ls1ok3`) über Bumper und die native Ecovacs-Integration in Home Assistant. Sie verändert weder Bumper noch die offizielle Integration.

## Installation über HACS

1. HACS → Drei-Punkte-Menü → Benutzerdefinierte Repositories.
2. `https://github.com/hojac-team/ha-deebot-boundary-editor` mit Kategorie **Integration** hinzufügen.
3. Integration herunterladen und HA-Core neu starten.
4. Einstellungen → Geräte & Dienste → Integration hinzufügen → **DEEBOT Boundary Editor**. Den vorhandenen Ecovacs-Sauger auswählen. Voraussetzung ist eine funktionierende lokal konfigurierte Ecovacs-Integration (HTTP-REST-Adresse von Bumper), eine aktivierte Kartenentität und Modell `ls1ok3`. Gerätespezifische Zugangsdaten müssen nicht erneut eingegeben werden.
5. Einstellungen → Dashboards → Ressourcen → Ressource hinzufügen (ggf. erweiterten Modus im Benutzerprofil aktivieren). URL: `/deebot_boundary_editor/deebot-boundary-editor-card.js?v=0.3.0-alpha.2`, Typ: JavaScript-Modul.
6. Im gewünschten Dashboard eine manuelle Karte hinzufügen:

```yaml
type: custom:deebot-boundary-editor-card
title: DEEBOT – Sperrflächen
grid_options:
  columns: 12
  rows: auto
```

## Robotersteuerung

Über der Karte werden Status, **Alles reinigen / Pause / Fortsetzen**, **Stopp** und **Zur Station** angezeigt. Die Bedienelemente verwenden die vorhandenen nativen HA-Aktionen und sind in allen Kartenmodi sichtbar. Die Gesamtreinigung ist ausdrücklich von der Raum- bzw. Rechteckreinigung getrennt und wird bestätigt. Bei ungespeicherten Sperrflächenänderungen ist der Start gesperrt. Ob der native Startbefehl einen pausierten gezielten Auftrag korrekt fortsetzt, ist noch nicht geprüft; deshalb erscheint beim Fortsetzen ein Hinweis.

## Gezielte Reinigung – Testversion 0.2

In **Räume** werden die vom DEEBOT gelieferten Raumumrisse farbig dargestellt. Einen Raum antippen und **Reinigen** bestätigen. In **Rechteck** lässt sich ein temporärer grüner Reinigungsbereich aufziehen. Die roten Sperrflächen bleiben in beiden Modi unverändert.

Der Roboter muss angedockt sein. Vor dem Start werden Karten- und Sperrflächenrevision (bei Raumauswahl zusätzlich die Raumrevision) geprüft. Der Zielmodus wird durch `GetCleanState` kontrolliert. Bei unklarer Rückmeldung den Roboter beobachten, nicht blind erneut starten. **Zur Station** nutzt die native HA-Aktion.

Die XML-Befehle wurden am DEEBOT 900 inklusive Rückkehr zur Station praktisch getestet. Die erste Paketversion mit grafischer Bedienung wurde im laufenden HA getestet. Die allgemeinen Steuerungsschaltflächen und die neue HA-Raumentität in alpha.3 müssen noch im laufenden HA geprüft werden. Zunächst werden je ein Raum oder Rechteck und ein Durchgang unterstützt. Gespeicherte Rechteckflächen, mehrere Räume, weitere Durchgänge und Zoom folgen erst nach Prüfung.

## Benutzerberechtigungen (alpha.4)

| Funktion | Normale Benutzer* | Administratoren* |
| --- | --- | --- |
| Karte und Raumumrisse anzeigen | Ja | Ja |
| Gesamtreinigung, Raum und Rechteck reinigen | Ja | Ja |
| Roboter steuern | Ja | Ja |
| Sperrflächen ändern | Nein | Ja |
| Sperrzeit und Zeitpläne anzeigen | Ja | Ja |
| Sperrzeit und Zeitpläne verändern | Nein | Ja |
| Native HA-Raumzuordnung konfigurieren | Nein | Ja |

*Jeweils bei entsprechender HA-Entitätsberechtigung. Zum Anzeigen müssen die native Staubsaugerentität und die Kartenbildentität lesbar sein. Zur Reinigung ist zusätzlich die Steuerungsberechtigung für den nativen Sauger nötig. Wer nur Leserechte hat, sieht die Karte und Räume, aber kann keine Reinigung starten. Für den Detaildialog sind zusätzlich Rechte für die neue Raumentität erforderlich. Die Bearbeitungswerkzeuge sind bei Nicht-Administratoren ausgeblendet. Der Server prüft jeden WebSocket-Aufruf separat und blockiert direkte unberechtigte Schreibversuche. Die Regelung gilt für diese Integration; separat angebotene Aktionen anderer Integrationen werden dadurch nicht eingeschränkt.


## Sperrzeiten und Zeitpläne (0.3-Vorschau)

Der Reiter **Zeitpläne** zeigt die direkt im DEEBOT gespeicherte Sperrzeit (Beginn, Ende, aktiviert/deaktiviert) und die nativen Reinigungszeitpläne. Administratoren mit Steuerungsberechtigung können die Uhrzeiten speichern (auch über Mitternacht) oder separat die Sperrzeit aktivieren/deaktivieren. Der Roboter muss angedockt sein. Vor dem Schreiben wird der aktuelle Stand verglichen und privat gesichert; anschließend werden beide Uhrzeiten und der Schaltzustand erneut gelesen. Bis zu 20 Sicherungen pro Konfiguration bleiben in `.storage/deebot_boundary_editor.quiet_backup.<entry_id>`. Bei unklarer Rückmeldung zuerst aktualisieren und prüfen. Normale berechtigte Nutzer erhalten Lesezugriff.

`GetBlockTime`, `SetBlockTime`, `GetOnOff` und `SetOnOff` (Typ `b`) wurden am DEEBOT 900 praktisch geprüft: Werte ändern, zurücklesen, wiederherstellen und erneut prüfen. Die Sperrzeit-Bedienung der Paketversion alpha.1 wurde im laufenden Home Assistant bestätigt. Die Sperrzeit ist eine Einstellung des Roboters; die Integration sperrt nicht selbst andere HA-Aktionen oder manuelle Starts. Das Verhalten der Sperrzeit in allen Reinigungsmodi ist noch nicht geprüft.

**Native Zeitplanverwaltung (alpha.2).** Administratoren können bei angedocktem DEEBOT wöchentliche Gesamtreinigungen anlegen, Uhrzeit und Wochentage bearbeiten, aktivieren/deaktivieren und einzelne Zeitpläne löschen. Neue Zeitpläne werden zunächst deaktiviert gespeichert. Diese Vorschau unterstützt bis zu zehn Zeitpläne; maßgeblich ist die lokale Roboterzeit. Die Bitmaske beginnt mit Sonntag; die Karte zeigt die Tage in der Reihenfolge Montag bis Sonntag an. Unbekannte Reinigungsarten und zusätzliche XML-Felder bleiben schreibgeschützt. Zeitpläne ohne Wiederholung sind bei unterstütztem Format anzeigbar, deaktivierbar und löschbar, aber hier nicht anlegbar oder aktivierbar.

Die XML-Befehle `AddSched`, `ModSched` und `DelSched` wurden am DEEBOT 900 (ARM-Firmware 2.1.3) inklusive Anlegen, Aktivieren, Deaktivieren und Löschen bei unveränderten bestehenden Zeitplänen praktisch bestätigt. Vor jeder Änderung wird die aktuelle Liste geprüft und separat privat gesichert (bis zu 20 XML-Sicherungen unter `.storage/deebot_boundary_editor.schedule_backup.<entry_id>`). Anschließend wird die gesamte Liste zurückgelesen; nur das geräteverwaltete Zusatzfeld `f` des bearbeiteten Ziels darf sich zusätzlich ändern. Bei unklarem Status keine automatische Wiederholung. Bei der Installation werden keine vorhandenen Zeitpläne geändert und keine HA-eigenen Timer erzeugt. Geplante Raumreinigung und einmalige Zeitpläne folgen später; die neue alpha.2-Karte muss noch im laufenden HA geprüft werden.

## Native HA-Raumzuordnung (ab alpha.3)

Die Integration legt zusätzlich die Staubsaugerentität **DEEBOT Raumreinigung** an. Sie liest dieselben Räume wie der Karteneditor, spiegelt den Zustand der nativen Ecovacs-Entität und leitet unterstützte normale Befehle (Start, Pause, Stopp, Station, Robotersuche und Saugstärke) an diese weiter. Die Originalintegration bleibt unverändert. Gezieltes Fortsetzen ist noch nicht geprüft; die neue Entität verweigert daher den generischen Start bei pausiertem Auftrag.

1. In der Karte auf **Details** tippen oder unter Einstellungen → Geräte & Dienste → DEEBOT Sperrflächeneditor die neue Entität öffnen.
2. **Reinigung nach Bereich → Konfigurieren** öffnen. Die nummerierten Räume des Roboters den vorhandenen HA-Bereichen zuordnen und speichern. Die farbige nummerierte Karte hilft bei der Identifizierung.
3. Im Karteneditor aktualisieren und **Räume** öffnen. Zugeordnete HA-Namen erscheinen in den Auswahldetails und – bei kurzen Namen – auf der Karte.
4. Bei angedocktem DEEBOT einen einzelnen zugeordneten Bereich über die neue Entität reinigen. Für Automatisierungen die native HA-Aktion `vacuum.clean_area` mit der neuen Entität als explizitem Ziel und einem Bereich auswählen.

Beispiel (Entitäts-ID und Bereichs-ID durch die tatsächlichen IDs ersetzen):

```yaml
action: vacuum.clean_area
target:
  entity_id: vacuum.deebot_raumreinigung
data:
  cleaning_area_id:
    - beispielbereich
```

**Noch experimentell:** Je Auftrag ist genau ein Raum mit einem Durchgang erlaubt, mehrere Segmente werden vor dem Senden abgelehnt. Die Raum-ID enthält einen Fingerabdruck des Umrisses. Bei veränderter Karte oder normaler Verfeinerung eines Raumumrisses muss die Zuordnung ggf. erneut gespeichert werden. So wird eine versehentliche Reinigung eines anderen Raums vermieden. Die Sperrflächen bleiben unverändert. Die HA-Entität und Zuordnung müssen noch am laufenden HA erprobt werden; vorhandene Ecovacs-Bedienung und Karteneditor bleiben verfügbar.

Die Raumzuordnung verändert keine Roboter-Zeitpläne und erzwingt keine Sperrzeiten für andere HA-Aktionen.


## Nutzung

- Die bestehende SVG-Karte dient als Hintergrund. Die Sperrflächen werden maßstabsgetreu darüber angezeigt. Bei unklarer Zuordnung zwischen SVG und Roboterkoordinaten ist das Bearbeiten gesperrt.
- **+ Sperrfläche**: Rechteck aufziehen.
- **Auswählen**: Fläche antippen, verschieben oder eine ihrer Ecken ziehen.
- **Löschen**: ausgewählte Fläche aus dem Entwurf entfernen.
- **Verwerfen**: Entwurf zurücksetzen.
- **Speichern**: Nach Bestätigung die gesamte Liste übertragen, anschließend Rückleseprüfung.

Das Gerät muss vor jedem Schreibvorgang angedockt sein. Die bestehende Sperrflächenliste wird vor dem Schreiben geprüft und in HA gesichert (bis zu 20 Sicherungen in `.storage/deebot_boundary_editor.backup`). Die letzte Sperrfläche kann in dieser Version bewusst nicht gelöscht werden. Beim getesteten XML-Gerät vergibt der Schreibbefehl neue IDs.

Der erste Praxistest an einem DEEBOT 900 bestätigt die HACS-Installation, Geräteauswahl, Kartendarstellung, das Anlegen, Verschieben, Skalieren und Löschen von Sperrflächen sowie das Speichern mit Rückleseprüfung. Diese erste Version ist weiterhin experimentell und bislang nur an einer Installation getestet. Bitte zuerst die Karte lesen und visuell vergleichen, danach einen Entwurf zeichnen und verwerfen. Erst bei korrekten Positionen einen Schreibtest durchführen. Bei Abweichungen nicht blind erneut speichern und den Roboter nicht starten. Virtuelle Sperrflächen sind kein verlässlicher alleiniger Absturzschutz. Externe Clients dürfen nicht gleichzeitig dieselben Sperrflächen ändern.

Die veränderte Sperrfläche wurde im Praxistest auch auf der nativen Ecovacs-Karte angezeigt. Ob die automatische Aktualisierung ohne Neuladen zuverlässig funktioniert, ist noch nicht ausdrücklich bestätigt. Wenn das Kartenbild nicht synchron ist, Ecovacs neu laden und im Editor aktualisieren.

Die Karte prüft die HA-Entitätsberechtigungen bei jedem Aufruf. Die neue Raumentität verlangt auch die Steuerungsberechtigung für das Originalgerät. Voraussetzung ist ein per Bumper selbstgehostetes unterstütztes Gerät und mindestens eine vorhandene Sperrfläche; keine Cloud- oder JSON-Modelle.

[Englische Dokumentation](README.md) · [Entwicklungsplanung](ROADMAP.md)
