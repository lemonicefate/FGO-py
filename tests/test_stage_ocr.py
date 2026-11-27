import unittest
from unittest.mock import patch

import numpy

from fgoOcr import parseStageNumber


class StageNumberParsingTests(unittest.TestCase):
    def test_numeric_stages(self):
        for raw, expected in [('1', 1), ('3', 3), ('12', 12), (' 2 ', 2), ('01', 1)]:
            with self.subTest(raw=raw):
                self.assertEqual(parseStageNumber(raw), expected)

    def test_one_like_ocr_glyphs(self):
        for raw, expected in [('I', 1), ('l', 1), ('|', 1), ('i', 1), ('I2', 12), ('2I', 21), ('i2', 12), ('2i', 21)]:
            with self.subTest(raw=raw):
                self.assertEqual(parseStageNumber(raw), expected)

    def test_ambiguous_or_invalid_strings_fail_closed(self):
        for raw in ['', ' ', '0', 'O', 'foo', '?', '1/3', '1x', '-1', '１２']:
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    parseStageNumber(raw)


class StageDetectorIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Importing the detector initializes the existing FGO-py OCR/image assets.
        from fgoDetect import OCR, XDetectBase
        cls.OCR = OCR
        cls.XDetectBase = XDetectBase
        cls.image = numpy.zeros((720, 1280, 3), dtype=numpy.uint8)

    def test_stage_and_total_use_same_frame_and_separate_crops(self):
        seen = []

        def recognize(crop):
            seen.append(crop.shape)
            return 'I' if crop.shape[:2] == (23, 18) else '3'

        detector = self.XDetectBase.__new__(self.XDetectBase)
        detector.im = self.image
        with patch.object(self.OCR, 'EN', recognize):
            self.assertEqual(detector.getStage(), 1)
            self.assertEqual(detector.getStageTotal(), 3)
        self.assertEqual(seen, [(23, 18, 3), (25, 20, 3)] * 2)

    def test_valid_final_stage_and_multi_digit_total(self):
        detector = self.XDetectBase.__new__(self.XDetectBase)
        detector.im = self.image
        for current, total in [('3', '3'), ('10', '12')]:
            with self.subTest(current=current, total=total):
                def recognize(crop):
                    return current if crop.shape[:2] == (23, 18) else total

                with patch.object(self.OCR, 'EN', recognize):
                    self.assertEqual(detector.getStage(), int(current))
                    self.assertEqual(detector.getStageTotal(), int(total))

    def test_stage_retry_is_bounded(self):
        attempts = []

        def invalid(_crop):
            attempts.append(1)
            return '?'

        detector = self.XDetectBase.__new__(self.XDetectBase)
        detector.im = self.image
        with patch.object(self.OCR, 'EN', invalid), patch.object(
            self.XDetectBase, 'screenshot', staticmethod(lambda: self.image)
        ):
            with self.assertRaises(ValueError):
                detector.getStage()
        self.assertEqual(len(attempts), 12)

    def test_active_fallback_is_bounded_to_twelve_frames(self):
        frame = self.image.copy()
        frame[14:37, 890:895] = 255
        detector = self.XDetectBase.__new__(self.XDetectBase)
        detector.im = frame
        with patch.object(self.OCR, 'EN', return_value='?') as recognize, patch.object(
            self.XDetectBase, 'screenshot', staticmethod(lambda: frame)
        ):
            with self.assertRaises(ValueError):
                detector.getStage()
        self.assertEqual(recognize.call_count, 36)  # raw + gray + Otsu per frame

    def test_stage_17_of_3_is_rejected_and_recovers_on_next_frame(self):
        bad = self.image.copy()
        bad[14, 884, 0] = 1
        good = self.image.copy()
        stage_reads = []

        def recognize(crop):
            if crop.shape[:2] == (23, 18):
                stage_reads.append(crop[0, 0, 0])
                return '17' if crop[0, 0, 0] else '1'
            return '3'

        detector = self.XDetectBase.__new__(self.XDetectBase)
        detector.im = bad
        with patch.object(self.OCR, 'EN', recognize), patch.object(
            self.XDetectBase, 'screenshot', staticmethod(lambda: good)
        ):
            self.assertEqual(detector.getStage(), 1)
        self.assertEqual(stage_reads, [1, 0])

    def test_inconsistent_pair_stops_after_local_limit(self):
        calls = []

        def recognize(crop):
            calls.append(crop.shape)
            return '17' if crop.shape[:2] == (23, 18) else '3'

        detector = self.XDetectBase.__new__(self.XDetectBase)
        detector.im = self.image
        with patch.object(self.OCR, 'EN', recognize), patch.object(
            self.XDetectBase, 'screenshot', staticmethod(lambda: self.image)
        ):
            with self.assertRaisesRegex(ValueError, '17/3'):
                detector.getStage()
        self.assertEqual(len(calls), 24)  # 12 attempts, two counters per frame.

    def test_get_stage_total_rejects_inconsistent_pair(self):
        def recognize(crop):
            return '2' if crop.shape[:2] == (23, 18) else '1'

        detector = self.XDetectBase.__new__(self.XDetectBase)
        detector.im = self.image
        with patch.object(self.OCR, 'EN', recognize), patch.object(
            self.XDetectBase, 'screenshot', staticmethod(lambda: self.image)
        ):
            with self.assertRaisesRegex(ValueError, '2/1'):
                detector.getStageTotal()


if __name__ == '__main__':
    unittest.main()
