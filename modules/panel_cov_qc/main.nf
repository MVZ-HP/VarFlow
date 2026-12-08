#!/usr/bin/env nextflow
nextflow.enable.dsl = 2

process panel_cov_qc {
  tag "${run_id}"
  container 'ghcr.io/mvz-hp/panel_cov_qc:1.0.14'
  containerOptions '--entrypoint ""'
  cpus params.cpus

  publishDir { publish_dir }, mode: 'copy', overwrite: true

  input:
    // Pass staged assignment files explicitly; align_dir may resolve to another task directory.
    tuple path(align_dir), path(panel_assignment_files), val(panel), val(run_id), val(publish_dir)

  output:
    // Keep run_id in the path name for clarity
    tuple path("panel_cov_qc.${run_id}"), val(panel), val(run_id), val(publish_dir)

  script:
    // Set default params if not provided
    def mincov
    def lowcov
    if (panel in ['wes', 'wes_panel']) {
      mincov = params.mincov ?: 200
      lowcov = params.lowcov ?: 100
    } else if (panel in ['lymphom', 'myeloid', 'b_lymphoid', 't_lymphoid', 'EGP']) {
      mincov = params.mincov ?: 400
      lowcov = params.lowcov
    } else if (panel in ['mrd', 'mrd_flt3']) {
      mincov = params.mincov ?: (panel == 'mrd_flt3' ? 2500000 : 15000)
      lowcov = params.lowcov
    }
    // Only include lowcov argument if it's set
    def lowcov_arg = lowcov != null ? "-l ${lowcov}" : ''
    def assignments = panel_assignment_files instanceof Collection ? panel_assignment_files : [panel_assignment_files]
    def shellQuote = { value -> "'" + value.toString().replace("'", "'\\''") + "'" }
    def assignments_arg = ''
    def merge_assignments = ''
    if (assignments.size() == 1) {
      assignments_arg = "--panel_assignments ${shellQuote.call(assignments[0])}"
    } else if (assignments.size() > 1) {
      // The QC option accepts one TSV. Preserve all discovered assignments.
      def merger = file("${moduleDir}/merge_panel_assignments.py").text
      merge_assignments = """python3 - ${assignments.collect(shellQuote).join(' ')} <<'PY'
${merger}
PY
"""
      assignments_arg = '--panel_assignments panel_assignments.merged.tsv'
    }

    """
    ${merge_assignments}
    python3 /app/scripts/panel_cov_qc.py \
      -b ${align_dir} \
      -a ${params.assembly} \
      -p ${panel == 'EGP' ? 'reste_panel' : panel} \
      -m ${mincov} \
      ${lowcov_arg} \
      ${assignments_arg} \
      -c ${task.cpus} \
      --run_id ${run_id} \
      --no_date \
      -o \$PWD
    """
}
