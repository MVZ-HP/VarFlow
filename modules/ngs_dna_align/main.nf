#!/usr/bin/env nextflow
nextflow.enable.dsl = 2

process ngs_dna_align {
  tag "${run_id}"
  container 'ghcr.io/mvz-hp/ngs_dna_align:1.0.2'
  containerOptions '--entrypoint ""'
  cpus params.cpus

  publishDir path: { publish_dir }, mode: 'copy', overwrite: true

  input:
    tuple path(reads_dir), val(panel), val(run_id), val(publish_dir)

  output:
    // Keep run_id in the path name for clarity
    tuple path("ngs_dna_align.${run_id}"), val(panel), val(run_id), val(publish_dir)

  script:
    // Set default params if not provided
    def dedup_mode
    def skip_primer_clip = params.skip_primer_clip.toString().toBoolean() ? '--skip_primer_clip' : ''
    def skip_trim = ''
    def extract_umis = ''
    def indel_friendly = ''
    def alignment_panel = panel.toLowerCase()
    def panel_option = alignment_panel in ['b_lymphoid', 't_lymphoid', 'mrd', 'egp'] ? "--panel ${alignment_panel}" : ''
    if (panel in ['wes', 'wes_panel']) {
      dedup_mode = params.dedup_mode ?: 'umi'
      skip_trim = params.skip_trim ?: ''
    } else if (panel in ['lymphom', 'myeloid']) {
      dedup_mode = params.dedup_mode ?: 'none'
      skip_trim = params.skip_trim ?: '--skip_trim'
      indel_friendly = '--indel_friendly'
    } else if (panel in ['b_lymphoid', 't_lymphoid', 'EGP']) {
      dedup_mode = params.dedup_mode ?: 'umi'
      extract_umis = (params.extract_umis == null || params.extract_umis.toString().toBoolean()) ? '--extract_umis' : ''
    } else if (panel in ['mrd', 'mrd_flt3']) {
      dedup_mode = params.dedup_mode ?: 'umi'
      // MRD libraries use UMIs and indel-friendly alignment by default.
      // An explicit `--extract_umis false` still allows UMI extraction to be disabled.
      extract_umis = (params.extract_umis == null || params.extract_umis.toString().toBoolean()) ? '--extract_umis' : ''
      indel_friendly = '--indel_friendly'
    }
    // Apply the override after panel defaults without changing UMI extraction.
    if (params.skip_dedup.toString().toBoolean()) {
      dedup_mode = 'none'
    }
    """
    python3 /app/scripts/ngs_dna_align.py \
      -f ${reads_dir} \
      -a ${params.assembly} \
      --markdup ${dedup_mode} \
      ${panel_option} \
      -r ${run_id} \
      -c ${task.cpus} \
      ${skip_trim} \
      ${skip_primer_clip} \
      ${extract_umis} \
      ${indel_friendly} \
      --no_date \
      -o \$PWD

    # The Nextflow task script is owned by the user that publishes this report.
    report="ngs_dna_align.${run_id}/performance.json"
    if [[ -f "\$report" && ! -O "\$0" ]]; then
      chown --reference="\$0" -- "\$report"
    fi
    """
}
