"""python -I test_export_sdk.py: which OpenSSL libraries the Windows SDK takes."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import export_sdk  # noqa: E402


class OpenSslImportLibs(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def lib(self, name, content):
        path = os.path.join(self.dir.name, name)
        with open(path, 'wb') as f:
            f.write(content)
        return path.replace('\\', '/')

    def test_both_import_libraries_are_taken_from_the_cache(self):
        crypto = self.lib('libcrypto.lib', b'\0libcrypto-3-x64.dll\0')
        ssl = self.lib('libssl.lib', b'\0libssl-3-x64.dll\0')
        cache = f'OPENSSL_CRYPTO_LIBRARY:FILEPATH={crypto}\nSSL_EAY_RELEASE:FILEPATH={ssl}\nX:STRING=1\n'
        self.assertEqual(export_sdk.openssl_import_libs(cache), [ssl, crypto])

    def test_a_static_library_is_refused(self):
        crypto = self.lib('libcrypto.lib', b'\0libcrypto-3-x64.dll\0')
        ssl = self.lib('libssl.lib', b'object code')
        with self.assertRaises(SystemExit):
            export_sdk.openssl_import_libs(f'A:FILEPATH={crypto}\nB:FILEPATH={ssl}\n')

    def test_a_missing_library_is_refused(self):
        with self.assertRaises(SystemExit):
            export_sdk.openssl_import_libs('')


if __name__ == '__main__':
    unittest.main()
