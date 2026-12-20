// Run only on a trusted unpack for offline model maintenance.
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const dir = fs.realpathSync(process.argv[2]);
if (!path.relative(path.resolve(__dirname, '..'), dir).startsWith('..'+path.sep)) {
  throw new Error('Use a private workbench outside the public checkout');
}
const load = name => fs.readFileSync(path.join(dir, name), 'utf8');
for (const name of ['tags','series','recommendations','sources','engine','import']) {
  vm.runInThisContext(load(name+'.js'), {filename: name+'.js'});
}
const data = JSON.parse(load('catalog.json'));
const ctx = BookEngine.init(data, data.proofs);
const keys = data.topics.map(x=>x[0]).filter(k=>k!=='other'), records = [];
for (const book of ctx.books) {
  if (book.picture || book.flags || book.price<=0 || !book.title) continue;
  const labels = book.topicKeys.filter(k=>keys.includes(k));
  if (labels.length && labels.length<=2) records.push([book.title,labels]);
}
fs.writeFileSync(path.join(dir,'training.json'), JSON.stringify({keys, records}), {mode:0o600});
