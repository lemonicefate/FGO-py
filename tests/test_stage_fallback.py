import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

import cv2
import numpy as np

from fgoOcr import readStageNumber


def digit(n):
    image = np.zeros((23, 18, 3), dtype=np.uint8)
    cv2.putText(image, str(n), (2, 19), cv2.FONT_HERSHEY_SIMPLEX, .7,
                (240, 240, 240), 2, cv2.LINE_8)
    return image


def write_png(path, image):
    ok, encoded = cv2.imencode('.png', image)
    assert ok
    path.write_bytes(encoded.tobytes())


class StageFallbackTests(unittest.TestCase):
    def test_raw_success_unchanged(self):
        ocr = Mock(return_value='i')
        self.assertEqual(readStageNumber(digit(1), ocr), 1)
        self.assertEqual(ocr.call_count, 1)

    def test_gray_and_otsu_agree_after_invalid_raw(self):
        ocr = Mock(side_effect=['', '1', 'I'])
        self.assertEqual(readStageNumber(digit(1), ocr), 1)
        self.assertEqual(ocr.call_count, 3)

    def test_disagreement_without_templates_fails(self):
        with self.assertRaises(ValueError):
            readStageNumber(digit(1), Mock(side_effect=['', '1', '2']))

    def test_template_can_corroborate_single_valid_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            for n in (1, 2, 3):
                write_png(Path(tmp) / f'{n}.png', digit(n))
            self.assertEqual(readStageNumber(digit(1), Mock(side_effect=['', '1', '?']), Path(tmp)), 1)
            with self.assertRaises(ValueError):
                readStageNumber(digit(1), Mock(side_effect=['', '2', '?']), Path(tmp))
            with self.assertRaises(ValueError):
                readStageNumber(digit(1), Mock(side_effect=['', '?', '?']), Path(tmp))
            with self.assertRaises(ValueError):
                readStageNumber(digit(1), Mock(side_effect=['', '1', '2']), Path(tmp))

    def test_unicode_template_directory(self):
        with tempfile.TemporaryDirectory(prefix='中文_') as tmp:
            for n in (1, 2, 3):
                write_png(Path(tmp) / f'{n}.png', digit(n))
            self.assertEqual(readStageNumber(digit(1), Mock(side_effect=['', '1', '?']), tmp), 1)

    def test_missing_invalid_or_ambiguous_templates_fail_closed(self):
        def rejected(folder):
            with self.assertRaises(ValueError):
                readStageNumber(digit(1), Mock(side_effect=['', '1', '?']), folder)
        rejected(None)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            rejected(folder / 'missing')
            write_png(folder / '1.png', digit(1))
            write_png(folder / '2.png', digit(2))
            rejected(folder)
            for bad in (np.zeros((10,10,3), np.uint8), np.zeros((23,18,3), np.uint8)):
                write_png(folder / '3.png', bad)
                rejected(folder)
            (folder / '3.png').write_bytes(b'not a PNG')
            rejected(folder)
            (folder / '3.png').write_bytes(b'')
            rejected(folder)
            write_png(folder / '3.png', digit(1))
            rejected(folder)  # tied best scores, insufficient margin

    def test_invalid_crop_rejected_before_ocr(self):
        for image in (np.zeros((0,18,3),np.uint8), np.zeros((23,18),np.uint8)):
            ocr = Mock()
            with self.assertRaises(ValueError):
                readStageNumber(image, ocr)
            ocr.assert_not_called()

    def test_blank_does_not_trigger_fallback(self):
        ocr = Mock(return_value='?')
        with self.assertRaises(ValueError):
            readStageNumber(np.zeros((23,18,3),np.uint8), ocr)
        self.assertEqual(ocr.call_count, 1)


if __name__ == '__main__':
    unittest.main()
