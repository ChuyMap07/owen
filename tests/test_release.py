"""Requisitos de publicación: licencia, aviso de privacidad y verificador del repositorio oficial."""

import configparser
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from package import check_official  # noqa: E402


def _meta(**over):
    meta = configparser.ConfigParser()
    meta.read(os.path.join(ROOT, "copiloto", "metadata.txt"), encoding="utf-8")
    for k, v in over.items():
        meta["general"][k] = v
    return meta


class ReleaseTest(unittest.TestCase):
    def test_license_and_privacy_files(self):
        with open(os.path.join(ROOT, "copiloto", "LICENSE"), encoding="utf-8") as fh:
            self.assertIn("GNU GENERAL PUBLIC LICENSE", fh.read(200))
        with open(os.path.join(ROOT, "copiloto", "PRIVACIDAD.md"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("No envía tus datos", text)
        self.assertIn("SHA-256", text)

    def test_check_official(self):
        names = ["copiloto/metadata.txt", "copiloto/LICENSE", "copiloto/plugin.py"]
        ok = check_official(_meta(email="autor@correo.mx"), names)
        self.assertEqual(ok, [])
        self.assertTrue(any("correo" in p for p in check_official(_meta(email="noreply@example.com"), names)))
        self.assertTrue(any("LICENSE" in p for p in check_official(_meta(email="a@b.mx"), names[:1])))
        bad = check_official(_meta(email="a@b.mx"), names + ["copiloto/bundled/llama-server.exe",
                                                             "copiloto/core/__pycache__/x.pyc"])
        self.assertTrue(any("no permitidos" in p for p in bad))
        self.assertTrue(any("author" in p for p in check_official(_meta(email="a@b.mx", author=""), names)))


if __name__ == "__main__":
    unittest.main()
