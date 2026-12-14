# VarFlow

VarFlow is a Nextflow DSL2 pipeline for targeted DNA sequencing analysis. It orchestrates containerized modules for alignment, SNV calling, coverage QC, CNV analysis, and variant annotation, and it can start from FASTQ, BAM, VCF, or mixed BAM/VCF inputs depending on how far upstream processing has already been completed.

## What VarFlow Does

VarFlow standardizes routine panel and exome analysis into a single reproducible workflow:

- Aligns paired-end FASTQs to `hg19` or `hg38`
- Performs SNV calling from aligned BAMs
- Runs coverage QC with panel-specific minimum coverage defaults
- Runs CNV analysis for `wes_panel`, `lymphom`, `myeloid`, `b_lymphoid`, `t_lymphoid`, and `EGP`
- Annotates SNVs with VEP
- Runs indel calling and annotation for amplicon panels and `mrd_flt3` when enabled
- Publishes all outputs into a single run-specific directory together with a pipeline log file

All analysis steps run inside Docker containers pinned in the workflow modules.

## Panel Workflows

The selected panel determines the complete analysis workflow; a separate mode parameter is not needed:

| Panel | Workflow | Default `mincov` | Default `minvaf` | Default `minvad` | Notes |
| --- | --- | ---: | ---: | ---: | --- |
| `wes` | Whole-exome / hybrid capture | 200 | 1.0 | 10 | Alignment, SNV calling, coverage QC, and annotation; CNV skipped until supported |
| `wes_panel` | Whole-exome / hybrid capture | 200 | 1.0 | 10 | CNV enabled by default |
| `lymphom`, `myeloid` | Amplicon sequencing | 400 | 1.5 | 10 | Indel calling enabled unless `--skip_indel` is set |
| `b_lymphoid`, `t_lymphoid` | UMI-based amplicon sequencing | 400 | 1.5 | 10 | UMI extraction, indel calling, and CNV analysis enabled |
| `EGP` | Einzel-Gen-Panel, UMI-based amplicon sequencing | 400 | 1.5 | 10 | Passed as `reste_panel` to SNV/QC/annotation and `EGP` to CNV; UMI extraction and indel calling enabled; CNV enabled |
| `mrd` | MRD processing | 15000 for coverage QC, 6000 for annotation | 0.2 | 30 | CNV is skipped automatically |
| `mrd_flt3` | FLT3 MRD indel analysis | 2500000 for coverage QC; container default for annotation | 0.003 | 200 | SNV calling, SNV annotation, and CNV skipped; indel calling uses `-f 0.00003 -s 3` |

Additional panel-dependent behavior in alignment:

- `wes` and `wes_panel`: default to `dedup_mode=umi`; alignment receives no panel argument
- `lymphom` and `myeloid`: default to `dedup_mode=none`, skip trimming, and use indel-friendly alignment
- `b_lymphoid`, `t_lymphoid`, and `EGP`: default to `dedup_mode=umi` and UMI extraction; UMI extraction can be disabled with `--extract_umis false`
- `mrd` and `mrd_flt3`: default to `dedup_mode=umi`, UMI extraction, and indel-friendly alignment; UMI extraction can be disabled with `--extract_umis false`

`wes` is passed unchanged to `ngs_snv_call`, `panel_cov_qc` (v1.0.15), and `panel_var_annotate`. It uses the same alignment options, coverage QC defaults (`mincov=200`, `lowcov=100`), and annotation thresholds as `wes_panel`, including user overrides. Coverage QC runs for FASTQ, BAM, and combined BAM/VCF inputs unless `--skip_covqc` is set. CNV is skipped until supported; indel analysis is also omitted. `wes` is accepted in panel assignment TSVs and retained in output paths and run logs.

`mrd_flt3` runs alignment, coverage QC (using panel `mrd_flt3` with `mincov=2500000`), `panel_indel_call`, and `panel_var_annotate_indel` (using panel `mrd_flt3`). Indel annotation defaults to `minvaf=0.003` (`-f 0.003`) and `minvad=200` (`-r 200`); `mincov` uses the container's panel default. Explicit `--mincov`, `--minvaf`, or `--minvad` values override these defaults. These annotation overrides do not change the caller's fixed `-f 0.00003 -s 3` arguments.

VarFlow passes `--af_th_hard 1.0` to SNV and indel annotation for `wes`, `wes_panel`, `lymphom`, `myeloid`, `b_lymphoid`, `t_lymphoid`, and `EGP` wherever those steps run. This applies a 1% VAF filter before annotation. The `mrd` SNV annotation uses `--af_th_hard 0.2` and excludes `weak_evidence` calls. `mrd_flt3` indel annotation omits the hard VAF filter. MRD SNV calling disables pre-realignment.

## Supported Input Entry Points

Exactly one of the following input options must be provided:

| Input option | Expected content | Pipeline entry point |
| --- | --- | --- |
| `--reads_dir` | Paired FASTQs | Full workflow starting with alignment |
| `--bams_dir` | BAM files | Starts from SNV calling / downstream analyses |
| `--vcfs_dir` | VCF files | Annotation only |
| `--bam_vcf_dir` | BAM and VCF files in one directory | Coverage QC, CNV, annotation, and optional indel calling |

`mrd_flt3` accepts FASTQ, BAM, or combined BAM/VCF input; VCF-only input is rejected because indel calling requires BAMs. SNV calling and standard variant annotation remain skipped for every supported entry point.

CNV uses the in-house reference for VarFlow-aligned BAMs. For `--bams_dir` and `--bam_vcf_dir`, VarFlow reads the BAM `@PG` records and selects the DRAGEN reference when they identify DRAGEN. BAMs without a DRAGEN program record use the in-house reference. A CNV run requires all input BAMs to agree on the reference type. The bundled DRAGEN references support `myeloid` and `lymphom` on GRCh37 and GRCh38.

Coverage QC for `wes` requires GRCh38. Of the bundled in-house CNV references, only `wes_panel` supports GRCh37. For a GRCh37 run, `--skip_covqc` and `--skip_cnv` can exclude steps that need GRCh38 resources.

Run ID selection is resolved in this order:

1. `--run_id` if explicitly supplied
2. `RunName` or `RunID` from `SampleSheet.csv` in the input directory, or its direct parent, when `--samplesheet true`
3. An auto-generated default such as `myeloid_hg38_r123456`

## Requirements

- A [Java runtime supported by your Nextflow version](https://www.nextflow.io/docs/stable/install.html)
- Nextflow `24.10.0` or newer
- Docker

SNV and indel annotation use the VEP cache bundled in the annotation image by default.

## Installation

```bash
git clone https://github.com/mvz-hp/VarFlow.git
cd VarFlow
```

You can also run the published pipeline directly:

```bash
nextflow run mvz-hp/VarFlow -profile docker [options]
```

## Common Run Examples

### 1. Full WES run from FASTQs

```bash
nextflow run main.nf \
  -profile docker \
  --panel wes_panel \
  --reads_dir /path/to/fastqs \
  --run_id WES_run_001 \
  --assembly hg38 \
  --cpus 16
```

### 2. Amplicon run from BAMs

```bash
nextflow run main.nf \
  -profile docker \
  --panel myeloid \
  --bams_dir /path/to/bams \
  --assembly hg38 \
  --mincov 500 \
  --minvaf 2.0 \
  --cpus 8
```

### 3. Annotation-only run from VCFs

```bash
nextflow run main.nf \
  -profile docker \
  --panel wes_panel \
  --vcfs_dir /path/to/vcfs
```

### 4. MRD-oriented run from FASTQs

```bash
nextflow run main.nf \
  -profile docker \
  --panel mrd \
  --reads_dir /path/to/fastqs \
  --assembly hg38 \
  --cpus 16
```

### 5. B-/T-lymphoid UMI run from FASTQs

```bash
nextflow run main.nf \
  -profile docker \
  --panel b_lymphoid \
  --reads_dir /path/to/fastqs \
  --run_id BLY_run_001 \
  --assembly hg38 \
  --cpus 16
```

Use `--panel t_lymphoid` for the sister T-lymphoid workflow.

### 6. Mixed-panel run from a sample assignment file

Pass a tab-separated file to `--panel` together with `--reads_dir`:

```bash
nextflow run main.nf \
  --panel /path/to/panels.tsv \
  --reads_dir /path/to/fastqs \
  --run_id mixed_run_001 \
  --cpus 16
```

If `--panel` is omitted, VarFlow searches the input directory and then its parents for a file ending in `_Beladungstabelle.txt`. The nearest directory with matches must contain exactly one such file; no match or multiple matches produce an error asking for an explicit `--panel`. The discovered table uses the same `Sample_ID`/`Panel` format and validation as an explicitly supplied table, and requires `--reads_dir`. For example:

```bash
nextflow run main.nf --reads_dir /path/to/fastqs --run_id mixed_run_001 --cpus 16
```

An explicit panel name or table path always takes precedence, including values set in Nextflow configuration. Invalid or empty explicit values do not trigger automatic discovery. The selected automatic path is logged at startup.

For example, `panels.tsv` can contain:

```tsv
Sample_ID	Panel
24-5352	B-Ly
24-5457	B-Ly
23-0510	EGP
23-0573	EGP
```

The header must contain `Sample_ID` and `Panel`, in either order; extra columns are allowed. Panel names are case-insensitive. `B-Ly` maps to `b_lymphoid`, `T-Ly` maps to `t_lymphoid`, and `FLT3-ITD` maps to `mrd_flt3`. `EGP` is the standard name for Einzel-Gen-Panel; VarFlow passes `reste_panel` to SNV calling, coverage QC, and annotation, and `EGP` to CNV analysis. The legacy name `reste_panel` is also accepted. These names and aliases work with a direct `--panel` argument too.

For loading tables, QC assignments, and variants-of-interest tables, VarFlow ignores case, whitespace, dashes, and underscores in column titles. It corrects a single missing, extra, or wrong character, or a pair of swapped adjacent characters, when the match is unambiguous. For example, ` sample-id ` and `Pnael` resolve to `Sample_ID` and `Panel`. Duplicate or ambiguous matches and missing required columns produce an error identifying the file.

VarFlow groups the listed samples by panel and creates a separate `reads_<panel>` input folder in the Nextflow work directory. Each group starts at `ngs_dna_align` and uses its own panel defaults throughout the workflow. Files are copied into the group folder using filesystem reflinks when available; source FASTQs remain untouched. Each group publishes into `<run_output>/<panel>/`, with a run ID of `<run_id>.<panel>`.

FASTQs are discovered recursively under `--reads_dir`. Their filenames must start with the exact sample ID followed by `_`, and use the aligner's paired naming convention, such as `24-5352_S1_L001_R1_001.fastq.gz` and `24-5352_S1_L001_R2_001.fastq.gz` (`.fq.gz` is also supported). All lanes are included. Unlisted samples are excluded. Missing samples or mates, ambiguous sample matches, duplicate filenames within a panel, unknown panels, and conflicting assignments stop the run before analysis. Repeated identical assignments are ignored.

Assignment-file mode requires FASTQ input; the other input entry points continue to accept a single panel name. If no run ID can be inferred, a mixed-panel run uses a default such as `panels_hg38_r123456`.

For coverage QC appendix reports, VarFlow also searches the input directory and then its parents for filenames containing `_MolID-AuftragID-PanelID`. It uses all matches from the nearest directory containing any. These files must be tab-separated, with `MolID`, `AuftragID`, and `PanelID` columns in any order. The legacy titles `MOLGEN Nr`, `Auftrag`, and `NGS Panel` are also accepted. VarFlow writes the assignments in that order to a temporary TSV for `panel_cov_qc` via `--panel_assignments`. Identical assignments across files are deduplicated, and conflicting assignments for the same MolID stop the QC task. Each panel group receives the same assignments. If no file is found, the option is omitted. This report metadata is separate from the `Sample_ID`/`Panel` table supplied to `--panel`.

VarFlow searches independently for files ending in `_VorbekannteVarianten.txt` using the same input-directory-to-parent order. Files from the nearest directory with matches are cleaned and combined in filename order into a temporary TSV for `panel-var-annotate` via `--voi`. Both SNV and indel annotation use these files, including each panel group in mixed runs. If none is found, `--voi` is omitted. This also works with BAM and VCF input directories.

To select a file directly, pass `--voi /path/to/variants_of_interest.tsv`. This file takes precedence over automatic discovery, regardless of its filename, and is staged for both SNV and indel annotation in every panel group. Relative paths resolve from the launch directory. A missing or invalid file stops the run.

The variants-of-interest TSV uses `MOLGEN_Nr`, `Gen`, `Transkript_ID`, `Chr`, `Pos`, `CDS-Position`, and `Protein-Position` in any order. The `Chr` and `Pos` columns are optional, and the `Protein-Position` value may be empty. `MOLGEN_Nr` identifies the sample in the VCF filename. Extra columns and surrounding whitespace in values are ignored. Files can use UTF-8 or UTF-16/UTF-32 with a BOM.

```tsv
MOLGEN_Nr	Gen	Transkript_ID	Chr	Pos	CDS-Position	Protein-Position
sample1	FLT3	NM_004119.3	13	28034116	c.1802_1803insTAGAGAATATGAATATGATCT	p.(Arg595_Leu601dup)
control	FLT3	NM_004119.3			wildtyp
sample2	FLT3	NM_004119.3			300 bp ITD (nur aus Datenblatt bekannt - keine Koordinaten)
```

VarFlow preserves all seven columns and all rows when merging, including wild-type entries and free-text descriptions. In `panel_var_annotate`, `wildtyp` (also `wildtype`, `wild-type`, or `WT`, case-insensitive) means no requested variant. Other descriptions without a `c.` coding change are retained as notes that cannot be matched automatically. For `c.` coding changes, `Transkript_ID` must contain an `NM_` accession; chromosome and position are metadata and do not determine allele matches. The annotator requires nonempty `MOLGEN_Nr`, `Gen`, and `CDS-Position` values; transcripts may be empty for wild-type and descriptive rows.

### 7. FLT3 MRD indel analysis from BAMs

```bash
nextflow run main.nf \
  --panel mrd_flt3 \
  --bams_dir /path/to/bams \
  --assembly hg38 \
  --cpus 4
```

## Parameters

### Required in normal use

- `--panel`: `wes`, `wes_panel`, `lymphom`, `myeloid`, `b_lymphoid`, `t_lymphoid`, `mrd`, `mrd_flt3` (alias `FLT3-ITD`), `EGP`, or a TSV file with `Sample_ID` and `Panel` columns. May be omitted to discover one `*_Beladungstabelle.txt` in the input directory or its parents.
- One input directory option: `--reads_dir`, `--bams_dir`, `--vcfs_dir`, or `--bam_vcf_dir`

### Frequently used

| Parameter | Description | Default |
| --- | --- | --- |
| `--run_id` | Explicit run identifier | Auto-resolved |
| `--assembly` | Reference genome | `hg38` |
| `--voi` | Variants-of-interest TSV for SNV and indel annotation; overrides automatic discovery | Auto-discovered |
| `--vep_cache` | Optional host VEP cache directory for SNV and indel annotation | Cache bundled in the annotation image |
| `--cpus` | CPUs per process | `4` |
| `--samplesheet` | Try to infer run ID from `SampleSheet.csv` in the input directory or its direct parent | `true` |

### Analysis thresholds

| Parameter | Meaning | Default |
| --- | --- | --- |
| `--mincov` | Minimum coverage threshold | Panel-dependent |
| `--lowcov` | Low coverage threshold for coverage QC | `100` for `wes` and `wes_panel`; unset for other panels unless provided |
| `--minvaf` | Minimum variant allele frequency threshold | Panel-dependent |
| `--minvad` | Minimum variant allele depth threshold | `10` for `wes`, `wes_panel`, and amplicon panels, `30` for `mrd`, `200` for `mrd_flt3` indel annotation |

### Optional behavior switches

| Parameter | Effect |
| --- | --- |
| `--skip_covqc` | Skip coverage QC |
| `--skip_cnv` | Skip CNV analysis |
| `--skip_indel` | Skip indel calling and indel annotation for amplicon panels and `mrd_flt3` |
| `--skip_dedup` | Force `--markdup none` in alignment for all panels, overriding panel defaults and `--dedup_mode` (default: `false`). UMI extraction remains independent. |
| `--dedup_mode` | Override alignment deduplication mode (`umi`, `simple`, or `none`); `--skip_dedup` takes precedence |
| `--skip_trim` | Pass through to alignment step |
| `--skip_primer_clip` | Pass `--skip_primer_clip` to `ngs_dna_align` to skip primer validation and clipping (default: `false`); applies to every panel group in a panel TSV run. For `mrd` only, also passes `--no_primer_clip` to `ngs_snv_call` |
| `--extract_umis` | Control UMI extraction for `b_lymphoid`, `t_lymphoid`, `EGP`, `mrd`, and `mrd_flt3` (default: `true`; use `--extract_umis false` to disable) |
| `--help` | Print workflow help |

For example, `--panel mrd --reads_dir FASTQ_folder --skip_dedup` skips deduplication while still extracting UMIs. This also applies to `b_lymphoid`, `t_lymphoid`, and `EGP`; the explicit `--extract_umis false` override remains available. In a panel TSV run, `--skip_dedup` applies to every panel group.

## Outputs

Each run creates a unique publish directory in the launch directory:

```text
varflow.<run_id>.<yyyy-MM-dd>/
```

If a directory with that name already exists, VarFlow appends an incrementing suffix such as `_1`.

Typical outputs include:

```text
varflow.<run_id>.<date>/
├── ngs_dna_align.<run_id>/
├── ngs_snv_call.<run_id>/
├── panel_cov_qc.<run_id>/
├── panel_cnv_analysis.<run_id>/
├── panel_var_annotate.<run_id>/
├── panel_indel_call.<run_id>/                  # amplicon panels and mrd_flt3
├── panel_var_annotate.indel.<run_id>/          # amplicon panels and mrd_flt3
└── varflow_log_file.<run_id>.txt
```

The exact set of folders depends on the selected panel, entry point, and skip flags.

For assignment-file runs, analysis folders are grouped under panel subdirectories:

```text
varflow.<run_id>.<date>/
├── b_lymphoid/
│   ├── ngs_dna_align.<run_id>.b_lymphoid/
│   └── ...
├── EGP/
│   ├── ngs_dna_align.<run_id>.EGP/
│   └── ...
└── varflow_log_file.<run_id>.txt
```

## Operational Notes

- `workDir` is configured as `$HOME/nf-work`
- Docker is enabled by default in `nextflow.config`
- Published outputs are copied, not symlinked
- After analysis completes, the pipeline writes `varflow_log_file.<run_id>.txt` with the VarFlow version, Nextflow version, run timestamp, run ID, launch command as recorded by Nextflow, and resolved panel names. It lists versions only for analysis modules that produced results in this run (including cached results on resume), plus the modules used for each panel. Skipped modules and modules excluded by the panel or input type are omitted; indel annotation is listed separately as `panel_var_annotate_indel`.

## Help and Cleanup

Show the built-in help:

```bash
nextflow run main.nf --help
```

Clean old Nextflow work data when appropriate:

```bash
nextflow clean -f
```

## Development

Run workflow routing checks with `python3 -m unittest discover -s tests -v`. These execute Nextflow with mock analysis commands to check sample isolation, panel-specific arguments, skip flags, and existing input entry points without Docker or reference data. Run the table/FASTQ validation checks with `groovy -cp lib tests/panel_assignments.groovy` (or use `groovy.ui.GroovyMain` from the installed Nextflow JAR).

Before opening a pull request:

1. Run the pipeline on a representative small dataset.
2. Verify the expected output directories for the chosen panel and input type.
3. Update [CHANGELOG.md](/mnt/d/GitHub/VarFlow/CHANGELOG.md) if behavior or module versions changed.

## License

MIT License. See [LICENSE](LICENSE).
