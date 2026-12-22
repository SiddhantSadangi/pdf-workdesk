"""Regression coverage for GHSA-rr9w-vmjp-9cg9."""
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from packaging.requirements import Requirement
from PIL import Image, TiffImagePlugin
from pypdf import PdfReader

from utils import helpers


class PillowTests(unittest.TestCase):
    def test_pillow_constraint_allows_security_updates(self):
        manifest = Path(__file__).resolve().parents[1] / "requirements.txt"
        line = next(
            s for s in manifest.read_text().splitlines()
            if s.lower().startswith("pillow")
        )
        versions = Requirement(line).specifier
        self.assertNotIn("12.3.0", versions)
        self.assertIn("13.0.1", versions)  # Hypothetical patch release.
        self.assertIn("13.1.0", versions)
        self.assertNotIn("14.0.0", versions)

    def test_integer_tiff_rejected_before_decode(self):
        stamp = BytesIO()
        Image.new("I", (2, 2), 42).save(stamp, "TIFF")
        stamp.seek(0)
        with patch.object(
            TiffImagePlugin.TiffImageFile, "load", side_effect=AssertionError("Decoded TIFF")
        ):
            with self.assertRaisesRegex(ValueError, "mode I"):
                helpers.image_to_pdf(stamp)

    @patch("PIL._imagingmath.binop", side_effect=AssertionError("Used ImageMath"))
    def test_pdf_image_round_trip_without_imagemath(self, binop):
        stamp = BytesIO()
        Image.new("RGB", (16, 12), "blue").save(stamp, "PNG")
        stamp.seek(0)
        reader = helpers.image_to_pdf(stamp)
        pdf = helpers.reduce_image_quality(
            reader.stream.getvalue(), quality=60, password=""
        )
        for document in (reader, PdfReader(BytesIO(pdf))):
            images = helpers.extract_images(document)
            self.assertEqual(len(images), 1)
            with Image.open(BytesIO(next(iter(images)))) as image:
                image.load()
                self.assertEqual(image.size, (16, 12))
        binop.assert_not_called()
