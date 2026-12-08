"""Combine staged variants-of-interest TSVs for the single-file --voi option."""
import codecs
import csv
import io
from pathlib import Path
import sys


COLUMNS = ('MOLGEN_Nr', 'Gen', 'Transkript_ID', 'Chr', 'Pos', 'CDS-Position', 'Protein-Position')


def read_rows(path):
    raw = path.read_bytes()
    if raw.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        encoding = 'utf-32'
    elif raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encoding = 'utf-16'
    else:
        encoding = 'utf-8-sig'
    try:
        text = raw.decode(encoding)
    except UnicodeError as error:
        raise ValueError(
            f'{path}: invalid VOI encoding; use UTF-8 or UTF-16/UTF-32 with a BOM.'
        ) from error
    reader = csv.DictReader(io.StringIO(text, newline=''), delimiter='\t')
    reader.fieldnames = [name.strip() for name in (reader.fieldnames or [])]
    missing = [name for name in COLUMNS if name not in reader.fieldnames]
    if missing:
        raise ValueError(f"{path}: VOI TSV is missing required columns: {', '.join(missing)}")
    for number, row in enumerate(reader, start=2):
        if not any(value and str(value).strip() for value in row.values()):
            continue
        if None in row:
            raise ValueError(f'{path}: VOI TSV line {number} has more fields than the header')
        # Preserve coordinates, wildtype rows, and descriptions for the annotator.
        yield tuple((row.get(name) or '').strip() for name in COLUMNS)


def merge_variants(paths, output):
    rows = [row for path in sorted(paths) for row in read_rows(path)]
    with output.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.writer(handle, delimiter='\t', lineterminator='\n')
        writer.writerow(COLUMNS)
        writer.writerows(rows)


if __name__ == '__main__':
    try:
        merge_variants([Path(arg) for arg in sys.argv[1:]], Path('variants_of_interest.merged.tsv'))
    except (OSError, ValueError, csv.Error) as error:
        sys.exit(str(error))
