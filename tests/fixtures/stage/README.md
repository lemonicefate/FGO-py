# Real stage OCR fixtures

Lossless 48x25 BGR crops (x=884:932, y=13:38) of original 1280x720 historical Fuse screenshots. Ground truth was read visually from enlarged original stage labels, not inferred from OCR. No resizing or preprocessing in the stored crops. The three `misread` cases originally returned lowercase `i` for the current stage in the installed English OCR engine; controls returned the correct digits. Only the stage-counter region is retained.

| Fixture | Original screenshot | Expected | Raw OCR before normalization |
|---|---|---|---|
| misread_blue_1_of_1 | Fuse_03_2026-11-08_10.28.14.906.png | 1/1 | i/1 |
| misread_blue_1_of_2 | Fuse_09_2026-11-05_10.11.33.326.png | 1/2 | i/2 |
| misread_gray_1_of_2 | Fuse_05_2026-11-05_10.09.22.048.png | 1/2 | i/2 |
| normal_dark_1_of_1 | Fuse_00_2026-11-27_00.23.02.159.png | 1/1 | 1/1 |
| normal_gray_2_of_2 | Fuse_00_2026-11-27_14.32.06.225.png | 2/2 | 2/2 |
| normal_purple_3_of_3 | Fuse_00_2026-11-23_10.32.24.767.png | 3/3 | 3/3 |
| fallback_blank_1_of_3 | Fuse_08_2026-11-12_23.55.41.792.png | 1/3 | empty/3 |

The PNGs are local-only and intentionally excluded from Git because the game art is not covered by the repository code license. To reproduce, use your own 1280x720 captures, visually verify the stage labels and crop losslessly with OpenCV `image[13:38,884:932]`; save the corresponding PNGs with the fixture names above. The original filenames document the local validation run, not downloadable resources. Without PNGs the image test skips explicitly; a partial fixture set fails.

Tests reconstruct the original crop coordinates on an offline frame and call the public detector methods with real OCR, explicitly disabling optional local templates. This covers the known glyph regression, not all possible backgrounds or the entire battle flow.

## Optional local template corroboration

The detector accepts optional local calibration images in the application working directory under `fgoTemp/stageTemplates/current/` and `fgoTemp/stageTemplates/total/`. For each role, supply all three correctly labeled files `1.png`, `2.png`, `3.png` from your own fixed-resolution screenshots. Crop current at `image[14:37,884:902]` (23x18) and total at `image[13:38,912:932]` (25x20). Do not resize. Choose a dark contrasting background where Otsu isolates the white digit. These images are not distributed. Missing, blank or incompatible templates disable template corroboration. A template cannot override a valid raw result, conflicting valid alternatives, or a missing OCR candidate. Otsu mask correlation must be >=0.90 and exceed the runner-up by >=0.20. Stage/total consistency and bounded retries remain in force.

From the FGO-py application directory run `python -m unittest discover -s ../tests -p "test_*.py" -v`.
