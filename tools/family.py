"""Build the standalone family site and PIN-protected offline copy from a verified encrypted release."""
import argparse
import base64
import getpass
import gzip
import hashlib
import html
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes
import workbench as wb


def encode(b):
    return base64.b64encode(b).decode()


def read_private(label):
    return getpass.getpass(label) if sys.stdin.isatty() else sys.stdin.readline().strip()


def embed_batches(master):
    # Match the established BookDatabase wire format. Never expose the maintenance key to visitors.
    key = HKDF(algorithm=hashes.SHA256(),length=32,salt=b'shudan-gongfang',
               info=b'shared-catalog-v1').derive(master)
    batches = []
    for path in sorted((wb.ROOT/'imports').glob('*.sdb')):
        data = path.read_bytes()
        b = json.loads(AESGCM(key).decrypt(data[:12],data[12:],None))
        if b['schema']!=1 or path.name!=str(b['time'])+'-'+b['id']+'.sdb':
            raise ValueError('Unexpected shared batch')
        batches.append(dict(b,shared=True))
    return json.dumps({'batches':batches},ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')


def family_app(master,shell):
    app = wb.unlock(shell,AESGCM(master))
    if wb.manifest(shell,wb.split(app))!=wb.MANIFEST.read_text():
        raise ValueError('Release is not verified')
    app = app.replace('<head>','<head><meta name="referrer" content="no-referrer"><meta name="robots" content="noindex,nofollow,noarchive">',1)
    app = app.replace('<script id="catalogData"', '<script id="embeddedBatches" type="application/json">'+embed_batches(master)+'</script><script id="catalogData"',1)
    app = app.replace("const key=location.hash.slice(1);","const key=location.hash.slice(1).split('&')[0];",1)
    # This distribution contains its own snapshot. No synchronization or authorization request goes to GitHub.
    start=app.index("  const repo=",app.index('const BookDatabase='))
    app=app[:start]+"  const online=false,access='';\n"+app[app.index('  const encoder=',start):]
    start=app.index('  async function cryptKey()',start)
    app=app[:start]+"""  async function refresh(){return {available:false,count:0};}
  return {all,persist,make,filename,refresh,canShare:false};
""" +app[app.index('})();',app.index('  return {all,persist,make,refresh',start)):]
    start=app.index("$('offline').onclick=")
    app=app[:start]+"""$('offline').onclick=()=>{
 modal('离线使用','<p class="modalintro">保存后，在电脑上用浏览器打开文件，输入同一个邀请码即可使用。包含当前书库、补录和本机追加的书目。</p><p class="modalnote">文件包含家庭书库。四位邀请码只适合日常使用，请勿转发文件。对外请导出 Excel 书单。</p><div class="modalactions"><button class="primary" id="offlineDownload">保存离线文件</button></div>');
 $('offlineDownload').onclick=async e=>{
   const b=e.currentTarget;b.disabled=true;
   try{await window.saveFamilyCopy({batches:[...batches.values()],years:personal,reviewTopics:topicReviews});closeModal();toast('离线文件已保存');}
   catch{toast('请用新版浏览器下载离线文件');}finally{b.disabled=false;}
 };
};
"""+app[app.index("$('goUnknown').onclick",start):]
    start=app.index('function shareDialog(')
    end=app.index('async function boot()',start)
    app=app[:start]+"""function shareDialog(batch,summary){
 if(batch)modal('已追加到本机书库','<p>'+esc(summary||batch.name)+'</p><p>本机追加只保存在当前浏览器。可保存新的离线文件备份。</p>');
}
"""+app[end:]
    app=app.replace('本机数据库已就绪。在线专用网址支持共享批次。','家庭书库已就绪。追加资料仅保存在本机。')
    app=app.replace("const embedded=$('embeddedBatches');","$('syncBooks').hidden=true;const embedded=$('embeddedBatches');")
    if 'api.github.com' in app or 'saveFamilyCopy' not in app or 'id="embeddedBatches"' not in app:
        raise ValueError('Standalone adaptation needs review')
    return gzip.compress(app.encode(),mtime=0)


def gate_template(shell):
    head=shell.index('/*! Pako')
    end=shell.index('\n\n(() => {',head)
    return (wb.ROOT/'src/family.html').read_text().replace('__INFLATER__',shell[head:end])


def encrypted(payload,secret,pin,gate,offline):
    salt,iv=os.urandom(16),os.urandom(12)
    key=hashlib.pbkdf2_hmac('sha256',(secret+':'+pin).encode(),salt,600000,32)
    cipher=AESGCM(key)
    packed=iv+cipher.encrypt(iv,payload,None)
    assert cipher.decrypt(iv,packed[12:],None)==payload
    page=gate.replace('__SALT__',encode(salt)).replace('__OFFLINE__',encode(packed) if offline else '')
    return page,encode(packed),hashlib.sha256(key).hexdigest()


def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('site',type=Path,help='Managed site checkout, outside the public repo')
    parser.add_argument('out',type=Path,help='Private delivery folder outside either checkout')
    parser.add_argument('origin',help='Public HTTPS origin without credentials or fragment')
    args=parser.parse_args()
    url=urlsplit(args.origin)
    if url.scheme!='https' or url.netloc!=url.hostname or url.path not in ('','/') or url.query or url.fragment:
        parser.error('Expected an HTTPS site origin')
    if any(p.resolve().is_relative_to(root.resolve()) for p,root in [(args.out,wb.ROOT),(args.site,wb.ROOT),(args.out,args.site)]):
        parser.error('Keep private outputs separate')
    args.out.mkdir(exist_ok=True,parents=True)
    master=base64.urlsafe_b64decode(read_private('维护访问码 ')+ '==')
    pin=read_private('四位邀请码 ')
    family=read_private('保留家庭链接的随机串，留空则新建 ') or base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip('=')
    if not re.fullmatch('[0-9]{4}',pin) or not re.fullmatch('[A-Za-z0-9_-]{43}',family):
        raise ValueError('Invalid family settings')
    shell=wb.PAGE.read_text()
    payload=family_app(master,shell)
    gate=gate_template(shell)
    page,packed,proof=encrypted(payload,family,pin,gate,False)
    worker=(wb.ROOT/'src/family-worker.js').read_text().replace('__WEB_GATE__',json.dumps(page,ensure_ascii=False)).replace('__CIPHERTEXT__',json.dumps(packed))
    if family in worker or proof in worker or wb.PACKAGE.search(shell)[1] in worker:
        raise ValueError('Unexpected private fields in deployment')
    wb.write_atomic(args.site/'worker/index.js',worker)
    offline,_,_=encrypted(payload,'offline',pin,gate,True)
    wb.write_atomic(args.out/'书单工坊-家庭离线版.html',offline)
    link=html.escape(args.origin.rstrip('/')+'/#planner&family='+family,quote=True)
    entry='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer">
<title>书单工坊 · 家庭专用链接</title><style>body{font:18px/1.75 system-ui,"Microsoft YaHei",sans-serif;background:#f1f5f9;color:#183254;padding:6vh 1em}main{max-width:32em;margin:auto;padding:1.6em;background:white;border-radius:20px}h1{font-size:1.6em}a{display:block;text-align:center;padding:.8em;background:#136854;color:white;border-radius:10px;text-decoration:none}small{display:block;margin-top:1em;overflow-wrap:anywhere}</style>
<main><h1>书单工坊</h1><p>请点击下面的按钮，在浏览器里收藏打开的网页。以后打开收藏夹，输入四位邀请码即可。</p>
<a rel="noreferrer" href="'''+link+'''">打开家庭书库</a><p>如果网页打开较慢，请在电脑上用浏览器打开另附的「书单工坊-家庭离线版.html」。无需联网，邀请码相同。</p><small>也可以复制下方完整网址，仅限家庭使用。<br>'''+link+'''</small></main></html>'''
    wb.write_atomic(args.out/'书单工坊-家庭入口.html',entry)
    # Pipe this single verifier to the host's secret manager. It is separate from all encryption keys.
    print(proof)


if __name__=='__main__':
    main()
