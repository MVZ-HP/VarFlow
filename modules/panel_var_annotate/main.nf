#!/usr/bin/env nextflow
nextflow.enable.dsl = 2

process panel_var_annotate {
  tag "${run_id}"
  container 'ghcr.io/mvz-hp/panel_var_annotate:1.0.10'
  containerOptions "--entrypoint \"\" --volume ${params.vep_cache}:/vep"
  cpus params.cpus

  publishDir { publish_dir }, mode: 'copy', overwrite: true

  input:
    tuple path(snv_dir), path(voi_files), val(panel), val(run_id), val(publish_dir)

  output:
    // Keep run_id in the path name for clarity
    tuple path("panel_var_annotate.${run_id}"), val(panel), val(run_id), val(publish_dir)

  script:
    // Set default params if not provided
    def mincov
    def minvaf
    def minvad
    if (panel in ['wes', 'wes_panel']) {
      mincov = params.mincov ?: 200
      minvaf = params.minvaf ?: 1.0
      minvad = params.minvad ?: 10
    } else if (panel in ['lymphom', 'myeloid', 'b_lymphoid', 't_lymphoid', 'EGP']) {
      mincov = params.mincov ?: 400
      minvaf = params.minvaf ?: 1.5
      minvad = params.minvad ?: 10
    } else if (panel == 'mrd') {
      mincov = params.mincov ?: 6000
      minvaf = params.minvaf ?: 0.2
      minvad = params.minvad ?: 30
    }
    def filter_exclude = panel == 'mrd' ? '--filter_exclude weak_evidence' : ''
    def af_th_hard = panel == 'mrd' ? '--af_th_hard 0.2' : ''

    def voi = voi_files instanceof Collection ? voi_files : [voi_files]
    def shellQuote = { value -> "'" + value.toString().replace("'", "'\\''") + "'" }
    def voi_arg = ''
    def merge_voi = ''
    if (voi.size() == 1) {
      voi_arg = "--voi ${shellQuote.call('./' + voi[0].toString())}"
    } else if (voi.size() > 1) {
      def merger = file("${moduleDir}/merge_variants_of_interest.py").text
      merge_voi = """python3 - ${voi.collect(shellQuote).join(' ')} <<'PY'
${merger}
PY
"""
      voi_arg = '--voi variants_of_interest.merged.tsv'
    }

    """
    ${merge_voi}
    panel-var-annotate \
      -i ${snv_dir} \
      -a ${params.assembly} \
      -p ${panel == 'EGP' ? 'reste_panel' : panel} \
      -m ${mincov} \
      -f ${minvaf} \
      -r ${minvad} \
      -d /vep \
      ${voi_arg} \
      -c ${task.cpus} \
      ${filter_exclude} \
      ${af_th_hard} \
      --run_id ${run_id} \
      --no_date \
      -o \$PWD
    """
}
