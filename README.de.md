# DEEBOT Sperrflächeneditor – Version 0.2.0-alpha.2

Diese Erweiterung dient zur lokalen Bearbeitung von Sperrflächen des DEEBOT 900 (Modell-ID `ls1ok3`) über Bumper und die native Ecovacs-Integration in Home Assistant. Sie verändert weder Bumper noch die offizielle Integration.

## Installation über HACS

1. HACS → Drei-Punkte-Menü → Benutzerdefinierte Repositories.
2. `https://github.com/hojac-team/ha-deebot-boundary-editor` mit Kategorie **Integration** hinzufügen.
3. Integration herunterladen und HA-Core neu starten.
4. Einstellungen → Geräte & Dienste → Integration hinzufügen → **DEEBOT Boundary Editor**. Den vorhandenen Ecovacs-Sauger auswählen. Voraussetzung ist eine funktionierende lokal konfigurierte Ecovacs-Integration (HTTP-REST-Adresse von Bumper), eine aktivierte Kartenentität und Modell `ls1ok3`. Gerätespezifische Zugangsdaten müssen nicht erneut eingegeben werden.
5. Einstellungen → Dashboards → Ressourcen → Ressource hinzufügen (ggf. erweiterten Modus im Benutzerprofil aktivieren). URL: `/deebot_boundary_editor/deebot-boundary-editor-card.js?v=0.2.0-alpha.2`, Typ: JavaScript-Modul.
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

Die XML-Befehle wurden am DEEBOT 900 inklusive Rückkehr zur Station praktisch getestet. Die erste Paketversion mit grafischer Bedienung wurde im laufenden HA getestet. Die neuen allgemeinen Steuerungsschaltflächen in alpha.2 müssen noch im laufenden HA geprüft werden. Zunächst werden je ein Raum oder Rechteck und ein Durchgang unterstützt. Benannte gespeicherte Flächen, Automationsaktionen, mehrere Räume, weitere Durchgänge und Zoom folgen erst nach Prüfung.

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

Nur für HA-Administratoren, ein per Bumper selbstgehostetes unterstütztes Gerät und mindestens eine vorhandene Sperrfläche; keine Cloud- oder JSON-Modelle.

[Englische Dokumentation](README.md) · [Entwicklungsplanung](ROADMAP.md)
