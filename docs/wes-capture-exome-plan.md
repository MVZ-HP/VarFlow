Plan for full captured-exome tumor/normal analysis in VarFlow

This is the second release phase after the [matched tumor/normal WES plan](wes-tumor-normal-plan.md), added following the user's request on 2026-09-22. The first phase establishes paired analysis on the existing in-silico panel; this phase extends the analysis to the actual capture design. All new interfaces below are proposals, not implemented parameters.

The principal design change is to separate the assay's capture regions, variant-calling regions, CNV bins, and reporting selections. Full captured-exome results should be retained once, with the existing in-silico panel available as a reporting selection over those results. Alignment can be reused when the reference, sample identity, and preprocessing are compatible; a wider downstream target set alone does not require realignment.

Initial release scope: paired somatic SNVs/small indels, coverage/callability, and CNV analysis for one validated capture-kit/version/reference combination. Preserve the first phase's pairing, identity, normal-evidence, and provenance requirements. Full captured-exome means the assay's intended targets, including any captured noncoding regions; it does not imply coverage of every annotated exon or the whole genome. Germline reporting, structural-variant analysis, TMB/MSI/signature analysis, and allele-specific CNV/LOH remain separately validated extensions.

**Changes to prepare during phase one**

- Carry `Capture_ID`, reference identity, and analysis scope in the sample/resource contracts now, even when phase one uses legacy panel defaults. For historical inputs with unknown capture provenance, record that limitation; do not fabricate a kit identity.
- Keep computational targets separate from report-panel membership and transcript selection. Resource checksums must travel with results.
- Preserve immutable paired candidate VCFs and both samples' measurements before report filtering. Give each allele a stable normalized genomic identity and keep transcript annotations separately.
- Separate annotation/enrichment from report rendering so a reporting-panel change does not invalidate alignment or calling. Keep expensive data preparation reusable.
- Expose exact BAM/VCF inputs and resource manifests in Python module interfaces. Retain batch compatibility, while allowing VarFlow to schedule per-pair work later.

**Proposed selection and capture resources**

Add `wes_exome` as a named panel/workflow selector alongside `wes_panel`. This preserves VarFlow's existing convention that `--panel` selects the workflow. Both belong to the same WES/hybrid-capture family internally; derive analysis scope from the selector rather than copying unrelated amplicon defaults. The first `wes_exome` release requires explicit pairs and a capture profile. Existing `wes_panel` behavior remains available.

```bash
# Proposed interface after implementation
nextflow run main.nf -profile docker \
  --panel wes_exome \
  --reads_dir /data/wes_fastqs \
  --pairs /data/pairs.tsv \
  --capture_profile /refs/capture/kit_v1.hg38.yaml \
  --report_panel /refs/reports/WES_in_silico_Panel_2025.tbl \
  --assembly hg38 \
  --run_id WES_exome_001
```

`--report_panel` is optional: a full-scope result and review summary must exist without it. With it, also generate the familiar selected-panel view; its gene/transcript restrictions must not restrict calling or the retained exome dataset. Continue using `--bam_manifest` with BAM entry, as proposed in phase one. Imported paired VCF routes remain a separate addition.

A versioned capture profile should identify the kit/version, exact reference bundle and checksum, coordinate convention, vendor source/release, and the following resources. File paths resolve relative to the profile, and every referenced file must be staged explicitly into the containers and included in caching/provenance.

| Resource | Purpose and required distinction |
| --- | --- |
| Original vendor target BED | Preserved source for the intended assay targets; never overwrite it during normalization. |
| Bait/design BED, when distinct | Probe/bait footprint for enrichment metrics and CNV bin design. Record when the vendor supplies only a single applicable design file. |
| Canonical capture targets | Sorted, validated genomic intervals, with a merged union for unique-base denominators and a separate mapping back to vendor features. |
| Calling intervals | Capture-derived regions with an explicit padding/exclusion policy and stable region IDs; preserve membership in original targets versus flanks. |
| CNV targets, antitargets, access regions | Versioned bins derived from the actual capture design and compatible reference; independent from report genes. |
| Gene/transcript annotation | Build-compatible, versioned annotations used to interpret calls and map coverage/CNVs. |
| Normal/reference resources | A compatible CNV reference and, where used, somatic artifact/PoN resources with declared capture, technology, build, and scope. |
| Annotation-resource manifest | Database releases, assembly, gene/transcript/genomic coverage, supported variant types, checksums, and processing policy. |

Validate nonempty intervals, zero-based half-open BED coordinates, contig names and lengths, sorting, duplicates/overlaps, exclusions, and consistency with the actual FASTA. Do not equate an assembly label with exact reference compatibility or silently lift over vendor files. Support additional kits/builds by publishing and validating additional profiles.

For the first full-capture release, require matching capture profiles for a pair and one profile per WES group. Reject unvalidated mixed-kit pairs explicitly. Extend mixed-panel tables to accept `wes_exome` for both pair members. Future multi-kit WES runs must group by capture identity as well as panel, carry `Capture_ID` per sample, and keep reference construction separate. Future cross-kit pairing needs explicit common-target/callability rules and its own CNV validation.

**Python module changes**

1. **Calling and interval preparation.** Reuse paired VarDict from phase one. The existing [SNV script](../../ngs_snv_call/scripts/ngs_snv_call.py) already accepts `--bed`, but VarFlow does not expose a capture-resource contract. Normalize external BED3/4/6/8 designs into explicit BED4 calling intervals with stable labels and pass `-z 1` for the canonical zero-based input. Verify exact first/last target bases: the [bundled region parser](../../ngs_snv_call/VarDictJava/src/main/java/com/astrazeneca/vardict/RegionBuilder.java) does not reliably infer zero-based coordinates when columns are supplied explicitly. Handle any correction to legacy panel coordinates as a tested, documented change.

   Never pass a vendor's arbitrary eight-column file directly to paired VarDict: that format can select amplicon mode, which uses only the first BAM list. See the [official VarDict interval-format documentation](https://github.com/AstraZeneca-NGS/VarDictJava/blob/master/Readme.md#bed-file--regions). A region label is not a gene annotation; retain the interval-to-feature mapping separately.

   Produce paired calls across the defined calling territory, including loci with weak normal coverage, and label their evidence. Do not restrict discovery to the jointly callable intersection, which would erase candidates needing review. Retain original caller filters/status, normalized alleles, and scope labels; determine capture membership using a tested allele-overlap rule that handles deletions and normalized indels, not only VCF POS.

2. **Annotation and report separation.** Replace the curated transcript/exon retention gate in [VCF parsing](../../panel_var_annotate/src/panel_var_annotate/vcf/parsing.py) with full-scope retention plus reporting selections. The existing extra-panel output only rescues annotations from genes already on the panel; it is not a full-exome export. Keep all emitted candidate alleles in a normalized, indexed annotated VCF and a structured variant/transcript dataset before optional report hard filters. Retain noncoding, synonymous, unannotated, and filtered candidates with their status. Caller thresholds still define discovery sensitivity; this is not an all-sites/gVCF product.

   Use a versioned transcript-prioritization policy for review, with documented fallback where MANE/curated transcripts are unavailable, while preserving alternative consequences in the complete output. VEP supports marking a preferred consequence without discarding the others; see [VEP selection options](https://www.ensembl.org/info/docs/tools/vep/script/vep_options.html#opt_flag_pick). Keep paired FORMAT data and classification unchanged through annotation. The selected-panel report remains a derivative, and genes outside or only partly within the capture design must be labeled accordingly.

   This also requires database preparation work. The [database update SOP](../../panel_var_annotate/database_update/DATABASE_UPDATE_SOP.md) and updater scripts deliberately restrict several ClinVar/COSMIC and prediction resources to panel genes/transcripts. Build exome-capable snapshots or indexed source datasets; adapting only the VCF parser leaves off-panel annotations incomplete. Distinguish an out-of-scope/unavailable resource from a covered locus without a matching annotation. Internal curated databases remain supplemental evidence, with explicit coverage, rather than a completeness requirement for every exome gene.

   Replace whole-file pandas/dictionary loads and run-wide VCF concatenation with bounded parsing and indexed queries. Cache local enrichment by normalized allele and resource version. Keep lightweight annotations/filter provenance for the complete dataset, and apply expensive display/interpretation transformations to the review selection. Produce a bounded or paginated review report plus complete compressed machine-readable exports; avoid embedding every candidate and transcript in one HTML/PDF/JSON report. A chosen data partition must not change recurrence filtering: aggregate patient-aware recurrence consistently across the full compatible cohort before final classification.

3. **Capture-wide coverage and callability.** Add a capture-BED mode to [panel_cov_qc.py](../../panel_cov_qc/scripts/panel_cov_qc.py). Its current targets come from panel genes and GTF CDS entries, and coverage launches a subprocess for each exon. Compute depth in one bounded traversal per BAM or a controlled set of genomic partitions, then reuse those measurements for capture, gene/transcript, and selected-panel summaries. Preserve read/base-quality, duplicate, overlap, and UMI policies explicitly and propagate tool failures.

   Calculate capture-wide fractions over the merged union of unique intended bases, including zero-depth positions. Summing all transcript/exon lengths can count overlapping bases repeatedly. Report intended bases, excluded bases/reasons, evaluated bases, tumor-callable bases, normal-callable bases, and their intersection. Distinguish captured-but-uncovered bases from bases outside the assay. Report unpadded capture coverage, padded calling coverage, and panel-report coverage separately. Build per-gene/transcript views without changing the primary denominator. Coverage thresholds are assay- and role-specific validation settings; do not apply the existing tumor-panel 200x criterion to every normal or infer a detection limit from 1% VAF.

4. **Full-capture CNV computation and reporting.** Build new compatible target/antitarget bins and reference profiles from the actual design. In the current [CNV script](../../panel_cnv_analysis/scripts/panel_cnv_analysis.py), existing-reference mode takes computational bins from the `.cnn`; supplying a larger reporting BED does not enlarge those bins. Existing WES references therefore cannot be presumed exome-wide. Use explicit hybrid-capture mode and retain phase one's matched/pooled-reference distinction. Freeze bin definitions and reuse coverage for shared normals instead of rebuilding it for every pair.

   Keep complete `.cnr` and `.cns` outputs, bin quality metrics, and segment evidence as primary artifacts. Replace the six-column panel/amplicon report mapping with a separate annotation layer for capture bins, partially captured genes, and genome-wide segments supported by the available bins. Generate panel reports afterward, without recomputing segmentation. CNVkit's [target/reference documentation](https://cnvkit.readthedocs.io/en/stable/pipeline.html#target) describes capture-specific target preparation and references.

   Revalidate the current per-gene t-test/threshold reporting policy when expanding to thousands of genes; do not equate unadjusted panel-era p-values with exome-wide significance. Prefer a validated segment/evidence reporting policy and document any multiple-testing treatment. The local [CNV runner](../../panel_cnv_analysis/scripts/cnvkit_roi.py) also broadens GC filtering to 0–100%; compare that policy with the pinned tool defaults on the full capture before adopting it. Preserve relative-ratio versus absolute-copy-number distinctions and the phase-one sex/purity/ploidy rules.

5. **Resource scheduling and scale.** Establish a complete unsharded per-pair result and measure wall time, peak RAM, temporary/published storage, and I/O. The paired converter and current Python realignment merger retain records in memory; whole-file annotation loads compound this. Make JVM heap, process memory, pair concurrency, and tool threads consistent with the Nextflow allocation. Avoid duplicating entire BAMs or copying the same normal per pair when staged indexed paths suffice.

   If measured scale requires scatter/gather, start with chromosome or intact-interval groups. Use bounded context and nonoverlapping ownership if splitting regions; normalize/gather deterministically in reference order and test left-shifted and boundary-spanning indels. Reconcile duplicate/conflicting evidence explicitly, with both realignment passes using the same partition plan. A failed or missing partition must block successful publication; successful empty partitions must remain valid. Benchmark sharded versus unsharded outputs before adopting the optimization. Retain the two-pass calling policy until validation justifies changing it.

6. **VarFlow orchestration.** Add `wes_exome` to panel validation/help and the WES family dispatch in alignment, calling, QC, CNV, and annotation wrappers. Keep it out of the amplicon/Pindel branch. Stage capture profiles and all their actual resources as file inputs. Give analysis results explicit capture/scope metadata and separate output names so panel and full-capture results cannot overwrite each other. Preserve pair QC gates and use indexed result manifests instead of recursive file discovery.

   Start with the phase-one batch-compatible Python entrypoints; schedule exact pair inputs as independent Nextflow tasks where needed for throughput/resume. Add interval tasks only after the benchmark supports them. Cache sample alignment independently from capture/report selection, capture resources independently from pairs, and report generation independently from calling. Database or report-profile updates must invalidate the appropriate downstream outputs, without forcing unnecessary alignment or calling.

**Retained outputs and review views**

```mermaid
flowchart LR
    B[Validated tumor and normal BAMs] --> C[Calls across capture-derived regions]
    B --> Q[Capture coverage and pair callability]
    B --> N[Capture-specific CNV bins and segments]
    C --> A[Complete paired annotated candidates]
    Q --> A
    A --> S[Somatic candidate selection]
    A --> P[Optional in-silico panel report]
    S --> R[Full-exome review summary]
    N --> R
    N --> P
```

Publish the resolved capture profile/checksums, full paired candidate and annotated VCFs with indexes, somatic candidate VCF, structured allele/transcript records with filter reasons, tumor/normal and joint-callability interval outputs, full CNV bins/segments, and a concise review summary. An optional panel report is additional output. Include explicit success/failure/inconclusive statuses and database coverage metadata. Keep report selection, somatic classification, and biological evidence as separate fields.

**Delivery and acceptance**

| Increment | Deliverable | Required evidence |
| --- | --- | --- |
| A | Capture-profile schema, normalization, and one kit/build bundle. | Reject invalid/missing resources; BED3/4/6/8 conversion, coordinate-edge, duplicate/overlap, and reference-compatibility fixtures pass. |
| B | Full-capture paired calling and retained annotation. | Known variants outside every existing panel survive calling and structured annotation; resource lookups work outside the legacy genes; multiallelic/noncoding/unknown-transcript cases retain evidence. |
| C | Capture-wide coverage and full CNV resources. | Unique-base denominators include zero coverage; partial capture and weak normal evidence are explicit; reference/bin mismatches fail; gains/losses outside the legacy panel are recovered in a suitable validated fixture. |
| D | Independent review/panel reports and resource scaling. | Changing only the report selection leaves underlying calls, full annotation, capture coverage, and CNV segmentation unchanged; peak memory/runtime/storage fit agreed infrastructure budgets. |
| E | Biological validation and release. | Truth-set benchmarking over applicable capture/confidence regions, representative local pairs, normal-depth and tumor-VAF strata, and phase-one/tumor-only regressions meet predefined criteria. |

Test full target and partition boundaries, indels spanning target edges, empty calls/partitions, failed-partition restart, reused normals, two realignment modes, and wrong/missing capture identity. Verify sharded/unsharded equivalence if partitioning is introduced. For comparisons with the legacy panel run, inspect and explain differences due to interval context, coordinate fixes, reference bins, or resource changes rather than demanding identical results from different analysis settings.

Benchmark sensitivity/precision in predefined target/benchmark confidence territory and report the loss of jointly callable territory separately; do not hide low-coverage failures by reducing the denominator without accounting for them. Include known off-panel variants, capture-wide CNV controls, and the previously identified shared-germline/low-normal-coverage scenarios. Set throughput/memory/report-size budgets from the first representative full pair before choosing fixed concurrency or time estimates.

The remaining external inputs are the first capture kit/version, its vendor target/bait files and reference build, representative paired data and expected normal material, available compatible normal/reference resources, and the preferred default review selection. Planning can proceed with the contracts above; kit-specific resources and analytical thresholds require those inputs before validation.

Planning validation: inspected current Python implementations, database-update instructions, and official VarDict/VEP/CNVkit documentation. No analysis code, resources, or container versions were changed and no biological pipeline run was performed.
