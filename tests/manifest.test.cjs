const {test}=require('node:test');
const {readFileSync}=require('node:fs');
const {createHash}=require('node:crypto');
const {join}=require('node:path');
const assert=require('node:assert/strict');
const read=path=>readFileSync(join(__dirname,'..',path),'utf8');
const hash=text=>createHash('sha256').update(text).digest('hex');

test('public page contains only the encrypted payload and matches the release',()=>{
  const page=read('index.html');
  const manifest=JSON.parse(read('release.json'));
  assert.equal(hash(page),manifest.indexSha256);
  assert.equal(hash(read('src/series.js')),manifest.modulesSha256['series.js']);
  assert.equal(page.match(/id="bookPackage">[A-Za-z0-9+/]+=*<\/script>/g)?.length,1);
  assert(!page.includes('"companySheets":') && !page.includes('"sourceFiles":'));
});
