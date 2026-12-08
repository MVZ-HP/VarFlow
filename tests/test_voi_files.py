"""Check merging of patient-specific variants-of-interest tables."""
import codecs
import csv
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location(
    'merge_variants_of_interest',
    Path(__file__).resolve().parents[1] / 'modules/panel_var_annotate/merge_variants_of_interest.py')
merger = importlib.util.module_from_spec(spec)
spec.loader.exec_module(merger)


class VOIFileTests(unittest.TestCase):
    def test_voi_merge_encodings_columns_and_multiple_variants(self):
        encodings = [('utf-8', b''), ('utf-8', codecs.BOM_UTF8),
                     ('utf-16-le', codecs.BOM_UTF16_LE), ('utf-16-be', codecs.BOM_UTF16_BE),
                     ('utf-32-le', codecs.BOM_UTF32_LE), ('utf-32-be', codecs.BOM_UTF32_BE)]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sources, expected = [], []
            for number, (encoding, bom) in enumerate(encodings):
                path = root / f'{number}.txt'
                content = (' Gen \t MOLGEN_Nr \tTranskript_ID\tProtein-Position\tCDS-Position\tPos\tChr\tNote\r\n'
                           f' TP53 \t MÜ_01 \tNM_000546.6\t\tc.{number + 1}G>A\t7674220\t17\tignored\r\n'
                           '\r\n\t\t\t\t\t\t\t\r\n')
                path.write_bytes(bom + content.encode(encoding))
                sources.append(path)
                expected.append(['MÜ_01', 'TP53', 'NM_000546.6', '17', '7674220', f'c.{number + 1}G>A', ''])
            before = [path.read_bytes() for path in sources]
            output = root / 'merged.tsv'
            merger.merge_variants(list(reversed(sources)), output)
            with output.open() as handle:
                self.assertEqual(list(csv.reader(handle, delimiter='\t')), [list(merger.COLUMNS), *expected])
            self.assertEqual([path.read_bytes() for path in sources], before)

    def test_voi_preserves_flt3_coordinates_wildtype_and_descriptions(self):
        fixture = Path(__file__).parent / 'fixtures/variants_of_interest.tsv'
        with fixture.open() as handle:
            rows = list(csv.reader(handle, delimiter='\t'))
        self.assertEqual([name.strip() for name in rows[0]], list(merger.COLUMNS))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sources = []
            # Split the example across two files, including rows with no coordinates.
            for number, selected in enumerate([rows[1:3], rows[3:]]):
                source = root / f'{number}_VorbekannteVarianten.txt'
                with source.open('w', newline='') as handle:
                    writer = csv.writer(handle, delimiter='\t', lineterminator='\n')
                    writer.writerows([rows[0], *selected])
                sources.append(source)
            output = root / 'merged.tsv'
            merger.merge_variants(sources, output)
            with output.open() as handle:
                self.assertEqual(list(csv.reader(handle, delimiter='\t')), [list(merger.COLUMNS), *rows[1:]])

    def test_voi_rejects_malformed_exports_before_writing(self):
        header = '\t'.join(merger.COLUMNS) + '\n'
        cases = [(b'MOLGEN_Nr\tGen\n', 'missing required columns'),
                 ((header + 'sample\tTP53\tNM_000546.6\t17\t7674220\tc.1G>A\t\textra\n').encode(), 'more fields'),
                 (b'\xffinvalid', 'invalid VOI encoding'),
                 (codecs.BOM_UTF16_LE + b'P', 'invalid VOI encoding')]
        for content, message in cases:
            with self.subTest(message=message), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                source, output = root / 'input.txt', root / 'merged.tsv'
                source.write_bytes(content)
                with self.assertRaisesRegex(ValueError, message):
                    merger.merge_variants([source], output)
                self.assertFalse(output.exists())
