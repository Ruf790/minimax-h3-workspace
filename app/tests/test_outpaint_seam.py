"""Evaluate the actual graph masks on synthetic pixels, without loading a model."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1]))
import workflows as wf


def graph_for(size, original, x, y):
    base = {'5': {}, '6': {}, '7': {'inputs': {}}, '10': {}, '11': {'inputs': {}}}
    with patch.object(wf, '_qwen_base', return_value=(base, {})):
        return wf.qwen_outpaint_graph({}, '', 'canvas.png', 'original.png', x, y, size, 42, osize=original)


def mask_value(graph, key):
    node = graph[str(key)]
    p = node['inputs']
    read = lambda link: mask_value(graph, link[0])
    kind = node['class_type']
    if kind == 'SolidMask':
        return np.full((p['height'], p['width']), p['value'], dtype=np.float32)
    if kind == 'MaskComposite':
        destination, source = read(p['destination']).copy(), read(p['source'])
        x, y = p['x'], p['y']
        h, w = min(source.shape[0], destination.shape[0] - y), min(source.shape[1], destination.shape[1] - x)
        box = destination[y:y+h, x:x+w]
        if p['operation'] == 'multiply':
            box *= source[:h, :w]
        else:
            box[:] = np.clip(box + source[:h, :w], 0, 1)
        return destination
    if kind == 'GrowMask':
        n = abs(p['expand'])
        return cv2.erode(read(p['mask']), np.ones((2*n+1, 2*n+1), np.uint8), borderType=cv2.BORDER_REPLICATE)
    if kind == 'MaskToImage':
        return read(p['mask'])
    if kind == 'ImageToMask':
        return read(p['image'])
    if kind == 'ImageBlur':
        n = p['blur_radius'] * 2 + 1
        return cv2.GaussianBlur(read(p['image']), (n, n), p['sigma'])
    if kind == 'ImageCrop':
        return read(p['image'])[p['y']:p['y']+p['height'], p['x']:p['x']+p['width']]
    raise AssertionError(kind)


class OutpaintSeamTests(unittest.TestCase):
    def test_old_mask_reproduces_gray_halo_and_fixed_mask_removes_it(self):
        for x, y in [(0, 0), (64, 0), (0, 64), (64, 64), (32, 0), (0, 32), (32, 32)]:
            with self.subTest(x=x, y=y):
                graph, _ = graph_for((192, 160), (128, 96), x, y)
                footprint = np.zeros((160, 192), dtype=bool)
                footprint[y:y+96, x:x+128] = True
                canvas = np.where(footprint, 220., 128.)
                generated = np.full((160, 192), 220.)
                old = mask_value(graph, '36')
                fixed = mask_value(graph, graph['22']['inputs']['mask'][0])
                old_pixels = np.rint(generated * (1-old) + canvas * old)
                result = np.rint(generated * (1-fixed) + canvas * fixed)
                self.assertTrue(np.any(old_pixels[~footprint] < 220), 'Old mask must reproduce the defect')
                np.testing.assert_array_equal(result, generated)
                self.assertTrue(np.all(fixed[~footprint] == 0))
                self.assertEqual(float(fixed[y+48, x+64]), 1.)

    def test_uneven_sizes_and_edges_keep_exact_geometry(self):
        for size, original, x, y in [((320, 320), (113, 87), 37, 41), ((640, 320), (608, 320), 32, 0),
                                     ((320, 640), (320, 608), 0, 0), ((320, 320), (320, 320), 0, 0)]:
            with self.subTest(size=size, original=original):
                graph, stages = graph_for(size, original, x, y)
                value = mask_value(graph, '41')
                self.assertEqual(value.shape, (size[1], size[0]))
                expected = np.zeros_like(value, dtype=bool)
                expected[y:y+original[1], x:x+original[0]] = True
                self.assertTrue(np.all(value[~expected] == 0))
                self.assertEqual(stages['41'], 'encode')


if __name__ == '__main__':
    unittest.main()
