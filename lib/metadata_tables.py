"""Prepare canonical TSVs for coverage QC and variant annotation."""
import codecs
import csv
import io
from pathlib import Path
import sys
import unicodedata


QC_COLUMNS = ('MolID', 'AuftragID', 'PanelID')
QC_COLUMN_ALIASES = {
    'MolID': ('MOLGEN Nr',),
    'AuftragID': ('Auftrag',),
    'PanelID': ('NGS Panel',),
}
VOI_COLUMNS = ('MOLGEN_Nr', 'Gen', 'Transkript_ID', 'Chr', 'Pos', 'CDS-Position', 'Protein-Position')


def header_key(name):
    return ''.join(char for char in name.casefold()
                   if not (char.isspace() or char in '_−' or unicodedata.category(char) == 'Pd'))


def one_typo(left, right):
    """Allow one insertion, deletion, substitution, or adjacent transposition."""
    if len(left) > len(right):
        left, right = right, left
    if len(right) - len(left) > 1:
        return False
    index = next((i for i, (a, b) in enumerate(zip(left, right)) if a != b), len(left))
    if len(left) < len(right):
        return left[index:] == right[index + 1:]
    if index == len(left):
        return False
    return (left[index + 1:] == right[index + 1:]
            or (left[index:index + 2] == right[index:index + 2][::-1]
                and left[index + 2:] == right[index + 2:]))


def resolve_columns(headers, columns, path, optional=(), aliases=None):
    aliases = aliases or {}
    keys = [header_key(header) for header in headers]
    expected_keys = {column: {header_key(name) for name in (column, *aliases.get(column, ()))}
                     for column in columns}
    exact = {column: [i for i, key in enumerate(keys) if key in expected]
             for column, expected in expected_keys.items()}
    exact_indexes = {i for indexes in exact.values() for i in indexes}
    resolved = {}
    missing = []
    for column, matches in exact.items():
        if not matches:
            matches = [i for i, key in enumerate(keys)
                       if key and i not in exact_indexes
                       and any(one_typo(key, expected) for expected in expected_keys[column])]
        if len(matches) > 1:
            labels = ', '.join(repr(headers[i]) for i in matches)
            raise ValueError(f'{path}: ambiguous columns for {column}: {labels}')
        if matches:
            resolved[column] = matches[0]
        elif column not in optional:
            missing.append(column)
    if missing:
        raise ValueError(f"{path}: TSV is missing required columns: {', '.join(missing)}")
    if len(set(resolved.values())) != len(resolved):
        raise ValueError(f'{path}: a header matches more than one expected column')
    return resolved


def read_text(path, legacy_qc=False):
    raw = path.read_bytes()
    if raw.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        encoding = 'utf-32'
    elif raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encoding = 'utf-16'
    elif legacy_qc and b'\x00' in raw:
        encoding = 'utf-16-be' if raw.startswith(b'\x00') else 'utf-16-le'
    else:
        encoding = 'utf-8-sig'
    try:
        return raw.decode(encoding)
    except UnicodeError as error:
        if legacy_qc and encoding == 'utf-8-sig':
            return raw.decode('latin-1')
        table = 'QC assignment' if legacy_qc else 'VOI'
        raise ValueError(f'{path}: invalid {table} encoding; use UTF-8 or UTF-16/UTF-32 with a BOM.') from error


def read_assignments(path):
    lines = iter(read_text(path, legacy_qc=True).splitlines())
    headers = next(lines, '').split('\t')
    columns = tuple(resolve_columns(headers, QC_COLUMNS, path, aliases=QC_COLUMN_ALIASES).values())
    last_column = max(columns)
    assignments = {}
    for number, line in enumerate(lines, start=2):
        if not line.strip():
            continue
        fields = line.split('\t')
        if len(fields) <= last_column:
            print(f'Skipping malformed assignment line {number} in {path}', file=sys.stderr)
            continue
        sample, order, panel = (fields[index].strip() for index in columns)
        if sample:
            assignments[sample] = (order, panel)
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
    # The QC parser reads literal tab-separated fields and does not unquote them.
    with output.open('w', encoding='utf-8', newline='') as handle:
        handle.write('\t'.join(QC_COLUMNS) + '\n')
        for sample, assignment in assignments.items():
            handle.write('\t'.join([sample, *assignment]) + '\n')


def read_variants(path):
    text = read_text(path)
    reader = csv.reader(io.StringIO(text, newline=''), delimiter='\t')
    headers = next(reader, [])
    resolved = resolve_columns(headers, VOI_COLUMNS, path, optional=('Chr', 'Pos'))
    columns = [resolved.get(column) for column in VOI_COLUMNS]
    for number, row in enumerate(reader, start=2):
        if not any(value.strip() for value in row):
            continue
        if len(row) > len(headers):
            raise ValueError(f'{path}: VOI TSV line {number} has more fields than the header')
        # Preserve coordinates, wildtype rows, and free text for the annotator.
        yield tuple(row[index].strip() if index is not None and index < len(row) else ''
                    for index in columns)


def merge_variants(paths, output):
    rows = [row for path in sorted(paths) for row in read_variants(path)]
    with output.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.writer(handle, delimiter='\t', lineterminator='\n')
        writer.writerow(VOI_COLUMNS)
        writer.writerows(rows)


if __name__ == '__main__':
    kind, output, *paths = sys.argv[1:]
    merge = {'qc': merge_assignments, 'voi': merge_variants}[kind]
    try:
        merge([Path(path) for path in paths], Path(output))
    except (OSError, ValueError, csv.Error) as error:
        sys.exit(str(error))
