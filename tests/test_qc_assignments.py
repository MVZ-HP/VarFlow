"""Check QC export merging without Nextflow or analysis dependencies."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location(
    'metadata_tables', Path(__file__).resolve().parents[1] / 'lib/metadata_tables.py')
merger = importlib.util.module_from_spec(spec)
spec.loader.exec_module(merger)


class QCAssignmentTests(unittest.TestCase):
    def test_merge_legacy_qc_headers(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'assignments.txt'
            source.write_text('MOLGEN Nr\tAuftrag\tNGS Panel\nsample1\tORDER-1\tAML\n', encoding='utf-16')
            output = source.with_suffix('.tsv')
            merger.merge_assignments([source], output)
            self.assertEqual(output.read_text(), 'MolID\tAuftragID\tPanelID\nsample1\tORDER-1\tAML\n')

    def test_merge_exports_and_preserve_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sources = []
            encodings = ['utf-8-sig', 'utf-16', 'utf-16-le', 'utf-16-be', 'latin-1']
            for number, encoding in enumerate(encodings):
                path = root / f'{number}.tsv'
                # Include reordered and misspelled columns, padding, and literal quotes.
                dash = '-' if encoding == 'latin-1' else '–'
                content = (f'panEl_iD\tExtra\t MOL{dash}ID \t AUFTRGA ID \r\n'
                           ' AML \t ignored \t shared \t ORDER-S \r\n'
                           f'Panel "Prüfung"\textra\tsample{number}\tORDER-{number}\r\n')
                path.write_bytes(content.encode(encoding))
                sources.append(path)
            before = [path.read_bytes() for path in sources]
            output = root / 'merged.tsv'
            merger.merge_assignments(sources, output)
            self.assertEqual(output.read_text().splitlines(), [
                'MolID\tAuftragID\tPanelID', 'shared\tORDER-S\tAML',
                *[f'sample{number}\tORDER-{number}\tPanel "Prüfung"' for number in range(5)]])
            self.assertEqual([path.read_bytes() for path in sources], before)

    def test_conflicting_orders_or_panels_fail_before_writing(self):
        for conflicting in ['ORDER-2\tAML', 'ORDER-1\tTP53']:
            with self.subTest(assignment=conflicting), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                first, second = root / 'first.tsv', root / 'second.tsv'
                first.write_text('MolID\tAuftragID\tPanelID\nsample1\tORDER-1\tAML\n')
                second.write_text(f'MolID\tAuftragID\tPanelID\nsample1\t{conflicting}\n')
                output = root / 'merged.tsv'
                with self.assertRaisesRegex(ValueError, "Conflicting panel assignments for sample 'sample1'"):
                    merger.merge_assignments([first, second], output)
                self.assertFalse(output.exists())

    def test_ambiguous_typo_candidates_fail(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'assignments.txt'
            source.write_text('Molid\tAuftragID\tPanel_I\tPannel-ID\nsample1\tORDER-1\tAML\tTP53\n')
            output = source.with_suffix('.tsv')
            with self.assertRaisesRegex(ValueError, 'ambiguous columns for PanelID'):
                merger.merge_assignments([source], output)
            self.assertFalse(output.exists())
