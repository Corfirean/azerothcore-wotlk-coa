import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import abi_fingerprint


class AbiFingerprintTests(unittest.TestCase):
    def _write(self, root: pathlib.Path, rel: str, text: str) -> None:
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")

    def _run(self, root: pathlib.Path, out: pathlib.Path) -> tuple[str, int, int]:
        return abi_fingerprint.compute_abi(
            root,
            out,
            platform="Windows-AMD64",
            compiler="MSVC-19.44",
            flags="/O2",
            defines="COA_PLUGIN_HOST",
            exports_gen=root / "tools/plugin-sdk/gen_exports_def.py",
            exports_pinned=root / "src/server/apps/worldserver/Plugins/coa_plugin_exports_pinned.def",
        )

    def test_comments_whitespace_and_leaf_coa_data_do_not_change_fingerprint(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "src"
            out = pathlib.Path(tmp) / "out"
            self._write(root, "tools/plugin-sdk/gen_exports_def.py", "def main(): pass\n")
            self._write(root, "src/server/apps/worldserver/Plugins/coa_plugin_exports_pinned.def", "EXPORTS\n    SHA256\n")
            self._write(
                root,
                "src/server/game/Player.h",
                '#include "AscensionSharedData.h"\nstruct Player { int hp; };\n',
            )
            self._write(root, "src/server/coa/AscensionSharedData.h", "struct SharedData { int x; };\n")
            self._write(root, "src/server/coa/AscensionClassTuningData.h", "inline int kVal = 1;\n")
            self._write(root, "src/server/coa/AscensionLootPolicy.h", "struct LootPolicy { int roll; };\n")

            fp1, included, excluded = self._run(root, out)
            self.assertEqual(included, 2)
            self.assertEqual(excluded, 2)

            self._write(
                root,
                "src/server/game/Player.h",
                '/* block comment */\n#include   "AscensionSharedData.h"\n\nstruct Player {   int hp; // line comment\n};\n',
            )
            self._write(root, "src/server/coa/AscensionClassTuningData.h", "inline int kVal = 999;\n")
            self._write(root, "src/server/coa/AscensionLootPolicy.h", "struct LootPolicy { int roll; int extra; };\n")
            fp2, _, _ = self._run(root, out)
            self.assertEqual(fp1, fp2)

            self._write(root, "src/server/coa/AscensionSharedData.h", "struct SharedData { int x; int y; };\n")
            fp3, _, _ = self._run(root, out)
            self.assertNotEqual(fp1, fp3)

            self._write(
                root,
                "src/server/game/Player.h",
                '#include "AscensionSharedData.h"\nstruct Player { int hp; int mana; };\n',
            )
            fp4, _, _ = self._run(root, out)
            self.assertNotEqual(fp3, fp4)

    def test_strip_preserves_string_literals_with_comment_tokens(self):
        src = 'const char* url = "https://example.com /* keep */"; // drop me\n/* block */\nint x = 1;\n'
        stripped = abi_fingerprint.strip_cpp_comments_and_whitespace(src)
        self.assertIn('https://example.com /* keep */', stripped)
        self.assertNotIn("drop me", stripped)
        self.assertNotIn("block", stripped)

    def test_linux_exports_file_link_and_toolchain_affect_fingerprint(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "src"
            out = pathlib.Path(tmp) / "out"
            self._write(root, "src/server/game/Player.h", "struct Player { int hp; };\n")
            self._write(root, "src/server/apps/worldserver/Plugins/coa_plugin_exports.linux.txt", "_Z3foov\n")
            exports = root / "src/server/apps/worldserver/Plugins/coa_plugin_exports.linux.txt"
            fp_base, _, _ = abi_fingerprint.compute_abi(
                root,
                out,
                platform="Linux-x86_64",
                compiler="Clang-21.1.8",
                flags="-O2",
                defines="COA_PLUGIN_HOST",
                exports_file=exports,
                link="whole-archive=common;shared;database;game;coa",
                toolchain="ghcr.io/corfirean/coa-plugin-builder@sha256:abc",
            )
            abi_text = (out / "coa-plugin-abi-inputs.txt").read_text(encoding="utf-8")
            self.assertIn("link=whole-archive=common;shared;database;game;coa\n", abi_text)
            self.assertIn("toolchain=ghcr.io/corfirean/coa-plugin-builder@sha256:abc\n", abi_text)
            fp_tc2, _, _ = abi_fingerprint.compute_abi(
                root,
                out,
                platform="Linux-x86_64",
                compiler="Clang-21.1.8",
                flags="-O2",
                defines="COA_PLUGIN_HOST",
                exports_file=exports,
                link="whole-archive=common;shared;database;game;coa",
                toolchain="ghcr.io/corfirean/coa-plugin-builder@sha256:def",
            )
            self.assertNotEqual(fp_base, fp_tc2)


if __name__ == "__main__":
    unittest.main()
