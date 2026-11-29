import unittest
from types import SimpleNamespace
from unittest.mock import call, patch

import numpy


class AttackSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import fgoKernel
        cls.kernel = fgoKernel

    def test_one_centered_tap_is_enough(self):
        with patch.object(self.kernel.fgoDevice.device, 'touch') as touch, patch.object(
            self.kernel, 'Detect', side_effect=lambda *a: SimpleNamespace(isTurnBegin=lambda: False)
        ):
            self.kernel.openCardSelection()
        touch.assert_called_once_with((1145, 600), 2100)

    def test_missed_attack_tap_retries_only_while_button_visible(self):
        states = iter([True, False])
        with patch.object(self.kernel.fgoDevice.device, 'touch') as touch, patch.object(
            self.kernel, 'Detect',
            side_effect=lambda *a: SimpleNamespace(isTurnBegin=lambda: next(states))
        ):
            self.kernel.openCardSelection()
        self.assertEqual(touch.call_args_list, [
            call((1145, 600), 2100), call((1145, 600), 900)
        ])

    def test_second_retry_can_open_selection(self):
        states = iter([True, True, False])
        with patch.object(self.kernel.fgoDevice.device, 'touch') as touch, patch.object(
            self.kernel, 'Detect',
            side_effect=lambda *a: SimpleNamespace(isTurnBegin=lambda: next(states))
        ):
            self.kernel.openCardSelection()
        self.assertEqual(touch.call_count, 3)

    def test_attack_stays_visible_stops_safely(self):
        states = iter([True, True, True])
        with patch.object(self.kernel.fgoDevice.device, 'touch') as touch, patch.object(
            self.kernel, 'Detect',
            side_effect=lambda *a: SimpleNamespace(isTurnBegin=lambda: next(states))
        ):
            with self.assertRaisesRegex(self.kernel.ScriptStop, 'Attack button'):
                self.kernel.openCardSelection()
        self.assertEqual(touch.call_count, 3)


class CardColorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fgoDetect import XDetectTW
        cls.Detector = XDetectTW
        cls.image = numpy.zeros((720, 1280, 3), dtype=numpy.uint8)

    def test_five_valid_cards_retain_color_order(self):
        colors = [0, 1, 2, 2, 0]
        def choose(self, templates, rect):
            return colors[(rect[0] - 80) // 257]
        detector = self.Detector.__new__(self.Detector)
        detector.im = self.image
        with patch.object(self.Detector, '_select', choose):
            self.assertEqual(detector.getCardColor(), colors)

    def test_unmatched_card_stops_after_thirty_attempts(self):
        calls = []
        def choose(self, templates, rect):
            slot = (rect[0] - 80) // 257
            calls.append(slot)
            return None if slot == 2 else 1
        detector = self.Detector.__new__(self.Detector)
        detector.im = self.image
        with patch.object(self.Detector, '_select', choose), patch.object(
            self.Detector, 'screenshot', staticmethod(lambda: self.image)
        ):
            with self.assertRaisesRegex(ValueError, '3'):
                detector.getCardColor()
        self.assertEqual(len(calls), 150)
        self.assertEqual(calls[:5], [0, 1, 2, 3, 4])


if __name__ == '__main__':
    unittest.main()
