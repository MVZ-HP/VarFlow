#!/usr/bin/env nextflow
nextflow.enable.dsl = 2

process ngs_snv_call {
  tag "${run_id}"
  container 'ghcr.io/mvz-hp/ngs_snv_call:1.0.3'
  containerOptions '--entrypoint ""'
  cpus params.cpus

  publishDir path: { publish_dir }, mode: 'copy', overwrite: true

  input:
    tuple path(align_dir), val(panel), val(run_id), val(publish_dir)

  output:
    // Keep run_id in the path name for clarity
    tuple path("ngs_snv_call.${run_id}"), val(panel), val(run_id), val(publish_dir)

  script:
    def no_pre_realign = panel == 'mrd' ? '--no_pre_realign' : ''
    def no_primer_clip = panel == 'mrd' && params.skip_primer_clip.toString().toBoolean() ? '--no_primer_clip' : ''

    """
    python3 /app/scripts/ngs_snv_call.py \
      -b ${align_dir} \
      -a ${params.assembly} \
      -p ${panel == 'EGP' ? 'reste_panel' : panel} \
      -c ${task.cpus} \
      ${no_pre_realign} \
      ${no_primer_clip} \
      --run_id ${run_id} \
      --no_date \
      -o \$PWD
    """
}
