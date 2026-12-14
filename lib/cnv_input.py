"""Select the CNV reference family from the input BAM program records."""
from pathlib import Path
import re
import sys

from pysam import AlignmentFile


DRAGEN_PROGRAM = re.compile(r'(?<![a-z0-9])dragen(?![a-z0-9])', re.IGNORECASE)


def secondary_pipeline(input_dir):
    sources = {}
    for path in sorted(input_dir.rglob('*.bam')):
        try:
            with AlignmentFile(str(path), 'rb', check_sq=False) as bam:
                programs = bam.header.to_dict().get('PG', [])
        except (OSError, ValueError) as error:
            raise ValueError(f'Cannot read BAM header for CNV reference selection: {path}: {error}') from error

        is_dragen = any(DRAGEN_PROGRAM.search(program.get(tag, ''))
                        for program in programs for tag in ('ID', 'PN'))
        source = 'dragen' if is_dragen else 'inhouse'
        sources.setdefault(source, path)
        if len(sources) > 1:
            raise ValueError(
                f"CNV inputs mix DRAGEN BAMs ('{sources['dragen']}') and BAMs without a DRAGEN "
                f"program record ('{sources['inhouse']}'). Run CNV separately for each source."
            )
    return next(iter(sources), 'inhouse')


if __name__ == '__main__':
    try:
        print(secondary_pipeline(Path(sys.argv[1])))
    except ValueError as error:
        sys.exit(str(error))
