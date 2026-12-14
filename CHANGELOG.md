# Changelog

## [2.0.2] - 13.12.2026
### Hinzugefügt
- Panel `wes` mit denselben Alignment-, Coverage-QC- und Annotationseinstellungen wie `wes_panel` ergänzt; SNV-Calling, Coverage-QC (v1.0.15) und Annotation erhalten `wes`, CNV wird bis zur Unterstützung übersprungen.
- Kombi-Läufe über eine TSV-Zuordnung mit getrennten Parametern und Ausgabeordnern; automatische Erkennung von Beladungstabellen.
- Neue Panels `t_lymphoid` (UMI-basierte SNV-/Indel-Analyse mit CNV) und `EGP` (bisher `reste_panel`) sowie `mrd_flt3` für FLT3-ITD-Indel-Analysen.
- Vorbekannte Varianten für SNV- und Indel-Annotation: automatische Dateisuche oder `--voi`, einschließlich Zusammenführen mehrerer TSVs und Erhalt von Wildtyp- und Freitext-Zeilen.
- `--skip_primer_clip` ergänzt; `--skip_dedup` deaktiviert die Deduplikation zuverlässig für alle Panels.
### Geändert
- `panel_var_annotate` für SNV- und Indel-Annotation auf 1.0.10 aktualisiert; `mrd_flt3` verwendet standardmäßig `minvaf=0.003` und `minvad=200`.
- SNV- und Indel-Annotation verwenden standardmäßig den integrierten VEP-Cache. `--vep_cache` kann weiterhin einen lokalen Cache auswählen.
- Spaltenüberschriften in Beladungstabellen, QC-Zuordnungen und vorbekannten Varianten werden vereinheitlicht. Eindeutige Tippfehler werden korrigiert.
- SNV- und Indel-Annotation filtern vor der Annotation bei 1 % VAF. Für `mrd` gilt bei der SNV-Annotation weiterhin 0,2 %; `mrd_flt3` und `tkd` sind von der neuen Schwelle ausgenommen.
- Run-Logdatei um Startbefehl, Panels und tatsächlich verwendete Modulversionen erweitert, einschließlich wiederverwendeter Ergebnisse bei `-resume`.
### Behoben
- CNV-Analyse für `t_lymphoid` und Übergabe der Panel-Zuordnungen an Coverage-QC korrigiert, auch in gemischten Läufen bzw. bei verlinkten Alignment-Verzeichnissen.
- Die CNV-Analyse für `myeloid` und `lymphom` wählt bei erkannten DRAGEN-BAMs die passende DRAGEN-Referenz.
- Coverage-QC akzeptiert die bisherigen Spaltenüberschriften `MOLGEN Nr`, `Auftrag` und `NGS Panel` in Zuordnungsdateien.
- GRCh38-abhängige QC- und CNV-Schritte werden vor dem Start geprüft. Die Ausgabe ins Ergebnisverzeichnis funktioniert auch mit Nextflow 25.10.0.
### Modul-Versionen
  - `ngs_dna_align`: 1.0.2
  - `ngs_snv_call`: 1.0.3
  - `panel_cov_qc`: 1.0.15
  - `panel_cnv_analysis`: 1.0.11
  - `panel_indel_call`: 1.0.3
  - `panel_var_annotate`: 1.0.10

## [2.0.1] - 05.08.2026
### Hinzugefügt
- MRD und B-Lymphoid panels
- Option `--skip_dedup` verhindert Deduplikation (UMIs werden trotzdem entfernt)
### Geändert
- `--mode` entfernt; `--panel` wählt den Workflow jetzt eindeutig aus.
- `b_lymphoid` als UMI-basierter Amplicon-Workflow ergänzt.
- MRD-Workflow angepasst:
  - UMI-Extraktion und indel-freundliches Alignment sind standardmäßig aktiv
  - SNV-Calling verwendet `--no_pre_realign`
  - Coverage-QC verwendet standardmäßig `mincov=15000`
  - Annotation verwendet standardmäßig `mincov=6000`, `minvaf=0.2`, `minvad=30` und schließt `weak_evidence` aus
### Modul-Versionen
  - `ngs_dna_align`: 1.0.1
  - `ngs_snv_call`: 1.0.2
  - `panel_cov_qc`: 1.0.14
  - `panel_cnv_analysis`: 1.0.11
  - `panel_indel_call`: 1.0.3
  - `panel_var_annotate`: 1.0.8

## [2.0.0] - 29.06.2026
### Hinzugefügt
- Gesamt-validierte Pipeline
### Modul-Versionen
  - `ngs_dna_align`: 1.0.1
  - `ngs_snv_call`: 1.0.2
  - `panel_cov_qc`: 1.0.13
  - `panel_cnv_analysis`: 1.0.11
  - `panel_indel_call`: 1.0.3
  - `panel_var_annotate`: 1.0.7

## [1.0.5] - 28.04.2026
### Hinzugefügt
- CovQC v1.0.13: Anhand-PDF wird erstellt
### Modul-Versionen
  - `ngs_dna_align`: 1.0.1
  - `ngs_snv_call`: 1.0.1
  - `panel_cov_qc`: 1.0.13
  - `panel_cnv_analysis`: 1.0.10
  - `panel_indel_call`: 1.0.2
  - `panel_var_annotate`: 1.0.7

## [1.0.4] - 12.03.2026
### Hinzugefügt
- VarFlow für MRD teilweise angepasst:
  - `mrd` als Analysemodus ergänzt
  - `mrd` als Panel ergänzt
  - MRD-spezifische Default-Schwellen für Coverage-QC und Annotation ergänzt
  - Option `extract_umis` für MRD-Alignment ergänzt
  - CNV-Analyse wird im Modus `mrd` nicht ausgeführt
### Modul-Versionen
  - `ngs_dna_align`: 1.0.1
  - `ngs_snv_call`: 1.0.1
  - `panel_cov_qc`: 1.0.12
  - `panel_cnv_analysis`: 1.0.10
  - `panel_indel_call`: 1.0.2
  - `panel_var_annotate`: 1.0.7

## [1.0.3] - 03.12.2025
### Hinzugefügt
- VarFlow-Log-Datei wird erstellt
### Modul-Versionen
  - `ngs_dna_align`: 1.0.0
  - `ngs_snv_call`: 1.0.1
  - `panel_cov_qc`: 1.0.11
  - `panel_cnv_analysis`: 1.0.10
  - `panel_indel_call`: 1.0.2
  - `panel_var_annotate`: 1.0.6

## [1.0.2] - 03.11.2025
### Hinzugefügt
- Option, um panel_indel_call im Amplicon-Modus zu überspringen (`skip_indel`).
### Modul-Versionen
  - `ngs_dna_align`: 1.0.0
  - `ngs_snv_call`: 1.0.1
  - `panel_cov_qc`: 1.0.11
  - `panel_cnv_analysis`: 1.0.10
  - `panel_indel_call`: 1.0.2
  - `panel_var_annotate`: 1.0.5

## [1.0.1] - 01.10.2025
### Hinzugefügt
- Run-ID wird in SampleSheet.csv gesucht wenn nicht explizit angegeben.
### Modul-Versionen
  - `ngs_dna_align`: 1.0.0
  - `ngs_snv_call`: 1.0.1
  - `panel_cov_qc`: 1.0.10
  - `panel_cnv_analysis`: 1.0.9
  - `panel_indel_call`: 1.0.2
  - `panel_var_annotate`: 1.0.4

## [1.0.0] - 05.08.2025
### Hinzugefügt
- Initiale Version der nextflow pipeline `VarFlow`.
- Module für Alignment (`ngs_dna_align`), Coverage-QC (`panel_cov_qc`),  
  CNV-Analyse (`panel_cnv_analysis`), SNV-Calling (`ngs_snv_call`)  
  und Annotation (`panel_var_annotate`), sowie Indel-Calling (`panel_indel_call`).  
- Automatisches Zusammenstellen aller Outputs in ein zentrales  
  `varflow.<run_id>.<date>`-Verzeichnis.
- Modus-Auswahl über `--mode` (`wes` oder `amplicon`).
- Input-Optionen: Ordner mit FASTQs, BAMs, VCFs, oder BAMs und VCFs
### Modul-Versionen
  - `ngs_dna_align`: 1.0.0
  - `ngs_snv_call`: 1.0.1
  - `panel_cov_qc`: 1.0.9
  - `panel_cnv_analysis`: 1.0.8
  - `panel_indel_call`: 1.0.1
  - `panel_var_annotate`: 1.0.3
