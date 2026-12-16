#!/usr/bin/env nextflow
nextflow.enable.dsl = 2

process panel_var_annotate_indel {
  tag "${run_id}"
  container 'ghcr.io/mvz-hp/panel_var_annotate:1.0.9'
  containerOptions "--entrypoint \"\" --volume ${params.vep_cache}:/vep"
  cpus params.cpus

  publishDir path: { publish_dir }, mode: 'copy', overwrite: true

  input:
    tuple path(indel_dir, stageAs: 'pindel_calls'), val(run_id), val(publish_dir)

  output:
    // Keep run_id in the path name for clarity
    path("panel_var_annotate.indel.${run_id}")

  script:
    // Set default params if not provided
    def mincov = params.mincov ?: 400
    def minvaf = params.minvaf ?: 1.5
    def minvad = params.minvad ?: 10

    def prepare_vcfs = file("${moduleDir}/prepare_pindel_vcfs.py").text
    """
    python3 - pindel_calls indel_annotation_input <<'PY'
${prepare_vcfs}
PY
    panel-var-annotate \
      -i indel_annotation_input \
      -a ${params.assembly} \
      -p ${params.panel} \
      -m ${mincov} \
      -f ${minvaf} \
      -r ${minvad} \
      -d /vep \
      -c ${task.cpus} \
      --run_id indel.${run_id} \
      --no_date \
      -o \$PWD
    """
}
