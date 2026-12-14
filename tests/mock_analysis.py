#!/usr/bin/python3
"""Test replacement for the container's analysis commands."""
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace


@contextmanager
def alignment_file(filename, mode, check_sq):
    # BAM fixtures for provenance checks contain the decoded header as JSON.
    yield SimpleNamespace(header=SimpleNamespace(to_dict=lambda: json.loads(Path(filename).read_text())))


# Run preprocessing with real Python, before mocking analysis.
if len(sys.argv) > 1 and sys.argv[1] == '-':
    sys.argv = sys.argv[1:]
    sys.modules['pysam'] = SimpleNamespace(AlignmentFile=alignment_file)
    exec(compile(sys.stdin.read(), '<workflow preprocessing>', 'exec'))
    sys.exit(0)

if Path(sys.argv[0]).name == 'panel-var-annotate':
    module = 'panel_var_annotate'
    args = sys.argv[1:]
else:
    module = Path(sys.argv[1]).stem
    assert module != 'panel_var_annotate', 'Use the installed panel-var-annotate command'
    args = sys.argv[2:]


def arg(flag):
    return args[args.index(flag) + 1]


run_id = arg('-r' if module == 'ngs_dna_align' else '--run_id')
input_flag = {'ngs_dna_align': '-f', 'panel_cnv_analysis': '-t',
              'panel_var_annotate': '-i'}.get(module, '-b')
input_dir = Path(arg(input_flag))
assert input_dir.is_dir(), input_dir
# Make completion order differ across panels to exercise metadata propagation.
if module == 'ngs_dna_align' and run_id.endswith('b_lymphoid'):
    time.sleep(1)
output = Path(f'{module}.{run_id}')
output.mkdir()
record = {'args': args, 'files': sorted(p.name for p in input_dir.iterdir()),
          'assignment_files': sorted(p.name for p in Path.cwd().glob('*_MolID-AuftragID-PanelID*')),
          'started': time.time()}
if module == 'panel_cov_qc':
    record['panel_assignments'] = (Path(arg('--panel_assignments')).read_text()
                                   if '--panel_assignments' in args else None)
if module == 'panel_var_annotate':
    record['voi'] = Path(arg('--voi')).read_text() if '--voi' in args else None
(output / 'invocation.json').write_text(json.dumps(record))
