#!/usr/bin/env nextflow
nextflow.enable.dsl = 2

process panel_var_annotate_indel {
  tag "${run_id}"
  container 'ghcr.io/mvz-hp/panel_var_annotate:1.0.10'
  containerOptions {
    if (!params.vep_cache) {
      return '--entrypoint ""'
    }
    def cache = file(params.vep_cache, glob: false)
    def mount = "${cache}:/vep".replace("'", "'\\''")
    "--entrypoint \"\" --volume '${mount}'"
  }
  cpus params.cpus

  publishDir path: { publish_dir }, mode: 'copy', overwrite: true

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
    def af_th_hard = panel in ['mrd', 'mrd_flt3', 'tkd'] ? '' : '--af_th_hard 1.0'

    def vep_cache_arg = params.vep_cache ? '-d /vep' : ''
    def voi = voi_files instanceof Collection ? voi_files : [voi_files]
    def shellQuote = { value -> "'" + value.toString().replace("'", "'\\''") + "'" }
    def voi_arg = ''
    def prepare_voi = ''
    if (voi) {
      def cleaner = file("${moduleDir}/../../lib/metadata_tables.py").text
      prepare_voi = """metadata_dir=\$(mktemp -d .varflow-metadata.XXXXXXXX)
python3 - voi "\$metadata_dir/variants_of_interest.tsv" ${voi.collect(shellQuote).join(' ')} <<'PY'
${cleaner}
PY
"""
      voi_arg = '--voi "$metadata_dir/variants_of_interest.tsv"'
    }

    """
    ${prepare_voi}
    panel-var-annotate \
      -i ${snv_dir} \
      -a ${params.assembly} \
      -p ${panel == 'EGP' ? 'reste_panel' : panel} \
      ${threshold_args} \
      ${vep_cache_arg} \
      ${voi_arg} \
      -c ${task.cpus} \
      ${af_th_hard} \
      --run_id indel.${run_id} \
      --no_date \
      -o \$PWD
    """
}
