Plan for matched tumor/normal WES analysis in VarFlow

Prepared 2026-09-22 from the current VarFlow working tree and the adjacent container source repositories. This is an implementation proposal; the proposed parameters and behavior are not implemented. Existing uncommitted work was inspected and left intact. Local source version strings do not prove the contents of the currently pinned Docker images.

The recommended first release extends the existing VarDict and CNVkit modules, with explicit pairing metadata passed through VarFlow. Alignment and sample QC remain sample based; variant calling, classification, CNV comparison, and reports become aware of the pair.

Phase-one scope: paired SNVs, small indels, CNVs, and pair QC from FASTQ or BAM input; retain the current WES in-silico panel and all existing tumor-only behavior. The user confirmed full captured-exome analysis as the next step; its interfaces, module changes, and validation are specified in the [phase-two capture-exome plan](wes-capture-exome-plan.md). Normal specimen type remains an input to establish. Imported paired VCFs, germline diagnostic reporting, allele-specific CNV/LOH, and a replacement somatic caller remain separate extensions.

Prepare phase two during this work by carrying capture identity and resource checksums in sample metadata, separating computational targets from report selection, retaining paired candidate evidence before report filtering, and separating reusable annotation from report rendering. Phase two proposes `wes_exome` as a distinct workflow selector while keeping `wes_panel` available.

**Current implementation and consequences**

| Component | Observed behavior | Required change |
| --- | --- | --- |
| VarFlow orchestration | [main.nf](../main.nf) passes whole panel/run directories through `(directory, panel, run_id, publish_dir)` tuples. | Add a pairing contract; adding normals to the input directory alone currently runs them as independent samples. |
| Panel assignments | [PanelAssignments.groovy](../lib/PanelAssignments.groovy) retains only `Sample_ID` and `Panel`. | Parse pairing separately; additional columns in the existing TSV currently do not reach modules. |
| Alignment | [ngs_dna_align.py](../../ngs_dna_align/scripts/ngs_dna_align.py) lacks explicit BWA read groups, handles FASTQ pairs individually, and derives names from filenames. | Explicit sample identity, robust mate/lane grouping, and a final BAM manifest. |
| Small variants | [ngs_snv_call.py](../../ngs_snv_call/scripts/ngs_snv_call.py) calls each BAM independently with VarDict and `var2vcf_valid.pl`. WES normally uses two realignment modes. | Use paired VarDict calls and `var2vcf_paired.pl`, with both samples' evidence preserved. |
| Annotation | [VCF parsing](../../panel_var_annotate/src/panel_var_annotate/vcf/parsing.py) and [discovery](../../panel_var_annotate/src/panel_var_annotate/vcf/discovery.py) assume ten VCF columns. [VAF filtering](../../panel_var_annotate/src/panel_var_annotate/vcf/filtering.py) currently accepts a record if any sample passes. | Read samples by VCF header name; apply tumor thresholds only to the tumor and evaluate the normal separately. |
| CNV | [panel_cnv_analysis.py](../../panel_cnv_analysis/scripts/panel_cnv_analysis.py) accepts `--bam_nor`, pools directory contents, and can fall back to the panel reference when normal-mode arguments are incomplete. | Explicit per-pair selection and reference strategy; reject incomplete/conflicting requests. |
| Coverage QC | [panel_cov_qc.py](../../panel_cov_qc/scripts/panel_cov_qc.py) has one coverage policy and shortens patient IDs at underscores for outputs. | Distinct sample/role identifiers, separate normal thresholds, and pair summaries without filename collisions. |

The current hg38 calling and CNV BEDs each contain 1,846 intervals totaling 515,055 bp before merging overlaps. QC and annotation also select `WES_in_silico_Panel_2025.tbl`. Paired support therefore initially applies to that selected panel within WES data. Expanding to the captured exome requires separate capture-target, calling-target, CNV-bin, and reporting-region definitions; changing pairing alone will not expand the analyzed regions.

**Input and identity contract**

Add a proposed optional `--pairs pairs.tsv`, independent of `--panel` and the Illumina SampleSheet used for run-ID inference:

```tsv
Pair_ID	Tumor_ID	Normal_ID
case01	case01_T	case01_N
case02_dx	case02_dx_T	case02_N
case02_relapse	case02_relapse_T	case02_N
```

IDs are exact specimen identifiers, not inferred patient prefixes. Optional `Patient_ID` and `Normal_Source` columns carry provenance; capture/library metadata belong in the resolved sample manifest. Record unknown specimen provenance explicitly rather than inventing it. A normal can serve several tumors from the same patient; process that sample once and reference it from each pair.

Without `--pairs`, retain the existing routes and defaults. With it, require complete pairing for the WES group in the first release. Reject unaccounted-for WES samples rather than silently assigning them tumor-only status. Other panel groups can continue normally. In mixed-panel FASTQ runs, both members must be explicitly assigned to `wes_panel` in the existing panel table; do not silently add excluded normals.

Validate unique pair IDs, nonempty distinct member IDs, one normal per tumor, consistent specimen roles, compatible patient metadata, valid output-safe IDs, and complete file resolution. Reject duplicate/conflicting rows, missing members, duplicate BAM resolution, and cross-panel pairings. Fingerprinting cannot prove which specimen is the tumor: declared roles still require specimen metadata.

Produce a versioned `samples.resolved.tsv` with `Sample_ID`, final BAM/index paths, actual BAM `SM`, assembly/reference identity, target/capture identity, and available library metadata. Produce a versioned `pairs.resolved.tsv` joining each pair to those records. Keep paths relative to the staged input root where possible. A manifest containing host paths does not itself mount those files: VarFlow must also stage every referenced BAM, index, and resource.

For external BAMs, add a proposed `--bam_manifest` with `Sample_ID`, `BAM`, and optional `BAI` and expected `SM` columns; resolve relative paths against `--bams_dir` and normalize them during staging. Validate read groups against the mapping when present. For legacy BAMs without read groups, require explicit mapping and record that limitation; do not guess from the first underscore or rewrite source BAMs. Create missing indexes in a task-owned staging area instead of writing into source directories.

Paired v1 supports `--reads_dir` and `--bams_dir`. Reject `--pairs` with `--vcfs_dir` or `--bam_vcf_dir` with a specific explanation: these routes bypass calling today. Later, support imported paired VCFs using explicit pair/VCF/sample mappings and verified caller/reference provenance. Preserve the existing tumor-only entry points.

Example of the proposed interface, after implementation:

```bash
nextflow run main.nf -profile docker \
  --panel wes_panel \
  --reads_dir /data/wes_fastqs \
  --pairs /data/pairs.tsv \
  --assembly hg38 \
  --run_id WES_paired_001
```

**Module work**

1. **`ngs_dna_align`: establish specimen identity.** Resolve R1/R2 by sample, library, and lane rather than independently sorting and zipping filenames. Preserve complete IDs, add read groups with explicit `SM` and unique `ID`, and emit the final BAM manifest. Merge lanes from the same library before duplicate processing so duplicates spanning lanes are handled consistently; preserve library boundaries for different libraries. Tumor and normal remain separate samples throughout. Keep the existing WES UMI policy for compatibility, but validate the actual libraries' UMI availability and compatible preprocessing instead of assuming every normal has the same library construction.

2. **`ngs_snv_call`: add a paired WES execution path.** Keep the single-sample path. In paired mode, resolve exact final BAMs from the manifests and iterate pairs, never every BAM in the directory. The bundled VarDictJava already supports paired calling and includes the paired converter. Use the equivalent of `VarDict --fisher -N T -b 'T.bam|N.bam' ...` followed by `var2vcf_paired.pl -A -N 'T|N' ...`. With `--fisher`, do not also run `testsomatic.R`. Execute argument lists with checked subprocess return codes and separate stdout/stderr files so the literal `|` is passed correctly. This follows the [official paired calling and Fisher-mode documentation](https://github.com/AstraZeneca-NGS/VarDictJava/blob/master/Readme.md).

   Pass AF and supporting-read thresholds explicitly to both caller and converter. The local WES caller uses AF `0.01`, while converter defaults can differ; document fraction units for the caller versus percentage units for annotation. Preserve existing tumor report defaults initially (`mincov=200`, `minvaf=1.0%`, `minvad=10`), but validate paired classification and normal thresholds independently.

   Retain a full two-sample candidate VCF, including `STATUS`, statistics, original FILTER terms, and tumor/normal FORMAT fields. Derive a somatic candidate subset using a documented, tested status/filter/callability policy. Converter `-M` increases stringency; it is not a somatic-only output switch. Do not infer somatic status through simple subtraction of two independent VCFs.

   Audit the existing FILTER rewriting before reuse: it removes some caller filters. Initially retain the two WES realignment passes, run both in paired mode, verify matching sample headers, and retain each pass's evidence. When records disagree in status, preserve that disagreement in provenance. Keep separate logs for `-k 0` and `-k 1`; current filenames overwrite earlier logs. A paired-only `-k 1` simplification should require benchmark evidence.

3. **`panel_var_annotate`: support paired records end to end.** Replace fixed ten-column parsing with header-driven sample selection throughout discovery, VAF prefiltering, VEP input/output handling, variant parsing, and reporting. Require the manifest's tumor and normal names to match exactly once in the header; reordered columns must yield identical results. Preserve both genotype columns through VEP. Split/normalize multiallelic records with allele-aware FORMAT handling rather than silently dropping them.

   Apply tumor depth, alternate-read count, VAF, and mapping-quality thresholds to the tumor. Read VarDict paired MQ from the tumor FORMAT field, with an explicit supported fallback; unavailable MQ stays missing. Extract normal depth, alternate depth, VAF, genotype, and callability independently. Keep original caller classification distinct from the final report category. Missing or insufficient normal coverage means inconclusive somatic classification, not evidence of absence. Variants detected in the normal require classification/review; they must not be deleted merely because normal ALT support is nonzero.

   Audit the existing generic FILTER allowlist, PoN filtering, recurrence filtering, variant-database enrichment, and variants-of-interest restoration for paired semantics. A restored variant must retain its original filters and paired classification. Normal samples must not enter the tumor recurrence denominator; multiple tumors sharing a normal/patient are not independent evidence of a run artifact. Preserve current report conventions while adding explicit pair/sample identifiers, normal measurements, caller status, final category, and QC reasons to TSV, HTML/PDF, and versioned JSON outputs. A candidate germline category is not a separate germline diagnostic analysis.

4. **`panel_cnv_analysis`: make reference selection explicit.** Add manifest-driven tumor selection and a proposed `--cnv_reference_mode matched|pooled`. The matched branch must use only that pair's normal and isolate its intermediate/output files; the pooled branch uses an explicitly selected compatible reference. Never pass all tumors and normals together as tumor input or construct a pooled reference implicitly from every normal found. Resolve target/genome resources before choosing the branch, and reject incompatible or incomplete argument combinations. Map the wrapper's `hybrid_capture` value explicitly to CNVkit's `hybrid` method.

   Implement both paths and compare them before selecting the production default for paired runs. CNVkit recommends compatible pooled normals even when matched samples exist, so a single matched reference should not be presumed superior. Record strategy, reference checksum, normal identity where applicable, coverage noise, sex-chromosome policy, and any purity/ploidy assumptions. Reports must distinguish relative copy ratios from validated absolute somatic copy-number claims. See [CNVkit reference construction guidance](https://cnvkit.readthedocs.io/en/stable/pipeline.html#reference).

   Preserve the existing six-column reporting BED contract and gene/exon mapping when separating reporting intervals from capture bins. Keep somatic SNV filtering independent from the CNV reference choice. Allele-specific CNV/LOH can be added later using normal heterozygous SNPs and tumor allele fractions; a somatic-only VCF is insufficient for that extension.

5. **`panel_cov_qc` and pair QC: evaluate both members.** Preserve per-sample coverage outputs with exact sample IDs and explicit roles; aggregate pairs separately to avoid a reused normal overwriting reports. Expose separate tumor and normal coverage settings. Summarize callable target bases for each sample and their intersection, low-coverage regions, and the normal evidence at candidate tumor loci. Select normal thresholds using the assay's validation data, rather than copying the tumor's 200x cutoff automatically. Propagate worker failures as nonzero exits: the current QC script logs worker exceptions and continues, which could hide a failed normal analysis.

   Add a required `wes_pair_qc` process after BAM preparation, backed by a new Python entrypoint in the QC container, to check reference compatibility and genetic concordance. Emit pair validation results consumed by the calling/CNV branch. Picard CrosscheckFingerprints is a candidate dependency because it provides tumor-aware identity scores; configure expected pairs explicitly despite distinct specimen names and use build-compatible fingerprint sites. Mismatches and inconclusive identity checks block authoritative paired outputs by default; retain diagnostic outputs with their failed/inconclusive status. Insufficient informative sites must never count as a pass. Fingerprinting tests donor identity, not tumor/normal role or contamination. See the [official CrosscheckFingerprints documentation](https://gatk.broadinstitute.org/hc/en-us/articles/30332013917211-CrosscheckFingerprints-Picard).

   Preserve normal-source metadata in QC and reports. Before release, select and validate a separate contamination assessment suitable for the expected material; neither matching fingerprints nor a small normal VAF alone is a contamination estimate. Do not silently relax somatic filters for remission or other potentially affected normals. Pair identity validation remains required even if optional coverage reporting is skipped.

6. **VarFlow wrappers and provenance: connect the released module interfaces.** Add configuration/help and a dedicated pairing validator, for example `lib/WesPairs.groovy`. Keep panel-level alignment and the existing four-field result tuples where practical. Attach resolved manifests as Nextflow `path` inputs only to processes that consume them; use an explicit empty optional input for unrelated panels. Stage reference resources and BAM/index files as paths too. Pair-only edits should invalidate paired consumers while allowing unchanged alignment to resume.

   Pass paired arguments to SNV, annotation, CNV, and QC wrappers; gate successful paired outputs on pair QC. Current wrappers publish independently, so distinguish published diagnostic/intermediate files from an explicit successful pair result. Retain each module's current output root and place pair-specific outputs beneath it, with a result manifest identifying the authoritative VCF for annotation. Do not recursively rediscover archived realignment VCFs as additional samples. Keep WES outside the amplicon/Pindel indel branch: VarDict already produces small indels. Record mode, manifests, parameters, sample mapping, actual executed module versions/image digests, and reference/target checksums. Update the current hard-coded version log when releasing the new containers.

**Delivery order and validation gates**

| Stage | Deliverable | Completion evidence |
| --- | --- | --- |
| 1 | Freeze source/image baseline; agree manifest schema, analysis scope, and representative datasets. | Record current dirty-tree changes separately from published images; define normal source, target resources, threshold units, and benchmark acceptance criteria. |
| 2 | Sample identity/lane handling, resolved BAM manifests, and paired caller. | Tiny real BAM fixtures produce a correct two-sample VCF with exact IDs and preserved evidence; shared normals are aligned once. |
| 3 | Paired annotation and reports. | Tests prove that only tumor metrics drive tumor thresholds, including reversed sample-column order and low/absent normal coverage. |
| 4 | Pair QC and explicit CNV strategies; work can proceed alongside stages 2–3 once contracts are fixed. | Swapped donor controls fail; inconclusive QC stays inconclusive; matched and pooled CNV references are isolated and their outputs identifiable. |
| 5 | New container releases and VarFlow integration. | Container smoke tests plus existing and new workflow routing tests; staged metadata, filenames, skip flags, and resume behavior are verified. |
| 6 | Assay validation and release documentation. | Matched benchmark results, representative local pairs, tumor-only regressions, and an explicit choice of CNV reference default and paired filtering settings. |

Module fixtures should cover tumor-specific SNVs/indels, shared germline variants, normal-only variants, low tumor VAF, low/zero normal depth, low-level normal ALT evidence, multiallelic sites, missing FORMAT values, empty VCFs, mismatched assemblies, and conflicting realignment classifications. Include names with underscores, multiple lanes/libraries, missing mates, missing indexes on read-only inputs, reused normals, and header-role mismatches. Verify every output format, not just VCF generation.

Extend `tests/test_workflow.py`, `tests/mock_analysis.py`, and the Groovy input-validation tests for paired WES alone and within mixed-panel runs. Exercise unsupported paired entry points, extra/unmapped WES samples, manifest edits under `-resume`, `--skip_cnv`, `--skip_covqc`, and unchanged tumor-only WES/other panels. Mock routing tests do not establish biological correctness; add real container-level fixtures and dataset runs.

For biological validation, use a matched truth dataset such as SEQC2 HCC1395/HCC1395BL and representative local assay samples. Restrict comparisons to the intersection of applicable targets, benchmark confidence regions, and the evaluated callable regions, while reporting lost callable territory separately. Measure SNV and indel precision/recall by VAF/depth, germline leakage, false somatic calls caused by weak normal coverage, CNV concordance/noise, runtime, and memory. The [SEQC2 reference study](https://pmc.ncbi.nlm.nih.gov/articles/PMC8532138/) describes the paired material and associated datasets; it does not substitute for validation on this assay and specimen types.

Before phase-one implementation is considered complete, resolve the normal specimen policy and QC thresholds and choose the paired CNV production default from the comparison. Its initial reporting scope remains the current in-silico panel; the confirmed full captured-exome extension follows in phase two. Do not claim a detection limit from the existing 1% report threshold alone.

Planning validation performed: inspected current workflow, wrappers, adjacent Python/container sources, local target BED dimensions, and official caller/CNV/QC documentation. No analysis code was changed, Docker images built, tests executed, or biological datasets analyzed for this planning task.
