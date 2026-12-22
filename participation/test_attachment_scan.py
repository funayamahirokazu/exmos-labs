import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import attachment_scan as S

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
PDF = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n%%EOF"

class TestAttachmentScan(unittest.TestCase):
    def ok(self, name, data):
        self.assertEqual(S.validate_attachment(name, data),
                         os.path.splitext(name)[1].lower())
    def ng(self, name, data):
        with self.assertRaises(S.AttachmentRejected):
            S.validate_attachment(name, data)

    def test_valid_files(self):
        self.ok("a.png", PNG)
        self.ok("a.jpg", b"\xff\xd8\xff\xe0" + b"\x00" * 16)
        self.ok("a.gif", b"GIF89a" + b"\x00" * 16)
        self.ok("a.pdf", PDF)
        self.ok("a.txt", "証拠メモ\n".encode())
        self.ok("a.md", b"# title\nplain text\n")

    def test_executable_and_archive_rejected(self):
        self.ng("a.png", b"MZ\x90\x00" + b"\x00" * 32)          # PE disguised
        self.ng("a.txt", b"\x7fELF" + b"\x00" * 32)             # ELF
        self.ng("a.md", b"#!/bin/sh\nrm -rf /\n")                # shebang
        self.ng("a.png", b"PK\x03\x04" + b"\x00" * 32)          # ZIP polyglot head

    def test_embedded_script_rejected(self):
        self.ng("a.txt", b"<script>alert(1)</script>")
        self.ng("a.md", b"[x](javascript:alert(1))")
        self.ng("a.txt", b"<?php system($_GET['c']); ?>")
        self.ng("a.gif", b"GIF89a<html><script>alert(1)</script>")
        self.ng("a.txt", b'<svg onload="alert(1)">')

    def test_active_pdf_rejected(self):
        self.ng("a.pdf", b"%PDF-1.4\n<</OpenAction<</S/JavaScript/JS(app.alert())>>>>\n%%EOF")
        self.ng("a.pdf", b"%PDF-1.4\n<</EmbeddedFile true>>\n%%EOF")
        self.ng("a.pdf", b"%PDF-1.4\nno eof marker here")

    def test_type_mismatch_and_limits(self):
        self.ng("a.png", b"not a png at all")
        self.ng("a.exe", PNG)
        self.ng("a.svg", b"<svg></svg>")
        self.ng("a.txt", b"\xff\xfe invalid utf8")
        self.ng("a.txt", b"has\x00nul")
        self.ng("a.png", PNG + b"\x00" * S.MAX_SIZE)

    def test_clamav_fail_closed_when_enabled_but_missing(self):
        os.environ["EXMOS_CLAMAV"] = "1"
        os.environ["EXMOS_CLAMSCAN"] = "/nonexistent/clamscan"
        try:
            self.ng("a.png", PNG)
        finally:
            del os.environ["EXMOS_CLAMAV"], os.environ["EXMOS_CLAMSCAN"]

if __name__ == "__main__":
    unittest.main()
