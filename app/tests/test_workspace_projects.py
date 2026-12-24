"""Project discovery must not depend on a first generated result or an open editor."""
import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1]))
from server import App


class WorkspaceProjectsTests(unittest.TestCase):
    def test_projects_include_empty_saved_and_generated_projects(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'draft').mkdir()
            (root / 'draft/project.json').write_text(json.dumps({'studioProject': {'id': 'draft', 'name': 'Draft studio'}}), encoding='utf-8')
            state = SimpleNamespace(config={
                'studio_project_paths': {'empty': str(root / 'empty')},
                'studio_project_folders': {'empty': 'Empty project'},
                'workspace_projects': {'image': {'id': 'image', 'name': 'Image project'}},
            }, library=SimpleNamespace(items=[{'studio_project': {'id': 'cloud', 'name': 'Cloud studio', 'workspace': 'rhlong'}}]))
            with patch('server.LONG_DIR', root):
                response = asyncio.run(App.h_workspace_projects(state, None))
            projects = {p['id']: p for p in json.loads(response.text)}
            self.assertEqual(set(projects), {'empty', 'draft', 'image', 'cloud'})
            self.assertEqual(projects['empty']['name'], 'Empty project')
            self.assertEqual(projects['cloud']['workspace'], 'rhlong')

    def test_scene_lists_are_separate_and_not_truncated(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            modes = ['long','rhlong','clip','rhclip','actionsc','rhactionsc']
            for mode in modes:
                for n in range(63 if mode == 'clip' else 1):
                    run = mode + str(n)
                    (root / run).mkdir()
                    (root / run / 'project.json').write_text(json.dumps({
                        'workspace': mode, 'scenes': [{}],
                        'studioProject': {'id': run, 'name': run}
                    }), encoding='utf-8')
            with patch('server.LONG_DIR', root):
                for mode in modes:
                    req = SimpleNamespace(method='GET', query={'list':'1','workspace':mode})
                    response = asyncio.run(App.h_long_project(None, req))
                    rows = json.loads(response.text)
                    self.assertEqual(len(rows), 63 if mode == 'clip' else 1)
                    self.assertTrue(all(x['run'].startswith(mode) for x in rows))

    def test_changing_folder_preserves_registered_project_name(self):
        with tempfile.TemporaryDirectory() as directory:
            state = SimpleNamespace(config={})

            class Request:
                async def json(self):
                    return {'id': 'test', 'name': 'My project', 'path': directory}

            asyncio.run(App.h_project_results_set(state, Request()))
            self.assertEqual(state.config['workspace_projects']['test']['name'], 'My project')

            class ChangeFolder:
                async def json(self):
                    return {'id': 'test', 'path': directory}

            asyncio.run(App.h_project_results_set(state, ChangeFolder()))
            self.assertEqual(state.config['workspace_projects']['test']['name'], 'My project')


if __name__ == '__main__':
    unittest.main()
