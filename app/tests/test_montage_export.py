"""Single-clip export through the bundled ffmpeg and the ComfyUI fallback graph."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).parents[1]
sys.path.insert(0, str(APP))
import mp4info
import vmix
import workflows


class MontageExportTests(unittest.TestCase):
    def test_single_clip_graph_uses_source_without_concat(self):
        graph, _ = workflows.montage_graph(['clip.mp4'], [(64, 48)])
        self.assertNotIn('C', graph)
        self.assertEqual(graph['S']['inputs']['video'], ['L0', 0])

    def test_single_trimmed_clip_keeps_soundtrack_and_trim(self):
        graph, _ = workflows.montage_graph(['clip.mp4'], [(64, 48)], cuts=[0.4],
                                          timing=[(1.0, 1.0)], starts=[0.2], mute=[True])
        self.assertNotIn('C', graph)
        self.assertEqual(graph['T0']['inputs']['start_time'], 0.2)
        self.assertEqual(graph['ONE']['inputs']['video'], ['T0', 0])
        self.assertEqual(graph['OUT']['inputs']['audio'], ['Q0', 0])

    def test_two_clips_still_concatenate(self):
        graph, _ = workflows.montage_graph(['one.mp4', 'two.mp4'], [(64, 48), (64, 48)])
        self.assertEqual(graph['C']['class_type'], 'ConcatenateVideo')

    def test_real_single_clip_export_with_and_without_audio(self):
        ff = str(APP / 'bin/ffmpeg.exe')
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            source = folder / 'source.mp4'
            subprocess.run([ff, '-v', 'error', '-nostdin', '-y', '-f', 'lavfi', '-i', 'color=c=blue:s=64x48:r=24:d=1',
                            '-f', 'lavfi', '-i', 'sine=frequency=440:duration=1', '-c:v', 'libx264', '-pix_fmt', 'yuv420p',
                            '-c:a', 'aac', '-shortest', str(source)], check=True, capture_output=True, creationflags=vmix.NOWIN)
            clip = {'path': str(source), 'start': 0.2, 'dur': 0.4, 'has_audio': True, 'mute': False, 'look': {}}
            for silent in [False, True]:
                output = folder / f'export-{silent}.mp4'
                with patch.object(vmix, 'encoder', return_value='libx264'):
                    args = vmix.build_args(ff, folder, [clip], (64, 48), 24, [], 0, 'normal', silent, output)
                subprocess.run([ff, *args], check=True, capture_output=True, creationflags=vmix.NOWIN)
                timing = mp4info.track_seconds(output.read_bytes())
                self.assertAlmostEqual(timing['vide'], 0.4, delta=0.09)
                self.assertEqual('soun' in timing, not silent)
                self.assertEqual(vmix.probe(ff, str(output))[:2], (64, 48))


if __name__ == '__main__':
    unittest.main()
