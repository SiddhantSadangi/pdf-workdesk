"""Regressions for GHSA-vxwm-8m4v-3m2w and pypdf 7 page ownership."""

import shutil
import unittest
from contextlib import chdir
from importlib.metadata import version
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import streamlit as st
from packaging.requirements import Requirement
from pypdf import PaperSize, PdfReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from streamlit.testing.v1 import AppTest

from utils import helpers

ROOT = Path(__file__).resolve().parents[1]


class PypdfTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # ReportLab's bundled TrueType font creates a real ToUnicode CMap.
        pdfmetrics.registerFont(TTFont("Vera", "Vera.ttf"))
        buf = BytesIO()
        canvas = Canvas(buf, pagesize=(300, 400))
        for number in (1, 2):
            canvas.setFont("Vera", 14)
            canvas.drawString(30, 60, f"Café {number}")
            canvas.showPage()
        canvas.save()
        cls.pdf = buf.getvalue()

    def test_pypdf_requirement(self):
        lines = (ROOT / "requirements.txt").read_text().splitlines()
        requirement = Requirement(
            next(s for s in lines if s.lower().startswith("pypdf"))
        )
        for old in ("6.21.4", "7.0.0", "7.1.1", "7.4.1"):
            self.assertNotIn(old, requirement.specifier)
        self.assertIn("7.4.2", requirement.specifier)
        self.assertIn("7.4.3", requirement.specifier)  # Allow future patch releases.
        self.assertNotIn("8.0.0", requirement.specifier)
        self.assertIn(version("pypdf"), requirement.specifier)

    def test_cmap_text_extraction(self):
        for mode in ("plain", "layout"):
            with self.subTest(mode=mode):
                reader = PdfReader(BytesIO(self.pdf))
                text = helpers.extract_text(reader, "all", mode)
                self.assertEqual(text.split(), ["Café", "1", "Café", "2"])

    def test_upload_and_resize(self):
        # The app writes previews in the working directory.
        with TemporaryDirectory() as tmp, chdir(tmp):
            shutil.copytree(ROOT / "assets", "assets")
            app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()
            app.file_uploader(key="file_main").upload(
                "test.pdf", self.pdf, "application/pdf"
            ).run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error, [e.value for e in app.error])
            size = next(s for s in app.selectbox if s.label == "New size")
            size.select("A5")
            scale = next(s for s in app.slider if s.label == "Scale content")
            with patch.object(st, "download_button", wraps=st.download_button) as download:
                scale.set_value(0.5).run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error, [e.value for e in app.error])
            self.assertFalse(Path("scaled.pdf").exists())
            scaled = next(
                call.kwargs["data"] for call in download.call_args_list
                if "Download scaled PDF" in call.args[0]
            )
            pages = PdfReader(BytesIO(scaled)).pages
            self.assertEqual(len(pages), 2)
            for number, page in enumerate(pages, 1):
                self.assertEqual(
                    (page.mediabox.width, page.mediabox.height), PaperSize.A5
                )
                self.assertIn(
                    ([0.5, 0, 0, 0.5, 0, 0], b"cm"), page.get_contents().operations
                )
                self.assertIn(f"Café {number}", page.extract_text())

    def test_watermark_preserves_every_page(self):
        result = helpers.watermark_pdf(self.pdf, "DRAFT", 12, "#ff0000", 0.5)
        pages = PdfReader(BytesIO(result)).pages
        self.assertEqual(len(pages), 2)
        for number, page in enumerate(pages, 1):
            text = page.extract_text()
            self.assertIn(f"Café {number}", text)
            self.assertIn("DRAFT", text)
