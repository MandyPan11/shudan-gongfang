"""Edit an access-controlled release locally. The key and unlocked files stay out of Git."""
import argparse
import base64
import getpass
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / 'index.html'
MANIFEST = ROOT / 'release.json'
PACKAGE = re.compile(r'id="bookPackage">([^<]+)</script>')
SCRIPT = re.compile(r'(<script[^>]*>)(.*?)(</script>)', re.S)
MODULES = ['catalog.json','jszip.js','tags.js','sources.js','engine.js','import.js',
           'database.js','excel.js','trace.js','app.js']


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def key():
    code = getpass.getpass('访问码 ') if sys.stdin.isatty() else sys.stdin.readline().strip()
    if not re.fullmatch(r'[\w-]{22}', code, re.ASCII):
        raise ValueError('Expected the 22-character access code on stdin')
    return AESGCM(base64.urlsafe_b64decode(code+'=='))


def unlock(shell, cipher):
    payload = base64.b64decode(PACKAGE.search(shell)[1], validate=True)
    try:
        return gzip.decompress(cipher.decrypt(payload[:12],payload[12:],None)).decode()
    except InvalidTag:
        raise ValueError('Access code mismatch or damaged package') from None


TRACKED = {'series.js':'const BookSeries = (() =>', 'recommendations.js':'const BookRecommendations = (() =>'}


def split(html):
    files = {}
    names = [name for name in MODULES if name not in ('sources.js','trace.js')
             or 'const BookSources = (() =>' in html]
    modules = iter(names)

    def extract(match):
        body = match[2]
        name = next((k for k,marker in TRACKED.items()
                     if 'catalogData' not in match[1] and marker in body),None)
        if name is None:
            name = next(modules)
        files[name] = body
        return match[1] + '<!-- '+name+' -->' + match[3]

    files['template.html'] = SCRIPT.sub(extract,html)
    if any(name not in files for name in names) or 'const BookEngine' not in files['engine.js']:
        raise ValueError('Unsupported release structure')
    return files


def assemble(folder):
    template = (folder/'template.html').read_text()
    modules = MODULES + list(TRACKED)
    files = {name: (folder/name).read_text() for name in MODULES}
    files.update({k:(ROOT/'src'/k).read_text() for k in TRACKED})
    files['catalog.json'] = json.dumps(json.loads(files['catalog.json']),ensure_ascii=False,
                                       separators=(',',':')).replace('<',r'\u003c')
    for name in modules:
        if template.count('<!-- '+name+' -->') != 1 or '</script' in files[name].lower():
            raise ValueError('Invalid script or placeholder for '+name)
    html = re.sub(r'<!-- ([a-z]+\.(?:js|json)) -->',lambda m:files[m[1]],template)
    if not all(token in html for token in ['esc(location.pathname)','const key=location.hash.slice(1);','id="catalogData"']):
        raise ValueError('Offline download or route marker missing')
    if split(html) != dict(files, **{'template.html':template}):
        raise ValueError('Source round trip failed')
    return html


def manifest(shell,files):
    return json.dumps({'format':1,'indexSha256':digest(shell),
                       'modulesSha256':{k:digest(v) for k,v in sorted(files.items())}},
                      indent=2)+'\n'


def write_atomic(path,content):
    temp = path.with_suffix(path.suffix+'.tmp')
    temp.write_text(content)
    temp.replace(path)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['unpack','build','verify','compare'])
    parser.add_argument('folder', type=Path, nargs='?')
    parser.add_argument('--revision',help='Git revision for unpack or comparison with the current release')
    args = parser.parse_args()
    if args.revision and args.action not in ('unpack','compare'):
        parser.error('--revision is only for unpack or compare')
    if args.action=='compare' and not args.revision:
        parser.error('compare needs --revision')
    if args.action in ('unpack','build') and (not args.folder or args.folder.resolve().is_relative_to(ROOT)):
        parser.error('Use a private working directory outside the checkout')
    shell = (subprocess.check_output(['git','show','--end-of-options',args.revision+':index.html'],
                                     cwd=ROOT).decode() if args.revision else PAGE.read_text())
    cipher = key()
    old = unlock(shell,cipher)
    files = split(old)
    folder = args.folder
    if args.action=='compare':
        current=split(unlock(PAGE.read_text(),cipher))
        for name in sorted(set(files)|set(current)):
            if files.get(name)==current.get(name):
                continue
            change='added' if name not in files else 'removed' if name not in current else 'changed'
            print(name,change)
        return
    if args.action=='unpack':
        folder.mkdir(mode=0o700,parents=True,exist_ok=True)
        if any(folder.iterdir()):
            raise ValueError('Use an empty directory')
        for name,value in files.items():
            (folder/name).write_text(value)
        (folder/'base.sha256').write_text(digest(shell))
        return
    if args.action=='build':
        if (folder/'base.sha256').read_text()!=digest(shell):
            raise ValueError('Release changed. Unpack the new HEAD and reconcile edits first.')
        html = assemble(folder)
        files = split(html)
        # Never repack a no-op. Every changed release gets a fresh random AES-GCM IV.
        if html!=old:
            iv = os.urandom(12)
            encrypted = iv + cipher.encrypt(iv,gzip.compress(html.encode(),mtime=0),None)
            start,end = PACKAGE.search(shell).span(1)
            shell = shell[:start]+base64.b64encode(encrypted).decode()+shell[end:]
            if unlock(shell,cipher)!=html:
                raise ValueError('Encryption round trip failed')
            write_atomic(PAGE,shell)
            (folder/'base.sha256').write_text(digest(shell))
        write_atomic(MANIFEST,manifest(shell,files))
    if any(files.get(k)!=(ROOT/'src'/k).read_text() for k in TRACKED) or MANIFEST.read_text()!=manifest(shell,files):
        raise ValueError('Embedded source or release manifest mismatch')
    print('Verified encrypted release',digest(shell)[:16])


if __name__ == '__main__':
    main()
