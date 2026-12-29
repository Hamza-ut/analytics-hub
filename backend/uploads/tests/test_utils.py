from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase

from uploads.utils import (
    allowed_extension_and_size_check,
    get_file_extension,
    human_readable_size,
)


class TestAllowedExtensionAndSizeCheck(SimpleTestCase):
    """uploads/utils.py: always returns (ok, code, message)"""

    def test_valid_file(self):
        fake = SimpleUploadedFile("data.csv", b"a,b\n")
        self.assertEqual(allowed_extension_and_size_check(fake), (True, None, None))

    def test_too_large(self):
        # max_size=3 so a 4-byte file is "too large" (no need for a real 10 GB file)
        fake = SimpleUploadedFile("data.csv", b"a,b\n")
        ok, code, _ = allowed_extension_and_size_check(fake, max_size=3)
        self.assertFalse(ok)
        self.assertEqual(code, "file_too_large")

    def test_invalid_extension(self):
        fake = SimpleUploadedFile("data.xlsx", b"a,b\n")
        ok, code, _ = allowed_extension_and_size_check(fake)
        self.assertFalse(ok)
        self.assertEqual(code, "invalid_extension")


class TestGetFileExtension(SimpleTestCase):
    def test_simple(self):
        self.assertEqual(get_file_extension(SimpleUploadedFile("a.CSV", b"")), "csv")

    def test_double_gz(self):
        self.assertEqual(get_file_extension(SimpleUploadedFile("r.fastq.gz", b"")), "fastq.gz")


class TestHumanReadableSize(SimpleTestCase):
    def test_zero_uses_same_format(self):
        self.assertEqual(human_readable_size(0), "0.00 B")

    def test_gigabytes(self):
        self.assertEqual(human_readable_size(10 * 1024**3), "10.00 GB")
