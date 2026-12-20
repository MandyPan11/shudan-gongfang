"""Publish the current standalone catalog with a PIN, separate from the maintenance key."""
import argparse
import base64
import hashlib
import os
import re
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import family
import workbench as wb

ENTRY = wb.ROOT / 'docs/workshop.html'
FRONT = '---\nlayout: null\npermalink: /index.html\n---\n{% raw %}'
END = '{% endraw %}\n'


def render(template, salt, ciphertext):
    # This release runs entirely from the embedded payload, including the existing shared batches.
    page = template.replace('__SALT__', salt).replace('__OFFLINE__', ciphertext)
    if '{% endraw %}' in page:
        raise ValueError('Unexpected Liquid delimiter')
    return FRONT + page + END


def verify(template, payload, pin):
    content = ENTRY.read_text()
    salt = re.search(r"const salt=bytes\('([A-Za-z0-9+/=]+)'\)", content)[1]
    encoded = re.search(r'id="catalogBytes" type="application/octet-stream">([^<]+)</script>', content)[1]
    if content != render(template, salt, encoded):
        raise ValueError('Unexpected public page template')
    key = hashlib.pbkdf2_hmac('sha256', ('offline:' + pin).encode(), base64.b64decode(salt), 600000, 32)
    packed = base64.b64decode(encoded, validate=True)
    if AESGCM(key).decrypt(packed[:12], packed[12:], None) != payload:
        raise ValueError('The Pages catalog or shared batches have changed')


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['build', 'verify'])
    args = parser.parse_args()
    maintenance = family.read_private('维护访问码 ')
    pin = family.read_private('四位邀请码 ')
    if not re.fullmatch(r'[A-Za-z0-9_-]{22}', maintenance) or not re.fullmatch('[0-9]{4}', pin):
        raise ValueError('Expected maintenance key and four-digit PIN on separate lines')
    shell = wb.PAGE.read_text()
    master = base64.urlsafe_b64decode(maintenance + '==')
    payload = family.family_app(master, shell)
    # The plain GitHub address needs one input, even before scripts have run.
    template = re.sub(r'<div id="needlink"[^\n]+</div>\n', '', family.gate_template(shell))
    if args.action == 'build':
        page, _, _ = family.encrypted(payload, 'offline', pin, template, True)
        if maintenance in page or wb.PACKAGE.search(shell)[1] in page or '{% endraw %}' in page:
            raise ValueError('Check the distribution before publishing')
        ENTRY.parent.mkdir(exist_ok=True)
        wb.write_atomic(ENTRY, FRONT + page + END)
    verify(template, payload, pin)
    print('Verified the Pages release against the catalog and shared batches')


if __name__ == '__main__':
    main()
