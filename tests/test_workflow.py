"""Exercise the real Nextflow graph and command arguments without analysis containers.

Run with: python3 -m unittest discover -s tests -v
Requires Nextflow and Java; all workflow data is created in a temporary directory.
"""
import json
import os
import re
import shlex
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
PANELS = ['b_lymphoid', 'EGP', 'myeloid', 'lymphom', 't_lymphoid', 'mrd', 'wes_panel', 'mrd_flt3']
VOI_HEADER = 'MOLGEN_Nr\tGen\tTranskript_ID\tChr\tPos\tCDS-Position\tProtein-Position\n'
NOISY_VOI_HEADER = ' Molgen-nr \t gEN \tTRANSKRIPT iD\tChR\tpOS\tcDs_position\tProtein-Postion\n'
VOI_ROW = 'sample1\tTP53\tNM_000546.6\t17\t7674220\tc.743G>A\tp.R248Q\n'


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='varflow-test-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.inputs = self.root / 'inputs'
        self.inputs.mkdir()
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        for command in ['python3', 'panel-var-annotate']:
            shutil.copy(REPO / 'tests/mock_analysis.py', self.bin / command)
            (self.bin / command).chmod(0o755)
        self.config = self.root / 'test.config'
        self.config.write_text(f"docker.enabled = false\nprocess.cpus = 1\nprocess.maxForks = 2\nenv.PATH = '{self.bin}:{os.environ['PATH']}'\n")

    def run_workflow(self, panel, entry='reads_dir', extra=(), success=True, run_id=True, expected_panel=None):
        cmd = ['nextflow', '-log', str(self.root / 'nextflow.log'), 'run', str(REPO / 'main.nf'),
               '-c', str(self.config), '-work-dir', str(self.root / 'work'), '-ansi-log', 'false',
               *(['--panel', str(panel)] if panel is not None else []),
               '--' + entry, str(self.inputs), '--cpus', '1',
               '--date', 'test', *(['--run_id', 'test'] if run_id else []), *extra]
        outputs_before = set(self.root.glob('varflow.*.test*'))
        result = subprocess.run(cmd, cwd=self.root, env={**os.environ, 'NXF_OFFLINE': 'true'},
                                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
        if not success:
            self.assertNotEqual(result.returncode, 0, result.stdout)
            return result.stdout
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn('WARN:', result.stdout)
        outputs = set(self.root.glob('varflow.*.test*'))
        output = next(iter(outputs - outputs_before or outputs))
        self.assert_run_log(output, expected_panel if expected_panel is not None else panel, cmd)
        return output

    def assert_run_log(self, output, panel, command):
        logs = list(output.glob('varflow_log_file.*.txt'))
        self.assertEqual(len(logs), 1)
        text = logs[0].read_text()
        pipeline, versions = text.split('Module Versions (used in this run)\n' + '-' * 33 + '\n')
        versions, per_panel = versions.split('Modules by Panel\n' + '-' * 16 + '\n')
        recorded_command = re.search(r'^Command_line +(.+?)\nPanels +', pipeline, re.M | re.S).group(1)
        self.assertEqual(shlex.split(recorded_command), command)
        launcher_command = re.search(r'nextflow.cli.Launcher - \$> (.+)',
                                     (self.root / 'nextflow.log').read_text()).group(1)
        self.assertEqual(recorded_command, launcher_command)
        run_id = re.search(r'^Run_ID +(.+)$', pipeline, re.M).group(1)
        panels = re.search(r'^Panels +(.+)$', pipeline, re.M).group(1).split(', ')
        grouped = Path(panel).is_file()
        aliases = {'B-Ly': 'b_lymphoid', 'T-Ly': 't_lymphoid', 'FLT3-ITD': 'mrd_flt3', 'reste_panel': 'EGP'}
        if grouped:
            expected_panels = list(dict.fromkeys(aliases.get(name, name) for name in
                                  (line.split('\t')[1] for line in Path(panel).read_text().splitlines()[1:])))
        else:
            expected_panels = [aliases.get(panel, panel)]
        self.assertEqual(panels, expected_panels)

        module_outputs = {
            'ngs_dna_align': 'ngs_dna_align',
            'ngs_snv_call': 'ngs_snv_call',
            'panel_cov_qc': 'panel_cov_qc',
            'panel_cnv_analysis': 'panel_cnv_analysis',
            'panel_var_annotate': 'panel_var_annotate',
            'panel_indel_call': 'panel_indel_call',
            'panel_var_annotate_indel': 'panel_var_annotate.indel',
        }
        expected_usage = {}
        used_modules = set()
        for name in panels:
            group = output / name if grouped else output
            group_run = f'{run_id}.{name}' if grouped else run_id
            used = [module for module, prefix in module_outputs.items()
                    if (group / f'{prefix}.{group_run}' / 'invocation.json').is_file()]
            expected_usage[name] = ', '.join(used) if used else 'None'
            used_modules.update(used)
        self.assertEqual(dict(line.split(maxsplit=1) for line in per_panel.splitlines() if line.strip()),
                         expected_usage)
        expected_versions = {
            module: re.search(r"container 'ghcr.io/mvz-hp/[^:]+:([^']+)'",
                              (REPO / 'modules' / module / 'main.nf').read_text()).group(1)
            for module in module_outputs if module in used_modules
        }
        if expected_versions:
            self.assertEqual(dict(line.split(maxsplit=1) for line in versions.splitlines() if line.strip()),
                             expected_versions)
        else:
            self.assertEqual(versions.strip(), 'None')

    def mixed_input(self):
        table = self.root / 'panel assignments.tsv'
        aliases = {'b_lymphoid': 'B-Ly', 't_lymphoid': 'T-Ly'}
        table.write_text('Sample_ID\tPanel\n' + '\n'.join(
            f'sample{i}\t{aliases.get(panel, panel)}' for i, panel in enumerate(PANELS)) + '\nsample8\tB-Ly\n')
        for i in range(10):  # sample9 is deliberately unlisted
            for mate in (1, 2):
                (self.inputs / f'sample{i}_S1_L001_R{mate}_001.fastq.gz').write_text('fixture')
        return table

    def record(self, output, module, run='test'):
        return json.loads((output / f'{module}.{run}' / 'invocation.json').read_text())

    def test_mixed_panels(self):
        # An explicit --panel file takes precedence over automatic candidates.
        for name in ['a_Beladungstabelle.txt', 'b_Beladungstabelle.txt']:
            (self.root / name).write_text('must not be used')
        for i in (1, 2):
            (self.root / f'run{i}_MolID-AuftragID-PanelID.tsv').write_text(
                f'MolID\tAuftragID\tPanelID\nsample{i}\tORDER-{i}\tTP53\nshared\tORDER-S\tAML\n')
        (self.root / 'run_VorbekannteVarianten.txt').write_text(VOI_HEADER + VOI_ROW)
        output = self.run_workflow(self.mixed_input())
        for i, panel in enumerate(PANELS):
            group = output / panel
            run = f'test.{panel}'
            alignment = self.record(group, 'ngs_dna_align', run)
            expected_samples = [i, 8] if i == 0 else [i]
            self.assertEqual(alignment['files'], sorted(
                f'sample{sample}_S1_L001_R{mate}_001.fastq.gz' for sample in expected_samples for mate in (1, 2)))
            args = alignment['args']
            self.assertEqual(args[args.index('--markdup') + 1], 'none' if panel in ['myeloid', 'lymphom'] else 'umi')
            self.assertEqual('--extract_umis' in args, panel in ['b_lymphoid', 't_lymphoid', 'EGP', 'mrd', 'mrd_flt3'])
            self.assertEqual('--skip_trim' in args, panel in ['myeloid', 'lymphom'])
            self.assertEqual('--indel_friendly' in args, panel in ['myeloid', 'lymphom', 'mrd', 'mrd_flt3'])
            for module in ['ngs_snv_call', 'panel_cov_qc', 'panel_var_annotate']:
                if panel == 'mrd_flt3' and module != 'panel_cov_qc':
                    self.assertFalse((group / f'{module}.{run}').exists())
                    continue
                record = self.record(group, module, run)
                args = record['args']
                self.assertEqual(args[args.index('-p') + 1], 'reste_panel' if panel == 'EGP' else panel)
                if module == 'panel_cov_qc':
                    self.assertEqual(len(record['assignment_files']), 2)
                    self.assertEqual(args.count('--panel_assignments'), 1)
                    self.assertEqual(record['panel_assignments'].splitlines(), [
                        'MolID\tAuftragID\tPanelID', 'sample1\tORDER-1\tTP53',
                        'shared\tORDER-S\tAML', 'sample2\tORDER-2\tTP53'])
                if module == 'panel_var_annotate':
                    self.assertNotIn('-d', args)
                    self.assertEqual(args[args.index('--af_th_hard') + 1], '0.2' if panel == 'mrd' else '1.0')
                    self.assertEqual(args.count('--voi'), 1)
                    self.assertEqual(record['voi'], VOI_HEADER + VOI_ROW)
                if module != 'ngs_snv_call':
                    expected = ('15000' if module == 'panel_cov_qc' else '6000') if panel in ['mrd', 'mrd_flt3'] else ('200' if panel == 'wes_panel' else '400')
                    if panel == 'mrd_flt3':
                        expected = '2500000'
                    self.assertEqual(args[args.index('-m') + 1], expected)
            self.assertEqual((group / f'panel_cnv_analysis.{run}').exists(), panel in ['wes_panel', 'myeloid', 'lymphom', 'b_lymphoid', 't_lymphoid', 'EGP'])
            if panel == 't_lymphoid':
                args = self.record(group, 'panel_cnv_analysis', run)['args']
                self.assertEqual(args[args.index('-p') + 1], 't_lymphoid')
                self.assertEqual(args[args.index('-m') + 1], 'amplicon')
                self.assertEqual(args[args.index('--secondary_pipeline') + 1], 'inhouse')
            self.assertEqual((group / f'panel_var_annotate.indel.{run}').exists(), panel in ['b_lymphoid', 't_lymphoid', 'myeloid', 'lymphom', 'EGP', 'mrd_flt3'])
            if panel in ['b_lymphoid', 't_lymphoid', 'myeloid', 'lymphom', 'EGP', 'mrd_flt3']:
                annotation = self.record(group, 'panel_var_annotate.indel', run)
                args = annotation['args']
                self.assertNotIn('-d', args)
                self.assertEqual(args[args.index('-p') + 1], 'reste_panel' if panel == 'EGP' else panel)
                self.assertEqual(args[args.index('-r') + 1], '200' if panel == 'mrd_flt3' else '10')
                if panel == 'mrd_flt3':
                    self.assertNotIn('--af_th_hard', args)
                else:
                    self.assertEqual(args[args.index('--af_th_hard') + 1], '1.0')
                self.assertEqual(args.count('--voi'), 1)
                self.assertEqual(annotation['voi'], VOI_HEADER + VOI_ROW)
        self.assertTrue((output / 'varflow_log_file.test.txt').is_file())

    def test_panel_autodiscovery(self):
        source = self.mixed_input()
        for directory in [self.root, self.inputs]:
            with self.subTest(directory=directory.name):
                table = directory / 'Kombilauf mit Leerzeichen_Beladungstabelle.txt'
                table.write_text(source.read_text().replace('Sample_ID\tPanel\n', ' SAMPLE–ID \tPnaEL\n', 1))
                if directory == self.inputs:
                    # A closer match wins even when the parent has ambiguous tables.
                    for name in ['a_Beladungstabelle.txt', 'b_Beladungstabelle.txt']:
                        (self.root / name).write_text('must not be used')
                output = self.run_workflow(None, expected_panel=table, run_id=False,
                                           extra=['--samplesheet', 'false', '--skip_covqc', '--skip_cnv', '--skip_indel'])
                self.assertTrue(output.name.startswith('varflow.panels_hg38_r'))
                self.assertEqual(len(list(output.glob('*/ngs_dna_align.*'))), len(PANELS))
                log = (self.root / 'nextflow.log').read_text()
                self.assertIn(f'Using automatically discovered panel assignment file: {table}', log)
                self.assertNotIn('--panel', next(output.glob('varflow_log_file.*.txt')).read_text())
                for invocation in output.glob('*/ngs_dna_align.*/invocation.json'):
                    self.assertFalse(any(name.startswith('sample9_') for name in json.loads(invocation.read_text())['files']))
                shutil.rmtree(output)
                table.unlink()

    def test_panel_autodiscovery_missing(self):
        (self.inputs / 'backup_Beladungstabelle.txt.bak').write_text('ignored')
        nested = self.inputs / 'directory_Beladungstabelle.txt'
        nested.mkdir()
        (nested / 'nested_Beladungstabelle.txt').write_text('ignored')
        message = self.run_workflow(None, success=False)
        self.assertIn('no *_Beladungstabelle.txt found', message)
        self.assertIn('Specify --panel', message)
        self.assertFalse(list((self.root / 'work').glob('*/*/.command.sh')))

    def test_panel_autodiscovery_ambiguous(self):
        for name in ['a_Beladungstabelle.txt', 'b_Beladungstabelle.txt']:
            (self.root / name).write_text('Sample_ID\tPanel\nsample1\tmyeloid\n')
        message = self.run_workflow(None, success=False)
        self.assertIn('Multiple *_Beladungstabelle.txt files', message)
        for name in ['a_Beladungstabelle.txt', 'b_Beladungstabelle.txt']:
            self.assertIn(name, message)
        self.assertIn('Specify --panel', message)
        self.assertFalse(list((self.root / 'work').glob('*/*/.command.sh')))

    def test_panel_autodiscovery_requires_fastqs(self):
        (self.root / 'run_Beladungstabelle.txt').write_text('Sample_ID\tPanel\nsample1\tmyeloid\n')
        message = self.run_workflow(None, entry='bams_dir', success=False)
        self.assertIn('requires --reads_dir', message)
        self.assertFalse(list((self.root / 'work').glob('*/*/.command.sh')))

    def test_panel_autodiscovery_validates_table(self):
        (self.root / 'run_Beladungstabelle.txt').write_text('invalid header\n')
        message = self.run_workflow(None, success=False)
        self.assertIn('must have tab-separated Sample_ID and Panel columns', message)
        self.assertFalse(list((self.root / 'work').glob('*/*/.command.sh')))

    def test_panel_explicit_invalid_does_not_discover(self):
        (self.root / 'run_Beladungstabelle.txt').write_text('invalid header\n')
        for panel in ['unknown-panel', '', 'false', 'null', 'missing.tsv']:
            with self.subTest(panel=panel):
                message = self.run_workflow(panel, success=False)
                self.assertRegex(message, 'Unknown panel|No valid panel specified')
                self.assertNotIn('Using automatically discovered', message)
        message = self.run_workflow(None, extra=['--panel'], success=False)
        self.assertIn('Unknown panel', message)
        self.assertNotIn('Using automatically discovered', message)

    def test_voi_nearest_file_and_literal_filename(self):
        name = "run 'quoted' $(touch injected)_VorbekannteVarianten.txt"
        rows = (REPO / 'tests/fixtures/variants_of_interest.tsv').read_text().split('\n', 1)[1]
        contents = NOISY_VOI_HEADER + rows
        (self.inputs / name).write_text(contents)
        (self.root / 'parent_VorbekannteVarianten.txt').write_text('must not be used')
        (self.inputs / 'backup_VorbekannteVarianten.txt.bak').write_text('must not be used')
        (self.inputs / 'directory_VorbekannteVarianten.txt').mkdir()
        output = self.run_workflow('myeloid', extra=['--skip_covqc', '--skip_cnv'])
        for module in ['panel_var_annotate', 'panel_var_annotate.indel']:
            annotation = self.record(output, module)
            args = annotation['args']
            self.assertEqual(args.count('--voi'), 1)
            self.assertEqual(Path(args[args.index('--voi') + 1]).name, 'variants_of_interest.tsv')
            self.assertEqual(annotation['voi'], VOI_HEADER + rows)
        self.assertEqual((self.inputs / name).read_text(), contents)
        self.assertFalse(list((self.root / 'work').glob('*/*/injected')))

    def test_voi_explicit_file_overrides_discovery(self):
        name = "chosen 'quoted' $(touch injected) [voi].tsv"
        rows = (REPO / 'tests/fixtures/variants_of_interest.tsv').read_text().split('\n', 1)[1]
        (self.root / name).write_text(NOISY_VOI_HEADER + rows)
        (self.inputs / 'auto_VorbekannteVarianten.txt').write_text('must not be used')
        (self.root / 'parent_VorbekannteVarianten.txt').write_text('must not be used')
        for grouped in [False, True]:
            with self.subTest(grouped=grouped):
                panel = self.mixed_input() if grouped else 'myeloid'
                output = self.run_workflow(panel, entry='reads_dir' if grouped else 'bams_dir',
                                           extra=['--voi', name, '--skip_covqc', '--skip_cnv'])
                for selected in PANELS if grouped else ['myeloid']:
                    group = output / selected if grouped else output
                    run = f'test.{selected}' if grouped else 'test'
                    modules = ['panel_var_annotate'] if selected != 'mrd_flt3' else []
                    if selected not in ['mrd', 'wes_panel']:
                        modules.append('panel_var_annotate.indel')
                    for module in modules:
                        annotation = self.record(group, module, run)
                        args = annotation['args']
                        self.assertEqual(args.count('--voi'), 1)
                        self.assertEqual(Path(args[args.index('--voi') + 1]).name, 'variants_of_interest.tsv')
                        self.assertEqual(annotation['voi'], VOI_HEADER + rows)
                shutil.rmtree(output)
        self.assertFalse(list((self.root / 'work').glob('*/*/injected')))

    def test_voi_invalid_explicit_file_does_not_fall_back(self):
        (self.inputs / 'auto_VorbekannteVarianten.txt').write_text(VOI_HEADER + VOI_ROW)
        for extra in [['--voi', str(self.root / 'missing.tsv')],
                      ['--voi', str(self.inputs)], ['--voi'], ['--voi', '']]:
            with self.subTest(extra=extra):
                message = self.run_workflow('myeloid', extra=extra, success=False)
                self.assertRegex(message, '--voi (file does not exist|requires a path)')
                self.assertFalse(list((self.root / 'work').glob('*/*/.command.sh')))

    def test_voi_merge_from_parent(self):
        first = self.root / 'a_VorbekannteVarianten.txt'
        first.write_text(VOI_HEADER + VOI_ROW)
        second = self.root / 'b_VorbekannteVarianten.txt'
        second.write_text('Gen \tMOLGEN_Nr\tProtein-Position\tCDS-Position\tTranskript_ID\tPos\tChr\n'
                          'NPM1\tsample1\tp.W288Cfs*12\tc.860_863dup\tNM_002520.7\t\t\n'
                          'FLT3\tcontrol\t\twildtyp\tNM_004119.3\t\t\n'
                          'FLT3\tsample2\t\t300 bp ITD (keine Koordinaten)\tNM_004119.3\t\t\n', encoding='utf-16')
        expected = (VOI_HEADER + VOI_ROW + 'sample1\tNPM1\tNM_002520.7\t\t\tc.860_863dup\tp.W288Cfs*12\n'
                    'control\tFLT3\tNM_004119.3\t\t\twildtyp\t\n'
                    'sample2\tFLT3\tNM_004119.3\t\t\t300 bp ITD (keine Koordinaten)\t\n')
        for entry in ['bams_dir', 'vcfs_dir']:
            with self.subTest(entry=entry):
                output = self.run_workflow('myeloid', entry=entry, extra=['--skip_covqc', '--skip_cnv'])
                modules = ['panel_var_annotate']
                if entry == 'bams_dir':
                    modules.append('panel_var_annotate.indel')
                for module in modules:
                    annotation = self.record(output, module)
                    self.assertEqual(annotation['args'].count('--voi'), 1)
                    self.assertEqual(annotation['voi'], expected)
                shutil.rmtree(output)

    def test_qc_explicit_assignment_file(self):
        # The nearer file wins; shell metacharacters must remain literal.
        name = "run 'quoted' $(touch injected)_MolID-AuftragID-PanelID.txt"
        assignments = self.inputs / name
        contents = ' panel_ iD \t MoL-iD \t auftraG- Idx \nTP53\tsample1\tORDER-1\n'
        assignments.write_text(contents, encoding='utf-16')
        (self.root / 'parent_MolID-AuftragID-PanelID.txt').write_text('must not be used')
        output = self.run_workflow('myeloid', extra=['--skip_cnv', '--skip_indel'])
        record = self.record(output, 'panel_cov_qc')
        args = record['args']
        self.assertEqual(args.count('--panel_assignments'), 1)
        self.assertEqual(Path(args[args.index('--panel_assignments') + 1]).name, 'panel_assignments.tsv')
        self.assertEqual(record['panel_assignments'], 'MolID\tAuftragID\tPanelID\nsample1\tORDER-1\tTP53\n')
        self.assertEqual(assignments.read_text(encoding='utf-16'), contents)
        self.assertFalse(list((self.root / 'work').glob('*/*/injected')))

    def test_qc_conflicting_assignment_files(self):
        for i in (1, 2):
            (self.root / f'run{i}_MolID-AuftragID-PanelID.tsv').write_text(
                f'MolID\tAuftragID\tPanelID\nsample1\tORDER-{i}\tTP53\n')
        message = self.run_workflow('myeloid', entry='bams_dir',
                                    extra=['--skip_cnv', '--skip_indel'], success=False)
        self.assertIn("Conflicting panel assignments for sample 'sample1'", message)

    def test_mixed_skip_flags_and_default_run_id(self):
        output = self.run_workflow(self.mixed_input(), extra=['--samplesheet', 'false', '--skip_covqc', '--skip_cnv', '--skip_indel', '--extract_umis', 'false', '--dedup_mode', 'simple', '--skip_dedup', 'false'], run_id=False)
        self.assertTrue(output.name.startswith('varflow.panels_hg38_r'))
        self.assertEqual(len(list(output.glob('*/ngs_dna_align.*'))), 8)
        for invocation in output.glob('*/ngs_dna_align.*/invocation.json'):
            args = json.loads(invocation.read_text())['args']
            self.assertNotIn('--extract_umis', args)
            self.assertEqual(args[args.index('--markdup') + 1], 'simple')
        self.assertFalse(list(output.glob('*/panel_cov_qc.*')))
        self.assertFalse(list(output.glob('*/panel_cnv_analysis.*')))
        self.assertFalse(list(output.glob('*/panel_indel_call.*')))

    def test_skip_dedup_preserves_panel_umi_extraction(self):
        table = self.mixed_input()
        for override in [[], ['--dedup_mode', 'simple']]:
            with self.subTest(override=override):
                output = self.run_workflow(table, extra=[
                    '--skip_dedup', '--skip_covqc', '--skip_cnv', '--skip_indel', *override])
                for panel in PANELS:
                    args = self.record(output / panel, 'ngs_dna_align', f'test.{panel}')['args']
                    self.assertEqual(args[args.index('--markdup') + 1], 'none')
                    self.assertEqual('--extract_umis' in args,
                                     panel in ['b_lymphoid', 't_lymphoid', 'EGP', 'mrd', 'mrd_flt3'])
                    self.assertEqual('--indel_friendly' in args, panel in ['myeloid', 'lymphom', 'mrd', 'mrd_flt3'])
                shutil.rmtree(output)

    def test_skip_primer_clip_is_mrd_only_for_snv_calling(self):
        table = self.mixed_input()
        for flags in [[], ['--skip_primer_clip'], ['--skip_primer_clip', 'false']]:
            with self.subTest(flags=flags):
                enabled = flags == ['--skip_primer_clip']
                output = self.run_workflow(table, extra=[
                    '--skip_covqc', '--skip_cnv', '--skip_indel', *flags])
                for panel in PANELS:
                    group = output / panel
                    run = f'test.{panel}'
                    alignment = self.record(group, 'ngs_dna_align', run)['args']
                    self.assertEqual('--skip_primer_clip' in alignment, enabled)
                    if panel == 'mrd_flt3':
                        self.assertFalse((group / f'ngs_snv_call.{run}').exists())
                        continue
                    calling = self.record(group, 'ngs_snv_call', run)['args']
                    self.assertEqual('--no_primer_clip' in calling, enabled and panel == 'mrd')
                    self.assertEqual('--no_pre_realign' in calling, panel == 'mrd')
                shutil.rmtree(output)

    def test_mrd_skip_primer_clip_from_bams(self):
        output = self.run_workflow('mrd', entry='bams_dir', extra=['--skip_primer_clip'])
        args = self.record(output, 'ngs_snv_call')['args']
        self.assertIn('--no_primer_clip', args)
        self.assertIn('--no_pre_realign', args)

    def test_named_mrd_skip_dedup(self):
        output = self.run_workflow('mrd', extra=['--skip_dedup'])
        args = self.record(output, 'ngs_dna_align')['args']
        self.assertEqual(args[args.index('--markdup') + 1], 'none')
        self.assertIn('--extract_umis', args)
        self.assertIn('--indel_friendly', args)

    def test_named_wes_reads(self):
        output = self.run_workflow('wes_panel', extra=[
            '--help', 'false', '--skip_covqc', 'false', '--skip_cnv', 'false',
            '--skip_indel', 'false', '--skip_dedup', 'false', '--skip_primer_clip', 'false'])
        alignment = self.record(output, 'ngs_dna_align')['args']
        self.assertEqual(alignment[alignment.index('--markdup') + 1], 'umi')
        self.assertNotIn('--extract_umis', alignment)
        self.assertNotIn('--skip_primer_clip', alignment)
        for module in ['ngs_snv_call', 'panel_cov_qc', 'panel_cnv_analysis', 'panel_var_annotate']:
            args = self.record(output, module)['args']
            self.assertEqual(args[args.index('-p') + 1], 'wes_panel')
        self.assertFalse((output / 'panel_indel_call.test').exists())
        self.assertFalse((output / 'panel_var_annotate.indel.test').exists())

    def assert_wes_outputs(self, output, entry, run='test', thresholds=('200', '1.0', '10'), dedup='umi',
                           lowcov='100', skip_covqc=False):
        self.assertEqual((output / f'ngs_dna_align.{run}').exists(), entry == 'reads_dir')
        if entry == 'reads_dir':
            args = self.record(output, 'ngs_dna_align', run)['args']
            self.assertNotIn('--panel', args)
            self.assertNotIn('--extract_umis', args)
            self.assertNotIn('--skip_trim', args)
            self.assertNotIn('--indel_friendly', args)
            self.assertEqual(args[args.index('--markdup') + 1], dedup)
        self.assertEqual((output / f'ngs_snv_call.{run}').exists(), entry in ['reads_dir', 'bams_dir'])
        if entry in ['reads_dir', 'bams_dir']:
            args = self.record(output, 'ngs_snv_call', run)['args']
            self.assertEqual(args[args.index('-p') + 1], 'wes')
        args = self.record(output, 'panel_var_annotate', run)['args']
        self.assertEqual(args[args.index('-p') + 1], 'wes')
        self.assertEqual(tuple(args[args.index(flag) + 1] for flag in ['-m', '-f', '-r']), thresholds)
        qc_enabled = entry != 'vcfs_dir' and not skip_covqc
        self.assertEqual((output / f'panel_cov_qc.{run}').exists(), qc_enabled)
        if qc_enabled:
            args = self.record(output, 'panel_cov_qc', run)['args']
            self.assertEqual(args[args.index('-p') + 1], 'wes')
            self.assertEqual(args[args.index('-m') + 1], thresholds[0])
            self.assertEqual(args[args.index('-l') + 1], lowcov)
        for module in ['panel_cnv_analysis', 'panel_indel_call', 'panel_var_annotate.indel']:
            self.assertFalse((output / f'{module}.{run}').exists())

    def test_wes_entry_points(self):
        for entry in ['reads_dir', 'bams_dir', 'vcfs_dir', 'bam_vcf_dir']:
            with self.subTest(entry=entry):
                output = self.run_workflow('wes', entry, extra=[
                    '--skip_covqc', 'false', '--skip_cnv', 'false', '--skip_indel', 'false'])
                self.assert_wes_outputs(output, entry)
                shutil.rmtree(output)

    def test_wes_overrides_and_default_run_id(self):
        output = self.run_workflow('wes', run_id=False, extra=[
            '--samplesheet', 'false', '--mincov', '350', '--minvaf', '2.5', '--minvad', '15',
            '--dedup_mode', 'simple', '--lowcov', '120'])
        self.assertRegex(output.name, r'^varflow\.wes_hg38_r\d{6}\.test$')
        run = output.name[len('varflow.'):-len('.test')]
        self.assert_wes_outputs(output, 'reads_dir', run, thresholds=('350', '2.5', '15'), dedup='simple',
                                lowcov='120')

    def test_wes_skip_covqc(self):
        output = self.run_workflow('wes', extra=['--assembly', 'hg19', '--skip_covqc'])
        self.assert_wes_outputs(output, 'reads_dir', skip_covqc=True)

    def test_grch38_only_steps_reject_grch37_before_analysis(self):
        cases = [('wes', 'bams_dir', 'hg19', 'Coverage QC for wes'),
                 ('myeloid', 'reads_dir', 'GRCh37', 'CNV analysis for myeloid'),
                 (self.mixed_input(), 'reads_dir', 'hg19', 'CNV analysis for b_lymphoid')]
        for panel, entry, assembly, step in cases:
            with self.subTest(panel=panel, entry=entry):
                message = self.run_workflow(panel, entry, extra=['--assembly', assembly], success=False)
                self.assertIn(step, message)
                self.assertIn('requires GRCh38', message)
                self.assertFalse(list((self.root / 'work').glob('*/*/.command.sh')))

    def test_mixed_wes_and_wes_panel(self):
        table = self.root / 'exome assignments.tsv'
        table.write_text('Sample_ID\tPanel\nsample0\twes\nsample1\twes_panel\n')
        for sample in ['sample0', 'sample1']:
            for mate in (1, 2):
                (self.inputs / f'{sample}_S1_L001_R{mate}_001.fastq.gz').write_text('fixture')
        output = self.run_workflow(table)
        self.assert_wes_outputs(output / 'wes', 'reads_dir', 'test.wes')
        for panel, sample in [('wes', 'sample0'), ('wes_panel', 'sample1')]:
            record = self.record(output / panel, 'ngs_dna_align', f'test.{panel}')
            self.assertEqual(record['files'], [f'{sample}_S1_L001_R{mate}_001.fastq.gz' for mate in (1, 2)])
            self.assertNotIn('--panel', record['args'])
        for module in ['ngs_snv_call', 'panel_var_annotate', 'panel_cov_qc', 'panel_cnv_analysis']:
            args = self.record(output / 'wes_panel', module, 'test.wes_panel')['args']
            self.assertEqual(args[args.index('-p') + 1], 'wes_panel')

    def test_named_panel_entry_points(self):
        # Explicit named panels also suppress discovery, for every input mode.
        for name in ['a_Beladungstabelle.txt', 'b_Beladungstabelle.txt']:
            (self.root / name).write_text('must not be used')
        (self.inputs / 'sample.bam').write_text(json.dumps({'PG': [
            {'ID': 'bwa', 'PN': 'bwa', 'CL': 'bwa mem /runs/dragen/reference.fa'}]}))
        for entry in ['reads_dir', 'bams_dir', 'vcfs_dir', 'bam_vcf_dir']:
            with self.subTest(entry=entry):
                output = self.run_workflow('myeloid', entry)
                annotation = self.record(output, 'panel_var_annotate')
                self.assertNotIn('--voi', annotation['args'])
                self.assertIsNone(annotation['voi'])
                self.assertEqual((output / 'ngs_dna_align.test').exists(), entry == 'reads_dir')
                self.assertEqual((output / 'ngs_snv_call.test').exists(), entry in ['reads_dir', 'bams_dir'])
                self.assertEqual((output / 'panel_cov_qc.test').exists(), entry != 'vcfs_dir')
                if entry != 'vcfs_dir':
                    qc = self.record(output, 'panel_cov_qc')
                    self.assertNotIn('--panel_assignments', qc['args'])
                    self.assertIsNone(qc['panel_assignments'])
                self.assertEqual((output / 'panel_cnv_analysis.test').exists(), entry != 'vcfs_dir')
                self.assertEqual((output / 'panel_var_annotate.indel.test').exists(), entry != 'vcfs_dir')
                if entry != 'vcfs_dir':
                    args = self.record(output, 'panel_cnv_analysis')['args']
                    self.assertEqual(args[args.index('--secondary_pipeline') + 1], 'inhouse')
                    annotation = self.record(output, 'panel_var_annotate.indel')
                    self.assertNotIn('--voi', annotation['args'])
                    self.assertIsNone(annotation['voi'])
                shutil.rmtree(output)

    def test_prealigned_dragen_bams_select_dragen_reference(self):
        subdir = self.inputs / 'sample output'
        subdir.mkdir()
        (subdir / 'tumor.bam').write_text(json.dumps({'PG': [
            {'ID': 'DRAGEN.1'}, {'ID': 'samtools', 'PN': 'samtools', 'PP': 'DRAGEN.1'}]}))
        (self.inputs / 'second.bam').write_text(json.dumps({'PG': [
            {'ID': 'alignment', 'PN': 'Illumina DRAGEN'}]}))
        for entry, assembly in [('bam_vcf_dir', 'hg38'), ('bams_dir', 'hg19')]:
            with self.subTest(entry=entry):
                output = self.run_workflow('myeloid', entry, extra=['--assembly', assembly])
                args = self.record(output, 'panel_cnv_analysis')['args']
                self.assertEqual(args[args.index('--secondary_pipeline') + 1], 'dragen')
                self.assertEqual(args[args.index('-a') + 1], assembly)
                shutil.rmtree(output)

    def test_cnv_rejects_mixed_bam_provenance(self):
        for filename, program in [('aligned.bam', 'bwa'), ('external.bam', 'dragen')]:
            (self.inputs / filename).write_text(json.dumps({'PG': [{'ID': program}]}))
        message = self.run_workflow('myeloid', 'bam_vcf_dir', success=False)
        self.assertIn('CNV inputs mix DRAGEN BAMs', message)
        self.assertIn('aligned.bam', message)
        self.assertIn('external.bam', message)
        self.assertFalse(list(self.root.glob('varflow.*/panel_cnv_analysis.test')))

    def test_explicit_vep_cache(self):
        cache = self.root / 'VEP cache'
        cache.mkdir()
        output = self.run_workflow('myeloid', 'bams_dir', extra=['--vep_cache', str(cache)])
        for module in ['panel_var_annotate', 'panel_var_annotate.indel']:
            args = self.record(output, module)['args']
            self.assertEqual(args[args.index('-d') + 1], '/vep')

    def test_t_lymphoid_cnv(self):
        for panel, entry, extra in [
            ('t_lymphoid', 'reads_dir', []),
            ('T-Ly', 'bams_dir', []),
            ('T-Ly', 'bam_vcf_dir', []),
            ('T-Ly', 'vcfs_dir', ['--assembly', 'hg19']),
            ('T-Ly', 'bams_dir', ['--assembly', 'hg19', '--skip_cnv']),
        ]:
            with self.subTest(panel=panel, entry=entry, extra=extra):
                output = self.run_workflow(panel, entry, extra=extra)
                cnv_enabled = entry != 'vcfs_dir' and '--skip_cnv' not in extra
                self.assertEqual((output / 'panel_cnv_analysis.test').exists(), cnv_enabled)
                if cnv_enabled:
                    args = self.record(output, 'panel_cnv_analysis')['args']
                    self.assertEqual(args[args.index('-p') + 1], 't_lymphoid')
                    self.assertEqual(args[args.index('-m') + 1], 'amplicon')
                shutil.rmtree(output)

    def test_mrd_flt3_entry_points_and_empty_barrier(self):
        for entry, extra in [('reads_dir', []), ('bams_dir', ['--skip_covqc']),
                             ('bam_vcf_dir', ['--minvaf', '0.02', '--minvad', '250']), ('bams_dir', ['--skip_indel'])]:
            with self.subTest(entry=entry, extra=extra):
                output = self.run_workflow('mrd_flt3', entry, extra=extra)
                for module in ['ngs_snv_call', 'panel_var_annotate', 'panel_cnv_analysis']:
                    self.assertFalse((output / f'{module}.test').exists())
                self.assertEqual((output / 'ngs_dna_align.test').exists(), entry == 'reads_dir')
                self.assertEqual((output / 'panel_cov_qc.test').exists(), '--skip_covqc' not in extra)
                if '--skip_indel' in extra:
                    self.assertFalse((output / 'panel_indel_call.test').exists())
                    self.assertFalse((output / 'panel_var_annotate.indel.test').exists())
                else:
                    args = self.record(output, 'panel_indel_call')['args']
                    self.assertEqual(args[args.index('-f') + 1], '0.00003')
                    self.assertEqual(args[args.index('-s') + 1], '3')
                    args = self.record(output, 'panel_var_annotate.indel')['args']
                    self.assertEqual(args[args.index('-p') + 1], 'mrd_flt3')
                    self.assertNotIn('-d', args)
                    self.assertEqual(args[args.index('-f') + 1], '0.02' if '--minvaf' in extra else '0.003')
                    self.assertEqual(args[args.index('-r') + 1],
                                     extra[extra.index('--minvad') + 1] if '--minvad' in extra else '200')
                    self.assertNotIn('-m', args)
                shutil.rmtree(output)
        message = self.run_workflow('mrd_flt3', 'vcfs_dir', success=False)
        self.assertIn('requires BAMs or FASTQs', message)

    def test_log_with_no_analysis_modules(self):
        output = self.run_workflow('FLT3-ITD', entry='bams_dir',
                                   extra=['--skip_covqc', '--skip_cnv', '--skip_indel'])
        self.assertEqual(list(output.glob('*/invocation.json')), [])

    def test_log_preserves_literal_command(self):
        marker = self.root / 'command-was-executed'
        note = f"literal 'single' \"double\" $HOME $(touch {marker}) `touch {marker}` EOF"
        self.run_workflow('myeloid', entry='vcfs_dir', extra=['--log_note', note])
        self.assertFalse(marker.exists())

    def test_log_records_resumed_run(self):
        extra = ['--run_id_def', 'fallback']  # Keep the ID inference task cacheable.
        self.run_workflow('myeloid', entry='vcfs_dir', extra=extra)
        self.run_workflow('myeloid', entry='vcfs_dir', extra=[*extra, '-resume'])

    def test_assignment_file_rejects_downstream_input(self):
        message = self.run_workflow(self.mixed_input(), entry='bams_dir', success=False)
        self.assertIn('requires --reads_dir', message)
        self.assertFalse(list((self.root / 'work').glob('*/*/.command.sh')))

    def test_direct_egp_and_legacy_alias(self):
        for panel in ['EGP', 'reste_panel']:
            with self.subTest(panel=panel):
                output = self.run_workflow(panel, entry='reads_dir')
                args = self.record(output, 'ngs_dna_align')['args']
                self.assertEqual(args[args.index('--markdup') + 1], 'umi')
                self.assertIn('--extract_umis', args)
                self.assertNotIn('--skip_trim', args)
                self.assertNotIn('--indel_friendly', args)
                args = self.record(output, 'panel_var_annotate')['args']
                self.assertEqual(args[args.index('-p') + 1], 'reste_panel')
                self.assertTrue((output / 'panel_var_annotate.indel.test').exists())
                self.assertTrue((output / 'panel_cnv_analysis.test').exists())
                shutil.rmtree(output)


if __name__ == '__main__':
    unittest.main()
