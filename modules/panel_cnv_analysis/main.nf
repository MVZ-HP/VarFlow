#!/usr/bin/env nextflow
nextflow.enable.dsl = 2

process panel_cnv_analysis {
  tag "${run_id}"
  container 'ghcr.io/mvz-hp/panel_cnv_analysis:1.0.11'
  containerOptions '--entrypoint ""'
  cpus params.cpus

  publishDir path: { publish_dir }, mode: 'copy', overwrite: true

  input:
    tuple path(align_dir), val(panel), val(run_id), val(publish_dir)

  output:
    // Keep run_id in the path name for clarity
    tuple path("panel_cnv_analysis.${run_id}"), val(panel), val(run_id), val(publish_dir)

  script:
    // Set default params if not provided
    def method
    if (panel == 'wes_panel') {
      method = 'hybrid_capture'
    } else {
      method = 'amplicon'
    }

    def bam_arg = "'" + align_dir.toString().replace("'", "'\\''") + "'"
    def select_reference = 'secondary_pipeline=inhouse'
    if (!params.reads_dir) {
      def detector = file("${moduleDir}/../../lib/cnv_input.py").text
      select_reference = """secondary_pipeline=\$(python3 - ${bam_arg} <<'PY'
${detector}
PY
)"""
    }

    """
    ${select_reference}
    python3 /app/scripts/panel_cnv_analysis.py \
      -t ${bam_arg} \
      --secondary_pipeline "\$secondary_pipeline" \
      -a ${params.assembly} \
      -p ${panel} \
      -m ${method} \
      -c ${task.cpus} \
      --run_id ${run_id} \
      --no_date \
      -o \$PWD
    """
}
