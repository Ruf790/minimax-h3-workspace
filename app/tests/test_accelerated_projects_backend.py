"""Project output tagging must not change the accelerated model recipe."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server import App


class ProjectTests(unittest.TestCase):
    def test_project_output_and_metadata_are_tagged_without_other_model_settings(self):
        state = SimpleNamespace(studio_project_folder=lambda project: 'Test folder')
        graph = {'1': {'class_type': 'UNETLoader', 'inputs': {'unet_name': 'Original model'}},
                 '16': {'class_type': 'SaveVideo', 'inputs': {'filename_prefix': 'H3Workspace/accelerated'}}}
        meta = App.video_queue_settings(state, graph, {'mode': 'accelerated'},
            {'mode': 'accelerated', 'project': {'id': 'test123', 'name': 'Test'}, 'settings': {}})
        self.assertEqual(meta['studio_project']['workspace'], 'accelerated')
        self.assertTrue(graph['16']['inputs']['filename_prefix'].startswith('H3Workspace/Проекты/Test folder/'))
        self.assertEqual(graph['1']['inputs']['unet_name'], 'Original model')


if __name__ == '__main__': unittest.main()
