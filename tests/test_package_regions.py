"""Known client package IDs map to their game regions."""
import unittest

from fgoConst import PACKAGE_TO_REGION


class PackageRegionTests(unittest.TestCase):
    def test_tw_google_play_and_mycard_use_same_region(self):
        self.assertEqual(PACKAGE_TO_REGION['com.xiaomeng.fategrandorder'], 'TW')
        self.assertEqual(PACKAGE_TO_REGION['com.komoe.fgomycard'], 'TW')


if __name__ == '__main__':
    unittest.main()
