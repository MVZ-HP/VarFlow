#!/usr/bin/env nextflow
nextflow.enable.dsl = 2

process panel_var_annotate_indel {
  tag "${run_id}"
  container 'ghcr.io/mvz-hp/panel_var_annotate:1.0.10'
  containerOptions "--entrypoint \"\" --volume ${params.vep_cache}:/vep"
  cpus params.cpus

  publishDir { publish_dir }, mode: 'copy', overwrite: true

  input:
    tuple path(snv_dir), path(voi_files), val(panel), val(run_id), val(publish_dir)

  output:
    // Keep run_id in the path name for clarity
    tuple path("panel_var_annotate.indel.${run_id}"), val(panel), val(run_id), val(publish_dir)

  script:
    // Set default params if not provided
    def mincov = params.mincov ?: 400
    def minvaf = params.minvaf ?: 1.5
    def minvad = params.minvad ?: 10

    // MRD FLT3 defaults to minvaf 0.003 and minvad 200; mincov uses the container default.
    def threshold_args = panel == 'mrd_flt3'
      ? [[ '-m', params.mincov ], [ '-f', params.minvaf != null ? params.minvaf : 0.003 ], [ '-r', params.minvad != null ? params.minvad : 200 ]]
          .findAll { threshold -> threshold[1] != null }
          .collect { threshold -> "${threshold[0]} ${threshold[1]}" }.join(' ')
      : "-m ${mincov} -f ${minvaf} -r ${minvad}"

    def voi = voi_files instanceof Collection ? voi_files : [voi_files]
    def shellQuote = { value -> "'" + value.toString().replace("'", "'\\''") + "'" }
    def voi_arg = ''
    def merge_voi = ''
    if (voi.size() == 1) {
      voi_arg = "--voi ${shellQuote.call('./' + voi[0].toString())}"
    } else if (voi.size() > 1) {
      def merger = file("${moduleDir}/../panel_var_annotate/merge_variants_of_interest.py").text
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
      ${threshold_args} \
      -d /vep \
      ${voi_arg} \
      -c ${task.cpus} \
      --run_id indel.${run_id} \
      --no_date \
      -o \$PWD
    """
}
