#!/usr/bin/env nextflow
nextflow.enable.dsl = 2

include { prepare_panel_reads      } from './modules/prepare_panel_reads/main.nf'
include { ngs_dna_align            } from './modules/ngs_dna_align/main.nf'
include { ngs_snv_call             } from './modules/ngs_snv_call/main.nf'
include { panel_cov_qc             } from './modules/panel_cov_qc/main.nf'
include { panel_cnv_analysis       } from './modules/panel_cnv_analysis/main.nf'
include { panel_var_annotate       } from './modules/panel_var_annotate/main.nf'
include { panel_var_annotate_indel } from './modules/panel_var_annotate_indel/main.nf'
include { panel_indel_call         } from './modules/panel_indel_call/main.nf'
include { infer_run_id             } from './modules/infer_run_id/main.nf'
include { resolve_publish_dir      } from './modules/resolve_publish_dir/main.nf'
include { write_log_file           } from './modules/write_log_file/main.nf'

def findFilesInParents(dir, matchesName) {
  if( dir == null ) {
    return []
  }

  def matches = dir.listFiles()?.findAll { f ->
    f.isFile() && matchesName.call(f.name)
  }?.collect { f ->
    file(f.toString())
  } ?: []
  if( !matches.isEmpty() ) {
    return matches
  }

  return findFilesInParents(dir.parentFile, matchesName)
}

def findInputFiles(inputDir, matchesName) {
  def inputPath = file(inputDir)
  def current = inputPath instanceof java.nio.file.Path ? inputPath.toFile() : inputPath
  current = current.toPath().toAbsolutePath().normalize().toFile()
  if( current.isFile() ) {
    current = current.parentFile
  }

  return findFilesInParents(current, matchesName)
}

workflow {
  def VARFLOW_VERSION = params.varflow_version

  // Help message
  if( params.help.toString().toBoolean() ) {
    println """
    VarFlow v${VARFLOW_VERSION}

    A Nextflow-DSL2 pipeline for DNA-seq alignment, QC, CNV, SNV calling, and annotation.

    Usage example WES (on default hg38):
      nextflow run mvz-hp/VarFlow -r v${VARFLOW_VERSION} --panel wes_panel \\
      --reads_dir FASTQ_folder --run_id WES_run_1 --cpus 16 && nextflow clean -f

    Usage:
      nextflow run mvz-hp/VarFlow -r v${VARFLOW_VERSION} \\
        --panel       <panel_name|assignments.tsv> \\
        --reads_dir   </path/to/fastq_folder> \\
        --bams_dir    </path/to/bam_folder> \\
        --vcfs_dir    </path/to/vcf_folder> \\
        --bam_vcf_dir </path/to/vcf_folder> \\
        --run_id      <unique_run_id> \\
        --assembly    <hg19|hg38> \\
        --mincov      <min_coverage> \\
        --lowcov      <low_coverage> \\
        --minvaf      <min_variant_allele_frequency> \\
        --minvad      <min_variant_allele_depth> \\
        --voi         <variants_of_interest.tsv> \\
        [--vep_cache  <path_to_vep_cache>] \\
        --skip_primer_clip (skip primer validation and clipping) \\
        --skip_dedup  (skip deduplication; retain panel UMI extraction) \\
        --skip_covqc  (skip coverage QC) \\
        --skip_cnv    (skip CNV analysis) \\
        --skip_indel  (skip indel calling and annotation; amplicon panels and mrd_flt3) \\
        --cpus        <threads_per_process> \\
        && nextflow clean -f

    Options:
      --panel       Target panel: wes, wes_panel, lymphom, myeloid, b_lymphoid, t_lymphoid, mrd, mrd_flt3, or EGP; or a TSV with Sample_ID and Panel columns.
      Panel names   B-Ly/T-Ly aliases and FLT3-ITD (mrd_flt3) are accepted; EGP uses reste_panel for SNV/QC/annotation and EGP for CNV.
      wes           Same defaults as wes_panel; coverage QC enabled, CNV skipped until supported.
      Panel TSV     Requires --reads_dir; groups samples into panel-specific alignment inputs.
      Auto panel    If --panel is omitted, find one *_Beladungstabelle.txt in the input folder or its parents.
      mrd_flt3      MRD alignment/QC, indel calling (-f 0.00003 -s 3), and indel annotation only. Requires BAMs or FASTQs.
      --reads_dir   Folder containing paired FASTQs (R1/R2). (w/o --bams_dir, --vcfs_dir).
      --bams_dir    Folder containing BAMs. (w/o --reads_dir, --vcfs_dir).
      --vcfs_dir    Folder containing VCFs. (w/o --reads_dir, --bams_dir).
      --bam_vcf_dir Folder containing BAMs and VCFs. (w/o --reads_dir, --reads_dir, --vcfs_dir).
      --run_id      Short tag to identify this run (no spaces). Default: auto-generated.
      --assembly    Reference genome (hg19 OR hg38). Default: hg38.
      --mincov      Minimum coverage threshold. MRD defaults: 15000 (QC), 6000 (annotation). mrd_flt3 QC: 2500000.
      --minvaf      Minimum variant allele frequency. MRD default: 0.2.
      --minvad      Minimum variant allele depth. MRD default: 30; mrd_flt3 indel annotation: 200.
      --voi         Variants-of-interest TSV for SNV and indel annotation; overrides automatic discovery.
      --vep_cache   Optional host VEP cache directory. Defaults to the cache bundled in the annotation image.
      --skip_primer_clip Skip primer validation and clipping in alignment; also disable primer clipping in MRD SNV calling. Default: false.
      --skip_dedup  Force --markdup none in alignment, overriding panel defaults and --dedup_mode. Default: false.
                    UMI extraction remains enabled for mrd, mrd_flt3, b_lymphoid, t_lymphoid, and EGP unless --extract_umis false.
      --skip_covqc  Skip coverage QC.
      --skip_cnv    Skip CNV analysis (already omitted for wes, mrd, and mrd_flt3).
      --skip_indel  Skip indel calling and annotation (amplicon panels and mrd_flt3).
      --cpus        Threads per step. Default: 4.
      --help        Show this help message and exit.
    """
    System.exit(0)
  }

  // Ensure only one of the input directory options is specified
  def dir_params = [params.reads_dir, params.bams_dir, params.vcfs_dir, params.bam_vcf_dir].findAll { d -> d }
  if( dir_params.size() != 1 ) {
    error "You must specify exactly one of --reads_dir, --bams_dir, --vcfs_dir, or --bam_vcf_dir."
  }

  def chosen_dir = params.reads_dir ?: params.bams_dir ?: params.vcfs_dir ?: params.bam_vcf_dir
  def chosenFolder = file(chosen_dir)
  if( !java.nio.file.Files.isDirectory(chosenFolder) ) {
    error "The chosen input folder does not exist or is not a directory: ${chosenFolder}"
  }

  // Discover a loading table only when no panel value was supplied.
  def panelInput = params.panel
  if( panelInput == null ) {
    def candidates = findInputFiles(chosenFolder, { name ->
      name.endsWith('_Beladungstabelle.txt')
    })
    if( candidates.isEmpty() ) {
      error "No --panel provided and no *_Beladungstabelle.txt found in ${chosenFolder} or its parents. Specify --panel <panel_name|assignments.tsv>."
    }
    if( candidates.size() > 1 ) {
      error "Multiple *_Beladungstabelle.txt files found in the nearest matching directory: ${candidates.collect { it.toString() }.sort().join(', ')}. Specify --panel <assignments.tsv> to choose one."
    }
    panelInput = candidates[0]
    log.info "Using automatically discovered panel assignment file: ${panelInput}"
  }
  if( !panelInput ) {
    error "No valid panel specified. Set --panel to ${PanelAssignments.PANELS.join(', ')}, or a TSV file with Sample_ID and Panel columns."
  }
  // A regular file selects a mixed-panel FASTQ run; otherwise retain named-panel behavior.
  def panelFile = file(panelInput.toString())
  def groupedRun = java.nio.file.Files.isRegularFile(panelFile)
  def selectedPanel = null
  if( !groupedRun ) {
    try {
      selectedPanel = PanelAssignments.panelName(panelInput.toString(), 0)
    } catch( IllegalArgumentException e ) {
      error "${e.message} Or provide a TSV file with Sample_ID and Panel columns."
    }
  }
  if( groupedRun && !params.reads_dir ) {
    error "A panel assignment file requires --reads_dir to start each panel workflow with ngs_dna_align."
  }

  if( selectedPanel == 'mrd_flt3' && params.vcfs_dir ) {
    error "Panel mrd_flt3 requires BAMs or FASTQs for indel calling; --vcfs_dir is not supported."
  }

  def groupedReads = [:]
  if( groupedRun ) {
    try {
      def assignments = PanelAssignments.read(panelFile)
      groupedReads = PanelAssignments.fastqs(assignments, chosenFolder)
      log.info "Panel assignments: " + assignments.collect { panel, ids -> "${panel}: ${ids.size()} samples" }.join(', ')
    } catch( IllegalArgumentException e ) {
      error e.message
    }
  }
  def skipCoverageQc = params.skip_covqc.toString().toBoolean()
  def skipCnv = params.skip_cnv.toString().toBoolean()
  def cnvPanels = ['wes_panel', 'lymphom', 'myeloid', 'b_lymphoid', 't_lymphoid', 'EGP']
  if( !params.vcfs_dir && params.assembly.toString().toLowerCase(Locale.ROOT) in ['hg19', 'grch37'] ) {
    def panels = groupedRun ? groupedReads.keySet() : [selectedPanel]
    if( !skipCoverageQc && 'wes' in panels ) {
      error "Coverage QC for wes requires GRCh38. Use --assembly hg38 or --skip_covqc."
    }
    // Prealigned myeloid and lymphom BAMs can use the GRCh37 DRAGEN reference.
    def cnvPanelsWithoutReference = panels.findAll { panel ->
      panel in cnvPanels && panel != 'wes_panel' && (params.reads_dir || !(panel in ['lymphom', 'myeloid']))
    }
    if( !skipCnv && cnvPanelsWithoutReference ) {
      error "CNV analysis for ${cnvPanelsWithoutReference.join(', ')} requires GRCh38 with the bundled in-house reference. Use --assembly hg38 or --skip_cnv."
    }
  }

  panel_assignment_files_ch = channel.value( findInputFiles(chosenFolder, { name ->
    name.contains('_MolID-AuftragID-PanelID')
  }) )
  def selectedVoiFiles
  if( params.voi != null ) {
    if( params.voi instanceof Boolean || !params.voi.toString().trim() ) {
      error "--voi requires a path to a variants-of-interest file."
    }
    def voiFile = file(params.voi.toString(), glob: false)
    if( !java.nio.file.Files.isRegularFile(voiFile) || !java.nio.file.Files.isReadable(voiFile) ) {
      error "The --voi file does not exist or is not a readable regular file: ${voiFile}"
    }
    selectedVoiFiles = [voiFile]
    log.info "Using explicitly supplied variants-of-interest file: ${voiFile}"
  } else {
    selectedVoiFiles = findInputFiles(chosenFolder, { name ->
      name.endsWith('_VorbekannteVarianten.txt')
    })
  }
  voi_files_ch = channel.value(selectedVoiFiles)

  // Build a single-path channel for infer_run_id
  input_dir_ch = channel.value( chosenFolder )

  // Infer run_id (explicit -> SampleSheet -> default)
  runid_file_ch = infer_run_id(
      input_dir_ch,
      params.run_id ?: '',
      params.run_id_def,
      (params.samplesheet == null ? true : params.samplesheet).toString()
  )

  // Turn file into a value channel (trim newline)
  run_id_ch = runid_file_ch.map { f -> f.text.trim() }
  publish_dir_file_ch = resolve_publish_dir(run_id_ch)
  publish_dir_ch = publish_dir_file_ch.map { f -> f.text.trim() }
  run_meta_ch = run_id_ch.combine(publish_dir_ch)

  // Carry panel and run metadata with every result, preserving group identity even
  // when panels finish out of order. Named-panel runs retain their output layout.
  if( groupedRun ) {
    panel_reads_ch = channel.fromList(groupedReads.collect { panel, reads -> tuple(reads, panel) })
      .combine(run_meta_ch)
      .map { reads, panel, run_id, publish_dir ->
        tuple(reads, panel, "${run_id}.${panel}", "${publish_dir}/${panel}")
      }
    analysis_input_ch = prepare_panel_reads(panel_reads_ch)
  } else {
    analysis_input_ch = run_meta_ch.map { run_id, publish_dir ->
      tuple(chosenFolder, selectedPanel, run_id, publish_dir)
    }
  }

  // Record completed analysis outputs (including cached results) for the run log.
  // Empty/filtered channels contribute no modules.
  def module_usage = channel.empty()
  if( params.reads_dir ) {
    bam_ch = ngs_dna_align(analysis_input_ch)
    module_usage = module_usage.mix(bam_ch.map { _dir, panel, _run_id, _publish_dir -> tuple('ngs_dna_align', panel) })
  } else {
    bam_ch = analysis_input_ch
  }

  if( params.reads_dir || params.bams_dir ) {
    snv_ch = ngs_snv_call(bam_ch.filter { _dir, panel, _run_id, _publish_dir -> panel != 'mrd_flt3' })
    module_usage = module_usage.mix(snv_ch.map { _dir, panel, _run_id, _publish_dir -> tuple('ngs_snv_call', panel) })
  } else {
    snv_ch = analysis_input_ch
  }
  annotation_input_ch = snv_ch.filter { _dir, panel, _run_id, _publish_dir -> panel != 'mrd_flt3' }
    .combine(voi_files_ch).map { values ->
      def voiFiles = values.size() > 4 ? values[4..-1] : []
      tuple(values[0], voiFiles, values[1], values[2], values[3])
    }
  ann_out = panel_var_annotate(annotation_input_ch)
  module_usage = module_usage.mix(ann_out.map { _dir, panel, _run_id, _publish_dir -> tuple('panel_var_annotate', panel) })

  // VCF-only inputs have no BAM-dependent analyses.
  def barrier_builder = channel.empty().mix(ann_out.map { true })
  if( !params.vcfs_dir ) {
    if( !skipCoverageQc ) {
      cov_input_ch = bam_ch.combine(panel_assignment_files_ch).map { values ->
        def assignmentFiles = values.size() > 4 ? values[4..-1] : []
        tuple(values[0], assignmentFiles, values[1], values[2], values[3])
      }
      cov_out = panel_cov_qc(cov_input_ch)
      module_usage = module_usage.mix(cov_out.map { _dir, panel, _run_id, _publish_dir -> tuple('panel_cov_qc', panel) })
      barrier_builder = barrier_builder.mix(cov_out.map { true })
    }
    if( !skipCnv ) {
      cnv_input_ch = bam_ch.filter { _dir, panel, _run_id, _publish_dir ->
        panel in cnvPanels
      }
      cnv_out = panel_cnv_analysis(cnv_input_ch)
      module_usage = module_usage.mix(cnv_out.map { _dir, panel, _run_id, _publish_dir -> tuple('panel_cnv_analysis', panel) })
      barrier_builder = barrier_builder.mix(cnv_out.map { true })
    }
    if( !params.skip_indel.toString().toBoolean() ) {
      // Preserve the existing barrier: indel analysis starts after QC/CNV/annotation.
      barrier = barrier_builder.collect().ifEmpty([]).map { 'ready' }
      indel_input_ch = bam_ch.filter { _dir, panel, _run_id, _publish_dir ->
        panel in ['lymphom', 'myeloid', 'b_lymphoid', 't_lymphoid', 'EGP', 'mrd_flt3']
      }.combine(barrier)
      indel_ch = panel_indel_call(indel_input_ch)
      indel_annotation_input_ch = indel_ch.combine(voi_files_ch).map { values ->
        def voiFiles = values.size() > 4 ? values[4..-1] : []
        tuple(values[0], voiFiles, values[1], values[2], values[3])
      }
      indel_ann_out = panel_var_annotate_indel(indel_annotation_input_ch)
      module_usage = module_usage.mix(
        indel_ch.map { _dir, panel, _run_id, _publish_dir -> tuple('panel_indel_call', panel) },
        indel_ann_out.map { _dir, panel, _run_id, _publish_dir -> tuple('panel_var_annotate_indel', panel) }
      )
    }
  }

  // Write one log after all analysis channels close. Keep module/panel order stable
  // regardless of task completion order, and allow runs with no analysis modules.
  def module_versions = [
    ngs_dna_align            : '1.0.2',
    ngs_snv_call             : '1.0.3',
    panel_cov_qc             : '1.0.15',
    panel_cnv_analysis       : '1.0.11',
    panel_var_annotate       : '1.0.10',
    panel_indel_call         : '1.0.3',
    panel_var_annotate_indel : '1.0.10'
  ]
  def run_panels = groupedRun ? groupedReads.keySet().toList() : [selectedPanel]
  def pipeline_info = [
    VarFlow_version  : VARFLOW_VERSION,
    Nextflow_version : workflow.nextflow.version,
    Date_time        : "${params.date} ${new Date().format('HH:mm:ss')}",
    Command_line     : workflow.commandLine,
    Panels           : run_panels.join(', ')
  ]
  log_info_ch = module_usage.collect(flat: false).ifEmpty([]).map { usage ->
    [
      Pipeline: pipeline_info,
      Modules: module_versions.findAll { module, _version -> usage.any { item -> item[0] == module } },
      Panels: run_panels.collectEntries { panel ->
        def modules = module_versions.keySet().findAll { module ->
          usage.any { item -> item[0] == module && item[1] == panel }
        }
        [(panel): modules ? modules.join(', ') : 'None']
      }
    ]
  }
  log_input_ch = log_info_ch.combine(run_meta_ch).map { info, run_id, publish_dir ->
    tuple(info, run_id, publish_dir)
  }
  write_log_file(log_input_ch)
}
