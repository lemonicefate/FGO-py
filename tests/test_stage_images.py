import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy


class RealStageImageTests(unittest.TestCase):
    def test_saved_stage_images(self):
        from fgoDetect import XDetectBase
        from fgoOcr import readStageNumber

        fixtures = Path(__file__).parent / 'fixtures' / 'stage'
        cases = {
            'misread_blue_1_of_1': (1, 1),
            'misread_blue_1_of_2': (1, 2),
            'misread_gray_1_of_2': (1, 2),
            'normal_dark_1_of_1': (1, 1),
            'normal_gray_2_of_2': (2, 2),
            'normal_purple_3_of_3': (3, 3),
            'fallback_blank_1_of_3': (1, 3),
        }
        if not any(fixtures.glob('*.png')):
            self.skipTest('Local game screenshot fixtures not installed; see fixtures/stage/README.md')
        for name, expected in cases.items():
            with self.subTest(image=name):
                data = (fixtures / (name + '.png')).read_bytes()
                crop = cv2.imdecode(numpy.frombuffer(data, numpy.uint8), cv2.IMREAD_COLOR)
                self.assertIsNotNone(crop)
                self.assertEqual(crop.shape, (25, 48, 3))
                frame = numpy.zeros((720, 1280, 3), dtype=numpy.uint8)
                frame[13:38, 884:932] = crop
                # Offline detector: no device connection and no live screenshot retries.
                class SavedFrameDetector(XDetectBase):
                    screenshot = staticmethod(lambda: frame)

                detector = SavedFrameDetector()
                # Exercise the real OCR pipeline without optional calibration files.
                with patch('fgoDetect.readStageNumber', side_effect=lambda image, recognize, _folder: readStageNumber(image, recognize)):
                    self.assertEqual((detector.getStage(), detector.getStageTotal()), expected)


if __name__ == '__main__':
    unittest.main()
