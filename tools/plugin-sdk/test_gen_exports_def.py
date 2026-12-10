import os
import pathlib
import struct
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import gen_exports_def


def build_coff_archive(symbols: list[str]) -> bytes:
    encoded = b"".join(s.encode("ascii") + b"\x00" for s in symbols)
    body = struct.pack(">I", len(symbols)) + (b"\x00\x00\x00\x00" * len(symbols)) + encoded
    if len(body) % 2:
        body += b"\x00"
    header = (
        f"{'/':<16}"
        f"{'0':<12}"
        f"{'0':<6}"
        f"{'0':<6}"
        f"{'0':<8}"
        f"{len(body):<10}"
        f"`\n"
    ).encode("ascii")
    return b"!<arch>\n" + header + body


class GenExportsDefTests(unittest.TestCase):
    def test_should_export_filters_non_api_and_keeps_templated_params(self):
        self.assertTrue(gen_exports_def.should_export("?Foo@Bar@@QEAAXXZ", "game"))
        self.assertTrue(
            gen_exports_def.should_export(
                "??0AccountScript@@IEAA@PEBDV?$vector@GV?$allocator@G@std@@@std@@@Z",
                "game",
            )
        )
        self.assertFalse(gen_exports_def.should_export("??$GetData@H@Field@@AEBAHXZ", "database"))
        self.assertFalse(gen_exports_def.should_export("??0?$GenericHash@X@@QEAA@XZ", "common"))
        self.assertFalse(gen_exports_def.should_export("?g_foo@@3HA", "game"))
        self.assertFalse(gen_exports_def.should_export("??_7Player@@6B@", "game"))
        self.assertFalse(gen_exports_def.should_export("??_R0?AVPlayer@@@8", "game"))
        self.assertFalse(gen_exports_def.should_export("??R<lambda_1>@Foo@@QEBAXXZ", "game"))
        self.assertFalse(gen_exports_def.should_export("?s_init@?1??Foo@@YAHXZ@4HA", "game"))
        self.assertFalse(gen_exports_def.should_export("?format@fmt@@YAXXZ", "common"))
        self.assertFalse(gen_exports_def.should_export("?assign@string@std@@QEAAXXZ", "game"))

    def test_g3dlib_math_allowlist(self):
        self.assertTrue(gen_exports_def.should_export("?zero@Vector3@G3D@@SAAEBV12@XZ", "g3dlib"))
        self.assertTrue(
            gen_exports_def.should_export("?fromAxisAngleRotation@Quat@G3D@@SA?AV12@AEBVVector3@2@M@Z", "g3dlib")
        )
        self.assertFalse(gen_exports_def.should_export("?load@Image@G3D@@QEAAXXZ", "g3dlib"))
        self.assertFalse(gen_exports_def.should_export("?read@BinaryInput@G3D@@QEAAXXZ", "g3dlib"))

    def test_generate_merges_pinned_dedups_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            lib = root / "game.lib"
            pinned = root / "pinned.def"
            out = root / "generated.def"
            lib.write_bytes(
                build_coff_archive(
                    [
                        "?Foo@Bar@@QEAAXXZ",
                        "?g_data@@3HA",
                        "??$GetData@H@Field@@AEBAHXZ",
                    ]
                )
            )
            pinned.write_text(
                "; comment\nEXPORTS\n    SHA256\n    ?Foo@Bar@@QEAAXXZ\n    ??$GetData@H@Field@@AEBAHXZ\n",
                encoding="utf-8",
            )
            exports = gen_exports_def.generate_exports([lib], pinned_path=pinned, max_exports=10)
            self.assertEqual(
                exports,
                ["??$GetData@H@Field@@AEBAHXZ", "?Foo@Bar@@QEAAXXZ", "SHA256"],
            )
            self.assertTrue(gen_exports_def.write_def_if_changed(out, exports))
            mtime1 = out.stat().st_mtime_ns
            time.sleep(0.02)
            self.assertFalse(gen_exports_def.write_def_if_changed(out, exports))
            self.assertEqual(out.stat().st_mtime_ns, mtime1)

    def test_max_exports_ceiling_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            lib = root / "game.lib"
            lib.write_bytes(build_coff_archive([f"?Fn{i}@Bar@@QEAAXXZ" for i in range(5)]))
            with self.assertRaises(RuntimeError):
                gen_exports_def.generate_exports([lib], max_exports=4)


if __name__ == "__main__":
    unittest.main()
