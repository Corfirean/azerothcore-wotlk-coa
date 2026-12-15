import ast
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = {'.mpq', '.dbc', '.wtf', '.wdb', '.pdb', '.dmp', '.pfx', '.pem'}
PATTERN = re.compile(rb'(?:github_pat_|gh[pousr]_|sk-proj-)[A-Za-z0-9_]{20,}')
ACCOUNT = re.compile(rb'(?i)WTF[/\\]+Account[/\\]+[^/\\\s"\x27]+@')
CLIENT_DIRECTORIES = {'client', 'client-addons', 'client-art', 'interface', 'framexml'}
CLIENT_EXTENSIONS = {'.blp', '.toc', '.m2', '.skin', '.anim', '.wmo', '.adt', '.wdt'}
CLIENT_TOOL = re.compile(r'(?i)client.*(?:patch|packag|build)|(?:patch|packag|build|make).*client')
BLP_READER = re.compile(r'(?i)inspect|read|view|dump|info')
BLP_WRITER = re.compile(r'(?i)conv|build|make|packag|encod|writ|export|creat|generat|save|2blp|blp2[a-z]|to_?blp')
CLIENT_TOOL_SUFFIXES = {'.py', '.sh', '.ps1', '.bat', '.cmd', '.js', '.ts'}
CLIENT_LEFTOVERS = frozenset()
SYNTAX_EXCEPTIONS = {
    '.devcontainer/devcontainer.json': 'Upstream JSON-with-comments configuration',
    '.vscode/extensions.json': 'Upstream JSON-with-comments configuration',
    '.vscode/settings.json': 'Upstream JSON-with-comments configuration',
    'deps/libmpq/bindings/python/mpq.py': 'Preserved upstream Python 2 binding',
}


SHIPPED_DBC_DIR = 'modules/mod-coa-custom-races/data/dbc/'
SHIPPED_DBC_HASHES = {
    "Achievement.dbc": "dc9bcdb7feca2fe8c1fc4b0b6861e6a246c6d4861c3a032b9c6c64636a265e6f",
    "Achievement_Criteria.dbc": "855c80496f57aa6f3540f9d971351d436f8f2700b57171e6ca9fd419a77464f9",
    "AppearanceCategories.dbc": "c1528097731f5ecccfdfb54b5c7bf2f54b1679bbb902163da62ded344c435832",
    "CharacterCreationArchetypeDetails.dbc": "68515d13821b8384d88ec2c94387a2929a31256e38c485bb345d8b3f0ec27029",
    "CharacterCreationClassDetails.dbc": "8aaff2fd08959496ca6f83f5ffe49a9f0852e0bf3509a57896ba98e3f627587e",
    "CharacterCreationPetDetails.dbc": "fbca248ed9654c100f0ae072e862f47b60ff969de1f414865ce94e17456c205b",
    "CharacterCreationShapeshiftDetails.dbc": "a9fa4fb42726497b5b14582b215fcd73e3244d39c43507122e8687cec24f87ea",
    "CharacterFacialHairStyles.dbc": "ce812b8df4dfd5dadba07563aa983f0ff279aa189046ba8de9c26928a7f64b69",
    "CharBaseInfo.dbc": "1d41ede0899901dcf4817dffcb1bc925866c747ec10a2c370d4f9e0a750ca469",
    "CharHairGeosets.dbc": "57c8fad617113bc0edfee140fdd190a991824386b3ba412a7bf8ee739a31849a",
    "CharSections.dbc": "c5e45a9fb7afaae84d9408ce2f9234fed6cf10e89463b5e0f727cee0bf69b242",
    "CharStartOutfit.dbc": "bf063ce69ba5353759d0da5109c625024244d38d445c3f6170bdb2d4288f46a3",
    "ChrRaces.dbc": "fd9d75bb4c66860e33325d0282a20b4753860928fa9f16c992e161dee0811167",
    "CreatureDisplayInfo.dbc": "fbc4e29092d1e36bc6892ac6c26fcbf2ac3470dbee156d6bc8576d35b0b7cc7c",
    "CreatureDisplayInfoGeosetData.dbc": "a5864d2505b150d745037dc3f2a85db84e9027238500665bcb7a36004bf7baf0",
    "CreatureModelData.dbc": "9019dae036941aea8aaf4696a362b3dcdfd70cef8b3dc0b14647ca11f548fa6e",
    "CreatureSoundData.dbc": "baba49726c2d97e2e13669ed30176f78c530bbb9ec80a1c4498e7c3aa947a349",
    "EmotesTextSound.dbc": "aa10e37cf76e64f9f61b3fe306037bf8fe6c67b036f187a8a6446dd442194a82",
    "Faction.dbc": "065a60b57cba239a80c46456232142e56a883c952e93e1e5750ee378e7421ec0",
    "HDCharSections.dbc": "ed8f476533228ebe616beebdb006cc71760e22772404c2bd0c62fcb08c53a28c",
    "NameGen.dbc": "e17098de14ec93664007f69437cce4a99b9fb875096c40eb54177b94f5de77d8",
    "NamesProfanity.dbc": "95907fe85af598465a785437fd8c5d4a2441e18c7109bfa2112d98b7faa23a0b",
    "NamesReserved.dbc": "95907fe85af598465a785437fd8c5d4a2441e18c7109bfa2112d98b7faa23a0b",
    "SkillLineAbility.dbc": "7fd79bc684c359504cd9852bb085a2cda119321934cc5e484458cfaeb90cfc39",
    "SkillRaceClassInfo.dbc": "c43f301e9388f963ea2d962b06fb40ce49a30df08689989cc9be6a1b291e2f47",
    "SoundEntries.dbc": "14379f04d0032e421f8d45582c8939e24d2dabdbbe75b05a34f4cc53c95a8b8b",
    "Talent.dbc": "b11369fc16b208507ef75f9201fac939fca090380c2eb7a3f5d0cca70500a7a1",
    "TaxiPath.dbc": "fbbb7fe1a195516f58cb34351cf867605efd78149ecff21916f41b19b7921331",
    "TaxiPathNode.dbc": "4224661f5be407b50b387d8b55042922a9c8f035b7f1dbe36dd0290f11f05008",
    "UICameraAppearanceChrRaces.dbc": "17c1f30e0cf0b42268c7fb20d0a449b91febac96e8dec7ad33168f664a336431",
    "VocalUISounds.dbc": "082a7c54bfe83fbc1ab6b60bd76b6576bff712deb96b4a03b449d1de4f744e0f",
}


def is_shipped_dbc(name, raw):
    if not name.startswith(SHIPPED_DBC_DIR):
        return False
    return SHIPPED_DBC_HASHES.get(name.removeprefix(SHIPPED_DBC_DIR)) == hashlib.sha256(raw).hexdigest()


def client_file(name):
    if name in CLIENT_LEFTOVERS:
        return None
    parts = name.split('/')
    if any(part.lower() in CLIENT_DIRECTORIES for part in parts[:-1]):
        return 'client file (.agents/rules/client-files.md)'
    suffix = Path(name).suffix.lower()
    if suffix in CLIENT_EXTENSIONS:
        return 'client asset (.agents/rules/client-files.md)'
    if suffix in CLIENT_TOOL_SUFFIXES and (CLIENT_TOOL.search(parts[-1]) or blp_writer(parts[-1])):
        return 'client packaging/patching tool (.agents/rules/client-files.md)'
    return None


def blp_writer(filename):
    if 'blp' not in filename.lower():
        return False
    return bool(BLP_WRITER.search(filename)) or not BLP_READER.search(filename)


def main():
    git = subprocess.run(['git', 'ls-files', '--cached', '--others', '--exclude-standard', '-z'], cwd=ROOT, capture_output=True)
    if git.returncode == 0:
        paths = [ROOT / p.decode('utf-8') for p in git.stdout.split(b'\0') if p]
    else:
        paths = [p for p in ROOT.rglob('*') if p.is_file() and not {'.git', '.local', '__pycache__'} & set(p.relative_to(ROOT).parts)]
    issues = []
    checked = 0
    for path in paths:
        name = path.relative_to(ROOT).as_posix()
        if path.is_symlink():
            raw = os.readlink(path).encode('utf-8')
            target = path.resolve()
            if not target.is_relative_to(ROOT) or not target.exists():
                issues.append((name, 'broken or external symbolic link'))
        elif not path.is_file():
            issues.append((name, 'tracked file missing'))
            continue
        else:
            raw = path.read_bytes()
        if (path.suffix.lower() in FORBIDDEN and not is_shipped_dbc(name, raw)) or path.name == '.env' or '/WTF/' in '/' + name:
            issues.append((name, 'private/generated artifact'))
        client = client_file(name)
        if client:
            issues.append((name, client))
        if PATTERN.search(raw):
            issues.append((name, 'credential pattern'))
        if ACCOUNT.search(raw):
            issues.append((name, 'personal account path'))
        if path.suffix == '.ps1':
            lines = raw.decode('utf-8-sig').splitlines()
            for index, line in enumerate(lines):
                if re.search(r'(?i)password', line):
                    for follow in lines[index + 1:index + 4]:
                        if re.search(r'\.WriteLine\(\s*[\x27\x22][^\x27\x22]+[\x27\x22]\s*\)', follow):
                            issues.append((name, 'literal administrator credential after password prompt'))
                            break
        if path.suffix == '.py' and name not in SYNTAX_EXCEPTIONS:
            try:
                ast.parse(raw.decode('utf-8-sig'), filename=name)
            except (SyntaxError, UnicodeError) as error:
                issues.append((name, 'Python syntax: ' + type(error).__name__))
        if path.suffix == '.json' and name not in SYNTAX_EXCEPTIONS:
            try:
                json.loads(raw.decode('utf-8-sig'))
            except (ValueError, UnicodeError):
                issues.append((name, 'invalid JSON'))
        checked += 1
    print(json.dumps({'checkedFiles': checked, 'issues': issues,
                      'reviewedShippedDbc': [SHIPPED_DBC_DIR + name for name in sorted(SHIPPED_DBC_HASHES)],
                      'reviewedSyntaxExceptions': {name: reason for name, reason in SYNTAX_EXCEPTIONS.items() if (ROOT / name).is_file()},
                      'scope': 'tracked source artifact/credential patterns and Python/JSON syntax; not a complete secret/license audit'}, indent=2))
    return bool(issues)


if __name__ == '__main__':
    sys.exit(main())
