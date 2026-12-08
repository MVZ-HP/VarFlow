"""Check QC export merging without Nextflow or analysis dependencies."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location(
    'merge_panel_assignments',
    Path(__file__).resolve().parents[1] / 'modules/panel_cov_qc/merge_panel_assignments.py')
merger = importlib.util.module_from_spec(spec)
spec.loader.exec_module(merger)


class QCAssignmentTests(unittest.TestCase):
    def test_merge_exports_and_preserve_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sources = []
            encodings = ['utf-8-sig', 'utf-16', 'utf-16-le', 'utf-16-be', 'latin-1']
            for number, encoding in enumerate(encodings):
                path = root / f'{number}.tsv'
                # Include duplicate metadata, CRLF, padding, and literal quotes.
                content = ('MolID\tAuftragID\tPanelID\r\n'
                           ' shared \t ORDER-S \t AML \r\n'
                           f'sample{number}\tORDER-{number}\tPanel "Prüfung"\r\n')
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
