"""Merge staged QC assignment exports for the single-file --panel_assignments option."""
from pathlib import Path
import sys


def read_assignments(path):
    raw = path.read_bytes()
    if raw.startswith((b'\xff\xfe', b'\xfe\xff')):
        text = raw.decode('utf-16')
    elif b'\x00' in raw:
        text = raw.decode('utf-16-be' if raw.startswith(b'\x00') else 'utf-16-le')
    else:
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            text = raw.decode('latin-1')
    assignments = {}
    for number, line in enumerate(text.splitlines()[1:], start=2):
        if not line.strip():
            continue
        fields = [field.strip() for field in line.split('\t')]
        if len(fields) < 3:
            print(f'Skipping malformed assignment line {number} in {path}', file=sys.stderr)
            continue
        if fields[0]:
            assignments[fields[0]] = tuple(fields[1:3])
    return assignments


def merge_assignments(paths, output):
    assignments = {}
    sources = {}
    for path in sorted(paths):
        for sample, assignment in read_assignments(path).items():
            if sample in assignments and assignments[sample] != assignment:
                raise ValueError(
                    f"Conflicting panel assignments for sample '{sample}' in "
                    f"'{sources[sample]}' and '{path}'. "
                    'Provide consistent AuftragID and PanelID values across the assignment files.'
                )
            assignments[sample] = assignment
            sources.setdefault(sample, path)
    with output.open('w', encoding='utf-8', newline='') as handle:
        handle.write('MolID\tAuftragID\tPanelID\n')
        for sample, assignment in assignments.items():
            handle.write('\t'.join([sample, *assignment]) + '\n')


if __name__ == '__main__':
    try:
        merge_assignments([Path(arg) for arg in sys.argv[1:]], Path('panel_assignments.merged.tsv'))
    except (OSError, ValueError) as error:
        sys.exit(str(error))
