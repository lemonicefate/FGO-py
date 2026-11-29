"""Verify the locked uv environment has exactly one supported cv2 provider."""
from importlib import metadata

import airtest
import cv2
import numpy
import pponnxcr


def main():
    providers = sorted((d.metadata["Name"].lower().replace("_", "-"), d.version)
                       for d in metadata.distributions()
                       if d.metadata["Name"].lower().replace("_", "-") in {
                           "opencv-python", "opencv-python-headless",
                           "opencv-contrib-python", "opencv-contrib-python-headless"})
    expected = [("opencv-contrib-python", "4.11.0.86")]
    if providers != expected or cv2.__version__ != "4.11.0":
        raise SystemExit(f"Unexpected cv2 providers: {providers}; cv2={cv2.__version__}")
    if numpy.__version__ != "1.26.3":
        raise SystemExit(f"Unexpected NumPy: {numpy.__version__}")
    # Exercise image codec and masked matching used by the game detector.
    image = numpy.arange(32 * 32 * 3, dtype=numpy.uint8).reshape(32, 32, 3)
    template = image[8:16, 9:17].copy()
    mask = numpy.full(template.shape[:2], 255, dtype=numpy.uint8)
    ok, encoded = cv2.imencode(".png", image)
    if not ok or not numpy.array_equal(cv2.imdecode(encoded, cv2.IMREAD_COLOR), image):
        raise SystemExit("PNG roundtrip failed")
    scores = cv2.matchTemplate(image, template, cv2.TM_SQDIFF_NORMED, mask=mask)
    if not numpy.isfinite(scores[8, 9]) or abs(float(scores[8, 9])) > 1e-5:
        raise SystemExit("Masked image matching failed")
    print(f"Single cv2 provider verified: {providers[0]}; NumPy {numpy.__version__}")


if __name__ == "__main__":
    main()
