import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jinja2 import Environment, FileSystemLoader

import compile


class ReleaseOrderTests(unittest.TestCase):
    def test_release_tables_show_oldest_version_first_across_platforms(self):
        cases = [
            (
                compile.dsr,
                'dsr',
                ['DSR-setup-9.exe', 'DSR-10.dmg', 'DSR-setup-10-1.exe'],
                True,
            ),
            (
                compile.finalcif,
                'finalcif',
                ['FinalCif-setup-x64-v9.exe', 'Finalcif-10-macos.app.zip',
                 'FinalCif-setup-x64-v10-1.exe'],
                True,
            ),
            (
                compile.structurefinder,
                'structurefinder',
                ['StructureFinder-9.exe', 'StructureFinder-10-macos.app.zip',
                 'strf_cmd-10-1.zip'],
                False,
            ),
        ]
        template = Environment(loader=FileSystemLoader('dkratzert/templates')).get_template(
            'partials/_files_table.html'
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            with patch.object(compile, 'outpath', temp_dir, create=True):
                for context_func, directory, names, has_manual in cases:
                    with self.subTest(directory=directory):
                        files_dir = Path(temp_dir, 'files', directory)
                        files_dir.mkdir(parents=True)
                        for name in reversed(names):
                            (files_dir / name).touch()
                        context = context_func(None)
                        self.assertEqual([file.name for file in context['files'][:3]], names)
                        self.assertEqual(len(context['files']), 3 + has_manual)
                        if has_manual:
                            self.assertIn('manual installation', context['files'][-1].name)
                        rendered = template.render(**context)
                        self.assertEqual(sorted(rendered.index(name) for name in names),
                                         [rendered.index(name) for name in names])

    def test_equal_versions_keep_platform_order(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            windows = Path(temp_dir, 'app-10.exe')
            mac = Path(temp_dir, 'app-10.dmg')
            web = Path(temp_dir, 'app-10.zip')
            for path in (windows, mac, web):
                path.touch()
            files = compile._get_files_context(windows=[windows], mac=[mac], other1=[web])
            self.assertEqual([file.name for file in files], [windows.name, mac.name, web.name])


if __name__ == '__main__':
    unittest.main()
