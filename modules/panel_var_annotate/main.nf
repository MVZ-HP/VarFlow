#!/usr/bin/env nextflow
nextflow.enable.dsl = 2

process panel_var_annotate {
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
    def hard_vaf_percent = panel == 'mrd' ? 0.2 : 1.0
    def af_th_hard = panel in ['mrd_flt3', 'tkd'] ? '' : "--af_th_hard ${hard_vaf_percent}"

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
      -m ${mincov} \
      -f ${minvaf} \
      -r ${minvad} \
      ${vep_cache_arg} \
      ${voi_arg} \
      -c ${task.cpus} \
      ${filter_exclude} \
      ${af_th_hard} \
      --run_id ${run_id} \
      --no_date \
      -o \$PWD
    """
}
