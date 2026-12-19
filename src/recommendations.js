// Publisher recommendations are catalog evidence. Only the inventory supplies stock.
const BookRecommendations = (() => {
  const compact = s => String(s??'').normalize('NFKC').trim();
  const unique = a => [...new Set(a.filter(Boolean))];
  const classes = ['托班','小班','中班','大班'];
  const flat = s => compact(s).toLowerCase().replace(/[\s《》〈〉【】()·•:，,、★.。—\-_/]/g,'');
  const cleanTitle = s => compact(s).replace(/^(?:(?:LZ?|Z)?\s*[(【](?:精装绘本(?:引进版)?|精装|绘本|平装绘本|平装|纸板书)[)】]|[A-Z]{1,4}\d+[-_]\d+)\s*/,'').trim() || compact(s);
  function identity(r,aliases){
    const pub=compact(r.publisher);
    return r.price>0&&pub&&flat(cleanTitle(r.title)) ?
      JSON.stringify([flat(cleanTitle(r.title)),flat(aliases[pub]||pub).replace(/出版社$/,''),r.price]) : '';
  }
  function parse(row,kind,swaps,limit){
    const [rowNumber,rawCode,originalTitle,c,d,date,binding,category,stage,subject,purpose,publisher,description]=row;
    const swap=kind==='publisher' && swaps.has(rowNumber);
    const rawPrice=swap?d:c, credit=swap?c:d, pic=kind==='picture';
    const author=pic?compact(credit).replace(/\s*\(\d{4}\)\s*第\s*\d+\s*号\s*$/,'').trim():compact(credit);
    const price=/^\d+(?:\.\d{1,2})?$/.test(rawPrice)&&+rawPrice>0?BookEngine.cents(rawPrice):null;
    const y=compact(date).match(/^((?:19|20)\d\d)(?:[年./-]|$|\d{4}$)/);
    const year=y&&Number(y[1])<=limit?Number(y[1]):null;
    const at=(pic?'幼儿园绘本':'市场目录汇总')+' 第 '+rowNumber+' 行';
    return {sourceKind:kind,rowNumber,at,rawCode,originalTitle,
      title:pic?cleanTitle(originalTitle):BookImport.importTitle(originalTitle),
      isbn:BookImport.isbn13(rawCode),stock:null,price,rawPrice,author,year,date,binding,category,
      stage,subject,purpose,publisher,description,swap,
      sourceValues:{title:originalTitle,isbn:rawCode,author:credit,year:date,binding,category,stage,subject,purpose,description},
      note:[swap?'原表作者与单价列倒置，已校正':'',date&&!year?'日期待核实':'',
        !price&&rawPrice?'原定价「'+rawPrice+'」待核实':''].filter(Boolean).join('。')};
  }
  // Only the worksheet defines membership. Never infer it from a title, audience or age.
  function labels(rows){
    const room=[], themes=[], bindings=[];
    for(const r of rows){
      const s=compact(r.stage), use=compact(r.purpose);
      const roomText=s+' '+use;
      for(const k of classes)if(roomText.includes(k))room.push(k);
      if(/小[、/中至到-]*中[、/至到-]*大班/.test(roomText))room.push('小班','中班','大班');
      else if(/小[、/至到-]*中班/.test(roomText))room.push('小班','中班');
      else if(/中[、/至到-]*大班/.test(roomText))room.push('中班','大班');
      const topics=[...s.matchAll(/\(([^()]{1,30})\)/g)].map(m=>m[1].trim())
        .filter(t=>!/(托班|小班|中班|大班|低幼|小学|岁|推荐|^室$)/.test(t));
      if(!topics.length&&use&&!/班|岁/.test(use))topics.push(use.replace(/^[A-Z]{1,2}\s*/,''));
      for(const t of topics)themes.push(/^科普(类|绘本)?$/.test(t)?'科普':t);
      if(r.binding)bindings.push(r.binding.includes('精装')?'精装':r.binding.includes('平装')?'平装':r.binding);
    }
    return {rooms:unique(room),themes:unique(themes),bindings:unique(bindings)};
  }
  function holdReason(rows,b){
    const coded=rows.filter(r=>r.isbn);
    if(rows.some(r=>r.setPrice))return '原表多行共用套价，需核实单册价格';
    if(!coded.length)return b.isbn?'仅按书名、出版社和价格对应，绘本书号待核实':'绘本 ISBN 缺失或未通过校验';
    if(rows.some(r=>/不单[发售卖]|不拆|套发|[本册]\s*[/／]\s*套/.test(r.title+r.rawPrice)))return '套装销售或单册价格待确认';
    if(unique(coded.map(r=>flat(r.title))).length>1)return '同一书号有多个书名或分册，需核实版本与套价';
    if(unique(coded.map(r=>r.price)).length>1)return '同一绘本书号存在多个定价';
    if(!b.price)return '缺少可采用的定价';
    if(b.flags)return '原书目资料待核验';
    return '';
  }
  function newBook(ctx,r){
    const b={id:ctx.books.length,title:r.title,isbn:r.isbn,price:r.price,stock:null,publisher:r.publisher,
      mask:0,sub:-1,rank:0,flags:(r.isbn?0:1)|(r.price?0:2),lines:[],meta:{},extraTopics:[],
      author:'',authorProof:null,proof:r.isbn?(ctx.manual[r.isbn]||ctx.proofs[r.isbn]||null):null};
    if(!r.isbn)b.recommendationKey='REC-'+r.sourceKind+'-'+r.rowNumber;
    ctx.books.push(b);
    return b;
  }
  function setPicture(ctx,b,rows){
    const labelsForBook=labels(rows);
    const hold=holdReason(rows,b);
    b.picture={rows,hold,...labelsForBook};
    const authors=unique(rows.map(r=>r.author));
    const dates=unique(rows.map(r=>r.year));
    if(!b.author&&authors.length===1){
      b.author=authors[0];b.authorProof=[b.author,rows.find(r=>r.author===b.author).at+' · 作者栏',''];
    }
    b.creditNames=unique([b.author,...(b.creditNames||[]),...authors]);
    b.years=unique([...(b.years||[]),...dates,b.proof?.[0]]);
    if(!b.proof&&b.years.length===1){
      const row=rows.find(r=>r.year);
      if(row)b.proof=[row.year,row.at+' · 出版日期 '+row.date,''];
    }
    if(b.price && rows.some(r=>r.price&&r.price!==b.price))b.priceDifference=true;
    if(!b.publisher)b.publisher=rows.find(r=>r.publisher)?.publisher||'';
    if(!b.meta.binding)b.meta.binding=rows.find(r=>r.binding)?.binding||'';
    if(!b.meta.purpose)b.meta.purpose=labelsForBook.themes.join('、');
    if(!b.meta.description)b.meta.description=rows.find(r=>r.description)?.description||'';
    if(!b.meta.stage)b.meta.stage='学前';
    if(!b.meta.audience)b.meta.audience='儿童';
    const tags=b.tags||BookTags.describe(b.title,b.meta);
    b.tags={...tags,stages:unique([...tags.stages,'学前']),audiences:unique([...tags.audiences,'儿童']),
      grades:unique([...tags.grades,...labelsForBook.rooms])};
    const slot=k=>1<<ctx.data.topics.findIndex(t=>t[0]===k);
    b.mask=(b.mask&~slot('other'))|slot('kids');
    b.topicKeys=BookEngine.topicKeys(ctx,b);
    BookEngine.searchIndex(b);
  }
  function applyMergedCells(rows,merged=[]){
    const byNumber=new Map(rows.map(r=>[r.rowNumber,r]));
    for(const [column,start,end] of merged){
      const first=byNumber.get(start);
      const field=({1:'书号',3:'套价',11:'出版社'})[column];
      for(let n=start;n<=end;n++){
        const r=byNumber.get(n);
        if(!r||!field)throw Error('请核对绘本合并单元格');
        if(column===1){
          if(!first.isbn)throw Error('共用书号未通过校验');
          r.isbn=first.isbn;
        }
        if(column===3)r.setPrice=true;
        if(column===11){
          r.rawPublisher=r.publisher;
          r.publisher=first.publisher;
        }
        r.note=[r.note,'第 '+start+'–'+end+' 行共用'+field].filter(Boolean).join('。');
      }
    }
  }
  function load(ctx,byISBN,addMarket){
    const source=ctx.data.recommendations;
    if(!source)return;
    const swaps=new Set(source.swaps), stats=ctx.coverage, start=ctx.books.length;
    const group=(rows,getKey)=>{
      const groups=new Map();
      for(const row of rows){
        const key=getKey(row);
        if(!groups.has(key))groups.set(key,[]);
        groups.get(key).push(row);
      }
      return groups;
    };
    const market=source.publisher.map(r=>parse(r,'publisher',swaps,source.year));
    const grouped=group(market,r=>r.isbn||'row-'+r.rowNumber);
    for(const records of grouped.values()){
      const first=records[0];
      let old=byISBN.get(first.isbn);
      if(!first.isbn){
        old=newBook(ctx,first);
        const broad=BookImport.classify(old.title,ctx.rules,'',ctx);
        old.mask=broad.mask;old.sub=broad.sub;
      }
      const b=addMarket(ctx,old,[...(old?.market||[]),...records]);
      if(first.isbn)byISBN.set(first.isbn,b);
    }
    stats.publisherRows=market.length;stats.publisherGroups=grouped.size;
    stats.publisherNew=ctx.books.length-start;
    const pictures=source.picture.map(r=>parse(r,'picture',swaps,source.year));
    applyMergedCells(pictures,source.merged);
    const groups=group(pictures.filter(r=>r.isbn),r=>r.isbn);
    const aliases=ctx.data.pubAliases||{}, evidence=new Map();
    const register=(row,key)=>{
      const token=identity(row,aliases);
      if(token)evidence.set(token,evidence.has(token)&&evidence.get(token)!==key?null:key);
    };
    for(const b of byISBN.values())if(!b.flags)register(b,b.isbn);
    for(const [key,rows] of groups)for(const r of rows)register(r,key);
    // A title-only link must have an unambiguous publisher and price match. Retain the original empty code.
    for(const r of pictures){
      if(r.isbn)continue;
      const token=identity(r,aliases),candidate=evidence.get(token);
      const key=candidate||'unverified-'+(token||JSON.stringify([r.originalTitle,r.publisher,r.rawPrice,r.author,r.rawCode]));
      if(!groups.has(key))groups.set(key,[]);
      groups.get(key).push(r);
    }
    const beforePictures=ctx.books.length;
    for(const [key,rows] of groups){
      const existing=byISBN.get(key);
      const first=rows.find(r=>r.price&&r.isbn)||rows[0];
      const b=existing||newBook(ctx,first);
      if(b.isbn)byISBN.set(b.isbn,b);
      setPicture(ctx,b,rows);
    }
    stats.pictureNew=ctx.books.length-beforePictures;
    stats.pictureRows=pictures.length;stats.pictureGroups=groups.size;
    stats.pictureHeld=ctx.books.filter(b=>b.picture?.hold).length;
    stats.raw+=market.length+pictures.length;
    stats.combined=ctx.books.length;
    BookSeries.suggest(ctx);
    stats.suggestions=[...ctx.series.values()].filter(b=>b.candidate).length;
  }
  function fits(b,f){
    if(f.collection!=='picture')return !b.picture;
    const p=b.picture;
    return !!p&&!p.hold&&(!f.room||(f.room==='unknown'?!p.rooms.length:p.rooms.includes(f.room)))&&
      (!f.theme||p.themes.includes(f.theme))&&(!f.binding||p.bindings.includes(f.binding));
  }
  return {parse,identity,applyMergedCells,classes,labels,holdReason,load,fits};
})();
if(typeof module!=='undefined'&&module.exports)module.exports=BookRecommendations;
