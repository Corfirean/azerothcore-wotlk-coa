import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

HEADER_EXT = ('.h', '.hpp', '.hh', '.inl', '.ipp', '.tcc')


def norm(p):
    return os.path.normcase(os.path.normpath(p))


def ninja_unescape(s):
    return s.replace('$:', ':').replace('$ ', ' ').replace('$$', '$')


def module_compile_vars(build_dir):
    text = open(os.path.join(build_dir, 'build.ninja'), encoding='utf-8', errors='replace').read()
    for block in text.split('\nbuild '):
        head = block.split('\n', 1)[0]
        if 'modules.dir' in head and head.split(':')[0].endswith(('.cpp.obj', '.cpp.o')) and 'CXX_COMPILER' in head:
            vars_ = {}
            for line in block.split('\n')[1:]:
                m = re.match(r'\s+(\w+) = (.*)', line)
                if m:
                    vars_[m.group(1)] = ninja_unescape(m.group(2))
                elif line and not line.startswith(' '):
                    break
            if 'INCLUDES' in vars_:
                return head, vars_
    raise SystemExit('no modules translation unit found in build.ninja')


def split_args(s):
    out, cur, quoted = [], '', False
    s = s.replace('\\"', '\x01')
    for ch in s:
        if ch == '\x01':
            cur += '"'
            quoted = not quoted
        elif ch == '"':
            quoted = not quoted
        elif ch == ' ' and not quoted:
            if cur:
                out.append(cur)
            cur = ''
        else:
            cur += ch
    if cur:
        out.append(cur)
    return out


def copy_headers(src, dst, recursive):
    count = 0
    if recursive:
        walk_from = src
        if os.path.isfile(os.path.join(src, 'boost', 'version.hpp')) and os.path.isdir(os.path.join(src, 'libs')):
            walk_from = os.path.join(src, 'boost')
        for root, _, files in os.walk(walk_from):
            for f in files:
                rel = os.path.relpath(os.path.join(root, f), src)
                in_boost = rel.replace('\\', '/').startswith('boost/')
                if f.lower().endswith(HEADER_EXT) or (in_boost and '.' not in f):
                    os.makedirs(os.path.dirname(os.path.join(dst, rel)), exist_ok=True)
                    shutil.copy2(os.path.join(root, f), os.path.join(dst, rel))
                    count += 1
    else:
        os.makedirs(dst, exist_ok=True)
        for f in os.listdir(src):
            p = os.path.join(src, f)
            if os.path.isfile(p) and f.lower().endswith(HEADER_EXT):
                shutil.copy2(p, os.path.join(dst, f))
                count += 1
    return count


def find_file(build, names):
    for root, _, files in os.walk(build):
        for name in names:
            if name in files and os.path.isfile(os.path.join(root, name)):
                return os.path.join(root, name)
    return None


def openssl_import_libs(cache_text):
    """libssl.lib and libcrypto.lib the host was configured with, from CMakeCache.txt. Only import libraries:
    a plugin has to use the OpenSSL DLLs beside worldserver.exe, not a second copy linked into itself."""
    found = {}
    for value in re.findall(r'^[A-Z_]+:FILEPATH=(.+)$', cache_text, re.M):
        name = os.path.basename(value.strip().replace('\\', '/')).lower()
        if name in ('libssl.lib', 'libcrypto.lib') and os.path.isfile(value.strip()):
            found.setdefault(name, value.strip())
    for name in ('libssl.lib', 'libcrypto.lib'):
        if name not in found:
            raise SystemExit('missing OpenSSL import library ' + name)
        with open(found[name], 'rb') as f:
            if not re.search(rb'lib(ssl|crypto)-[0-9][^\0]*\.dll', f.read()):
                raise SystemExit(found[name] + ' is not an import library')
    return [found['libssl.lib'], found['libcrypto.lib']]


def clean_linux_flags(raw_flags):
    flags, skip_next = [], False
    for f in raw_flags:
        if skip_next:
            skip_next = False
            continue
        if f in ('-MD', '-MMD', '-fPIE', '-pie', '-Winvalid-pch', '-fpch-instantiate-templates'):
            continue
        if f in ('-MT', '-MF', '-MQ', '-o', '-include', '-include-pch'):
            skip_next = True
            continue
        if f == '-Xclang':
            skip_next = True
            continue
        flags.append(f)
    return flags


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('source')
    ap.add_argument('build')
    ap.add_argument('sdk')
    ap.add_argument('--toolchain-image', default=os.environ.get('COA_TOOLCHAIN_IMAGE', ''),
                    help='Linux: the plugin builder image (name@sha256:...) the host was built in')
    a = ap.parse_args()
    source, build, sdk = (os.path.abspath(p) for p in (a.source, a.build, a.sdk))
    linux = sys.platform.startswith('linux')
    if os.path.exists(sdk):
        shutil.rmtree(sdk)
    os.makedirs(sdk)

    head, v = module_compile_vars(build)
    includes = [a[2:] for a in split_args(v['INCLUDES']) if a.startswith(('-I', '/I'))]
    includes += [a for a in split_args(v['INCLUDES']) if not a.startswith(('-I', '/I', '-external', '-isystem'))]
    externals = []
    args = split_args(v['INCLUDES'])
    for i, arg in enumerate(args):
        for opt in ('-external:I', '/external:I', '-isystem'):
            if arg == opt and i + 1 < len(args):
                externals.append(args[i + 1])
            elif arg.startswith(opt) and len(arg) > len(opt):
                externals.append(arg[len(opt):])
    includes = [p for p in includes if os.path.isdir(p)] + [p for p in externals if os.path.isdir(p)]
    if linux:
        includes = [p for p in includes if not norm(p).startswith('/usr/')]

    sdk_includes, header_count, seen = [], 0, set()
    src_root = norm(os.path.join(source, 'src'))
    for n, inc in enumerate(includes):
        key = norm(inc)
        if key in seen or key.startswith(norm(os.path.join(source, 'modules'))):
            continue
        seen.add(key)
        if key.startswith(src_root):
            rel = os.path.relpath(inc, source)
            dst = os.path.join(sdk, 'include', 'core', rel)
            header_count += copy_headers(inc, dst, recursive=False)
        elif key.startswith(norm(build)):
            rel = os.path.relpath(inc, build)
            dst = os.path.join(sdk, 'include', 'generated', rel)
            header_count += copy_headers(inc, dst, recursive=False)
        else:
            rel = 'x%d' % n
            if key.startswith(norm(source)):
                rel = os.path.join('deps', os.path.relpath(inc, source))
            dst = os.path.join(sdk, 'include', rel)
            header_count += copy_headers(inc, dst, recursive=True)
        if os.path.isdir(dst):
            sdk_includes.append(os.path.relpath(dst, sdk).replace('\\', '/'))

    defines = [d[2:] for d in split_args(v.get('DEFINES', '')) if d.startswith(('-D', '/D'))]
    defines = [d for d in defines if not d.startswith(('ACORE_API_EXPORT_', '_CONF_DIR'))] + ['COA_PLUGIN_SDK', 'BOOST_ALL_NO_LIB']
    raw_flags = split_args(v.get('FLAGS', ''))
    flags = []
    skip_next = False
    for f in ([] if linux else raw_flags):
        if skip_next:
            skip_next = False
            continue
        if f.startswith(('/Fd', '/Fo', '/FS', '-Fd', '-Fo', '/Yu', '-Yu', '/Fp', '-Fp')):
            continue
        if f in ('/FI', '-FI'):
            skip_next = True
            continue
        if f.startswith(('/FI', '-FI')) and 'cmake_pch' in f:
            continue
        flags.append(f)
    flags = ['/Z7' if f in ('/Zi', '-Zi') else f for f in flags]
    if linux:
        flags = clean_linux_flags(raw_flags)

    os.makedirs(os.path.join(sdk, 'lib'))
    libs = []
    extra = {}
    if linux:
        if not a.toolchain_image:
            raise SystemExit('Linux SDK needs --toolchain-image (the plugin builder image reference)')
        host = find_file(build, ['worldserver'])
        if not host:
            raise SystemExit('missing worldserver')
        names = subprocess.run(['nm', '-D', '--defined-only', '--format=just-symbols', host],
                               check=True, capture_output=True, text=True).stdout.split()
        exports = os.path.join(sdk, 'lib', 'host-exports.txt')
        with open(exports, 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(sorted(set(names))) + '\n')
        extra = {
            'platform': 'linux-x86_64',
            'builderImage': a.toolchain_image,
            'hostExports': 'lib/host-exports.txt',
            'hostExportsCount': len(set(names)),
            'hostExportsSha256': hashlib.sha256(open(exports, 'rb').read()).hexdigest(),
        }
    else:
        for name in ('worldserver.lib', 'fmt.lib'):
            found = find_file(build, [name])
            if not found:
                raise SystemExit('missing ' + name)
            shutil.copy2(found, os.path.join(sdk, 'lib', name))
            libs.append('lib/' + name)
        with open(os.path.join(build, 'CMakeCache.txt'), encoding='utf-8', errors='replace') as f:
            for found in openssl_import_libs(f.read()):
                shutil.copy2(found, os.path.join(sdk, 'lib', os.path.basename(found).lower()))
        extra = {
            'platform': 'windows-x86_64',
            'worldserverLibSha256': hashlib.sha256(open(os.path.join(sdk, 'lib', 'worldserver.lib'), 'rb').read()).hexdigest(),
        }

    abi_dir = os.path.join(build, 'coa_plugin')
    abi_inputs = open(os.path.join(abi_dir, 'coa-plugin-abi-inputs.txt'), encoding='utf-8').read()
    fingerprint = re.search(r'fingerprint=([0-9a-f]{64})', abi_inputs).group(1)
    shutil.copy2(os.path.join(abi_dir, 'coa-plugin-abi-inputs.txt'), os.path.join(sdk, 'coa-plugin-abi-inputs.txt'))

    def cm(items):
        return ';'.join(i.replace('\\', '/').replace(';', '\\;').replace('"', '\\"') for i in items)

    os.makedirs(os.path.join(sdk, 'cmake'))
    with open(os.path.join(sdk, 'cmake', 'CoAPluginSDKConfig.cmake'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('# Generated by export_sdk.py. Host ABI fingerprint: %s\n' % fingerprint)
        f.write('get_filename_component(COA_SDK_ROOT "${CMAKE_CURRENT_LIST_DIR}/.." ABSOLUTE)\n')
        f.write('set(COA_PLUGIN_ABI_FINGERPRINT "%s")\n' % fingerprint)
        f.write('if(NOT TARGET CoA::PluginSDK)\n')
        f.write('  add_library(CoA::PluginSDK INTERFACE IMPORTED)\n')
        f.write('  set(_coa_inc "")\n  foreach(_d %s)\n    list(APPEND _coa_inc "${COA_SDK_ROOT}/${_d}")\n  endforeach()\n'
                % ' '.join('"%s"' % i for i in sdk_includes))
        f.write('  set(_coa_libs "")\n  foreach(_l %s)\n    list(APPEND _coa_libs "${COA_SDK_ROOT}/${_l}")\n  endforeach()\n'
                % ' '.join('"%s"' % l for l in libs))
        f.write('  set_target_properties(CoA::PluginSDK PROPERTIES\n')
        f.write('    INTERFACE_INCLUDE_DIRECTORIES "${_coa_inc}"\n')
        f.write('    INTERFACE_COMPILE_DEFINITIONS "%s"\n' % cm(defines))
        f.write('    INTERFACE_COMPILE_OPTIONS "%s"\n' % cm(flags))
        f.write('    INTERFACE_LINK_LIBRARIES "${_coa_libs}")\n')
        f.write('endif()\n')
        if not linux:
            # For plugins that need TLS. The build image provides the same package on Linux.
            f.write('if(NOT TARGET CoA::OpenSSL)\n')
            f.write('  add_library(CoA::OpenSSL INTERFACE IMPORTED)\n')
            f.write('  set_target_properties(CoA::OpenSSL PROPERTIES INTERFACE_LINK_LIBRARIES\n')
            f.write('    "${COA_SDK_ROOT}/lib/libssl.lib;${COA_SDK_ROOT}/lib/libcrypto.lib")\n')
            f.write('endif()\n')
        f.write('function(coa_add_plugin name)\n')
        f.write('  add_library(${name} SHARED ${ARGN})\n')
        f.write('  target_link_libraries(${name} PRIVATE CoA::PluginSDK)\n')
        f.write('  if(MSVC)\n')
        f.write('    set_target_properties(${name} PROPERTIES MSVC_RUNTIME_LIBRARY MultiThreadedDLL)\n')
        f.write('    target_link_options(${name} PRIVATE "/MAP")\n')
        f.write('  else()\n')
        f.write('    set_target_properties(${name} PROPERTIES POSITION_INDEPENDENT_CODE ON CXX_VISIBILITY_PRESET default\n')
        f.write('      PREFIX "" SKIP_BUILD_RPATH ON INSTALL_RPATH "")\n')
        f.write('    target_link_options(${name} PRIVATE "LINKER:-z,now" "LINKER:-z,noexecstack" "LINKER:--as-needed")\n')
        f.write('  endif()\n')
        f.write('endfunction()\n')

    sdk_json = {
        'schema': 1,
        'abiFingerprint': fingerprint,
        'abiInputs': abi_inputs.strip().split('\n'),
        'sourceTu': head.split(':')[0],
        'includeDirs': len(sdk_includes),
        'headers': header_count,
        'defines': defines,
        'flags': flags,
        'libs': libs,
    }
    sdk_json.update(extra)
    json.dump(sdk_json, open(os.path.join(sdk, 'sdk.json'), 'w', encoding='utf-8'), indent=2)
    size = sum(os.path.getsize(os.path.join(r, x)) for r, _, fs in os.walk(sdk) for x in fs)
    print('SDK %s: %d include dirs, %d headers, %.1f MB, fingerprint %s' % (sdk, len(sdk_includes), header_count, size / 1e6, fingerprint))


if __name__ == '__main__':
    main()
