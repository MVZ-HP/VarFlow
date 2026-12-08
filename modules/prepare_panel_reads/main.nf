#!/usr/bin/env nextflow
nextflow.enable.dsl = 2

process prepare_panel_reads {
  tag "${run_id}:${panel}"
  cpus 1

  input:
    tuple path(reads, stageAs: 'reads/*'), val(panel), val(run_id), val(publish_dir)

  output:
    tuple path("reads_${panel}"), val(panel), val(run_id), val(publish_dir)

  script:
    // Real files keep the grouped directory usable inside downstream containers.
    // Reflinks avoid duplicating data when the work filesystem supports them.
    """
    mkdir reads_${panel}
    cp -L --reflink=auto reads/* reads_${panel}/
    """
}
