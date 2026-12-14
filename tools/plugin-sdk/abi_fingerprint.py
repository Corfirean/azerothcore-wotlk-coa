import argparse
import hashlib
import os
import pathlib
import re
import sys

HEADER_DIRS = (
    "src/common",
    "src/server/shared",
    "src/server/database",
    "src/server/game",
    "src/server/coa",
)

INCLUDE_RE = re.compile(r'^\s*#\s*include\s*[<"]([^>"]+)[>"]', re.MULTILINE)


def strip_cpp_comments_and_whitespace(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    out: list[str] = []
    i = 0
    n = len(text)
    in_string: str | None = None
    in_line_comment = False
    in_block_comment = False

    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""

        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
                out.append("\n")
            i += 1
            continue

        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                out.append(" ")
                i += 2
            else:
                if ch == "\n":
                    out.append("\n")
                i += 1
            continue

        if in_string is not None:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(nxt)
                i += 2
                continue
            if ch == in_string:
                in_string = None
            i += 1
            continue

        if ch in ('"', "'"):
            in_string = ch
            out.append(ch)
            i += 1
            continue

        if ch == "/" and nxt == "/":
            in_line_comment = True
            i += 2
            continue

        if ch == "/" and nxt == "*":
            in_block_comment = True
            i += 2
            continue

        out.append(ch)
        i += 1

    normalized_lines: list[str] = []
    for raw_line in "".join(out).split("\n"):
        collapsed = re.sub(r"[ \t]+", " ", raw_line).strip()
        if collapsed:
            normalized_lines.append(collapsed)

    tokens: list[str] = []
    for line in normalized_lines:
        if line.startswith("#"):
            tokens.append("\n" + line + "\n")
        else:
            tokens.append(line + " ")
    return re.sub(r"[ \t]+", " ", "".join(tokens)).strip()


def is_coa_leaf_candidate(rel_posix: str) -> bool:
    if not rel_posix.startswith("src/server/coa/"):
        return False
    name = pathlib.PurePosixPath(rel_posix).name
    return name.endswith("Data.h") or name.endswith("Policy.h")


def collect_headers(source_root: pathlib.Path) -> list[tuple[str, pathlib.Path]]:
    found: list[tuple[str, pathlib.Path]] = []
    for rel_dir in HEADER_DIRS:
        base = source_root / rel_dir
        if not base.is_dir():
            continue
        for root, _, files in os.walk(base):
            for fname in files:
                if fname.endswith(".h"):
                    full = pathlib.Path(root) / fname
                    rel = full.relative_to(source_root).as_posix()
                    found.append((rel, full))
    found.sort(key=lambda item: item[0])
    return found


def compute_headers_hash(source_root: pathlib.Path) -> tuple[str, int, int]:
    headers = collect_headers(source_root)
    raw_by_rel: dict[str, str] = {}
    for rel, full in headers:
        raw_by_rel[rel] = full.read_text(encoding="utf-8", errors="replace")

    stripped_by_rel: dict[str, str] = {
        rel: strip_cpp_comments_and_whitespace(raw) for rel, raw in raw_by_rel.items()
    }

    included_basenames: set[str] = set()
    for rel, stripped in stripped_by_rel.items():
        if is_coa_leaf_candidate(rel):
            continue
        for inc in INCLUDE_RE.findall(stripped):
            included_basenames.add(pathlib.PurePosixPath(inc.replace("\\", "/")).name)

    digests: list[str] = []
    excluded = 0
    for rel, stripped in stripped_by_rel.items():
        if is_coa_leaf_candidate(rel):
            name = pathlib.PurePosixPath(rel).name
            if name not in included_basenames:
                excluded += 1
                continue
        header_digest = hashlib.sha256(stripped.encode("utf-8")).hexdigest()
        digests.append(f"{rel}={header_digest}\n")

    headers_hash = hashlib.sha256("".join(digests).encode("utf-8")).hexdigest()
    return headers_hash, len(digests), excluded


def lf_text(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")


def write_if_changed(path: pathlib.Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and path.read_text(encoding="utf-8") == content:
        return
    path.write_text(content, encoding="utf-8", newline="\n")


def compute_abi(
    source_root: pathlib.Path,
    out_dir: pathlib.Path,
    platform: str,
    compiler: str,
    flags: str,
    defines: str,
    exports_gen: pathlib.Path | None = None,
    exports_pinned: pathlib.Path | None = None,
    exports_file: pathlib.Path | None = None,
    link: str = "",
    toolchain: str = "",
) -> tuple[str, int, int]:
    headers_hash, included_count, excluded_count = compute_headers_hash(source_root)
    if exports_file is not None:
        exports_payload = lf_text(exports_file)
    elif exports_gen is not None and exports_pinned is not None:
        exports_payload = lf_text(exports_gen) + "\n" + lf_text(exports_pinned)
    else:
        raise ValueError("Either --exports-file or both --exports-gen and --exports-pinned must be provided.")
    exports_hash = hashlib.sha256(exports_payload.encode("utf-8")).hexdigest()

    abi_inputs = (
        f"pluginApi=1\n"
        f"platform={platform}\n"
        f"compiler={compiler}\n"
        f"flags={flags}\n"
        f"defines={defines}\n"
        f"features=MOD_PLAYERBOTS\n"
        f"headers={headers_hash}\n"
        f"exports={exports_hash}\n"
    )
    if link or toolchain:
        abi_inputs += f"link={link}\ntoolchain={toolchain}\n"
    fingerprint = hashlib.sha256(abi_inputs.encode("utf-8")).hexdigest()

    out_dir.mkdir(parents=True, exist_ok=True)
    write_if_changed(out_dir / "coa-plugin-abi-inputs.txt", abi_inputs + f"fingerprint={fingerprint}\n")
    write_if_changed(
        out_dir / "CoaPluginAbi.h",
        f'#pragma once\n#define COA_PLUGIN_ABI_FINGERPRINT "{fingerprint}"\n',
    )
    return fingerprint, included_count, excluded_count


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=pathlib.Path)
    parser.add_argument("--out-dir", required=True, type=pathlib.Path)
    parser.add_argument("--platform", required=True)
    parser.add_argument("--compiler", required=True)
    parser.add_argument("--flags", default="")
    parser.add_argument("--defines", default="")
    parser.add_argument("--exports-gen", type=pathlib.Path)
    parser.add_argument("--exports-pinned", type=pathlib.Path)
    parser.add_argument("--exports-file", type=pathlib.Path)
    parser.add_argument("--link", default="")
    parser.add_argument("--toolchain", default="")
    args = parser.parse_args(argv)

    fingerprint, _, _ = compute_abi(
        args.source,
        args.out_dir,
        args.platform,
        args.compiler,
        args.flags,
        args.defines,
        exports_gen=args.exports_gen,
        exports_pinned=args.exports_pinned,
        exports_file=args.exports_file,
        link=args.link,
        toolchain=args.toolchain,
    )
    print(fingerprint)
    return 0


if __name__ == "__main__":
    sys.exit(main())
