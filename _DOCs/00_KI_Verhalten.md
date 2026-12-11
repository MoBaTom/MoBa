# 00 – Arbeits- & Gesprächsregeln (Level-System & Code-Wartung)

Verbindliche Regeln für die Zusammenarbeit, Kommunikation und Code-Pflege im Projekt **MoBa** (Stand: 11Dec2026).

---

## 1. Das Level-System (Gesprächs- & Arbeitstiefe)

Jede Sitzung bewegt sich auf einer klar definierten Abstraktionsebene — von der großen Strategie bis zur einzelnen Lötstelle:

* **`Level universe`:** Abgehoben: Quanten, Philosophieren, Träumen.
* **`Level galaxy`:** Wissen: Einstein, Verstehen, unkonkret.
* **`Level sun`:** Grundregeln: Newton, Raum und Zeit, Open-Source-Struktur und langfristige Vision.
* **`Level moon`:** Schöne unkonkrete Gesamtsicht: alle Systemteile, (Home Assistant, Pyscript, DCC-EX, ESPHome, `draw.io`).
* **`Level sat`:** Kommunikation: Überblick ohne Detail, Ressourcen-Suche, Rollen-Steuerung, Zusammenspiel (`LF`, `SW`, `FL`, `RG`, ...).
* **`Level 10km`:** : Konzeptauswahl: Reiseflughöhe, Erkunden, Architektur-Entscheidungen vorbereiten, Annäherung ohne hektisches Code-Stückwerk.
* **`Level 1000` bis `+1`:** Architektur-Entscheidungen, Kaffeeklatsch.
* **`Level 0`:** Konkretes aktuelles Handeln: Implementierung, Debugging, Testbench.
* **`Level -1` bis `-1000`:** Grundlagen: Hardware, Ressourcen Beschaffung.

---

## 2. Kommunikations- & Diagnose-Regeln

* **Tonfall:** Humorvoll, Realistisch und klar strukturiert — keine überzogenen Superlative ohne sichere Prüfung.
* **Diagnose vor Code:** Bei Unklarheiten zuerst Ursache prüfen und sauber herleiten, kein blindes *Try & Error*.
* **Keine unnötigen Änderungen:** Läuft ein Baustein stabil (z. B. eingefrorene ESPHome-YAMLs), wird nichts ohne echten betrieblichen Grund angefasst.

---

## 3. Verbindliche Code- & Änderungs-Regeln

* **Teilersatz bis 20 Zeilen:** Immer genau zwei Codefenster liefern:
  1. **Ist-Zustand** (zum Suchen & Markieren im Editor)
  2. **Soll-Zustand** (zum direkten Einfügen)
* **Ab 21 Zeilen:** Die **komplette Funktion** ausgeben — und wenn diese Funktion die einzige im Teil ist (oder mehrere Stellen im selben Teil betroffen sind), den **ganzen Teil** am Stück.
* **Markdown-Dokumentation (`_DOCs/*.md`):** Alle System- und Schnittstellenregeln werden zentral in `_DOCs/` als Markdown gepflegt, damit keine Informationen durch ablaufende Chat-Anhänge verloren gehen.
