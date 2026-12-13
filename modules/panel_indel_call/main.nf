#!/usr/bin/env nextflow
nextflow.enable.dsl = 2

process panel_indel_call {
  tag "${run_id}"
  container 'ghcr.io/mvz-hp/panel_indel_call:1.0.3'
  containerOptions '--entrypoint ""'
  cpus params.cpus

  publishDir path: { publish_dir }, mode: 'copy', overwrite: true

  input:
    tuple path(align_dir), val(panel), val(run_id), val(publish_dir), val(_ready)  // _ready is the barrier token

  output:
    // Keep run_id in the path name for clarity
    tuple path("panel_indel_call.${run_id}"), val(panel), val(run_id), val(publish_dir)

  script:
    def panel_args = panel == 'mrd_flt3' ? '-f 0.00003 -s 3' : ''
    """
    python3 /app/scripts/panel_indel_call.py \
      -b ${align_dir} \
      -a ${params.assembly} \
      ${panel_args} \
      -c ${task.cpus} \
      --run_id ${run_id} \
      --no_date \
      -o \$PWD
    """
}
