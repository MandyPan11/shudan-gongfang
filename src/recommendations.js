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
  function sourceURL(a){
    if(!a)return '';
    if(a.site==='新华书店'&&/^\d+$/.test(a.ref))return 'https://item.xhsd.com/items/'+a.ref;
    if(a.site==='豆瓣读书'&&/^\d+$/.test(a.ref))return 'https://book.douban.com/subject/'+a.ref+'/';
    if(a.site==='香港大书城'&&/^\d+$/.test(a.ref))return 'https://search.megbook.com.hk/mall/detail.jsp?proID='+a.ref;
    if(a.site==='Google 图书'&&/^97[89]\d{10}$/.test(a.ref))return 'https://books.google.com/books?vid=ISBN'+a.ref;
    if(a.site==='Open Library'&&/^OL\d+W$/.test(a.ref))return 'https://openlibrary.org/works/'+a.ref;
    return '';
  }
  const statusLabel=a=>a?({
    single:'已核单册',set:'已核整套',price:'价格待核',edition:'版本待核',
    candidate:'仅有线索',missing:'缺少依据'
  }[a.status]||'待核对'):'';
  function approved(a){
    return !!a&&['single','set'].includes(a.status)&&a.site==='新华书店'&&!!sourceURL(a)&&
      !!a.isbn&&BookImport.isbn13(a.isbn)===a.isbn&&!!a.title&&!!a.publisher&&
      Number.isSafeInteger(a.price)&&a.price>0&&Number.isSafeInteger(a.volumes)&&
      (a.status==='set'?a.volumes>1:a.volumes===1);
  }
  function applyReviews(ctx,byISBN){
    const audit=ctx.data.pictureAudit,stats=ctx.coverage;
    if(!audit)return;
    const reviews=[],remove=new Set();
    for(const b of ctx.books){
      const p=b.picture;
      if(!p?.hold)continue;
      const id=BookSources.recordKey(b),a=audit.records[id];
      if(!a)continue;
      const rows=p.rows.map(r=>r.rowNumber).sort((x,y)=>x-y).join(',');
      if(rows!==a.rows)throw Error('绘本来源已变更，需复核版本');
      reviews.push({b,a});
    }
    if(reviews.length!==Object.keys(audit.records).length)throw Error('绘本核价批次与底表不符');
    let cleared=0;
    // Resolve known ISBNs first so a later title-only link cannot accidentally clear another hold.
    for(const {b,a} of reviews.sort((x,y)=>Number(!x.b.isbn)-Number(!y.b.isbn))){
      const p=b.picture;
      p.review=a;
      p.originalHold=p.hold;
      if(!['single','set'].includes(a.status)){
        p.hold=statusLabel(a)+' · '+a.note;
        continue;
      }
      if(!approved(a)||(b.isbn&&b.isbn!==a.isbn)||(b.flags&~3)||
         (b.lines.length&&b.price!==a.price))throw Error('绘本版本、单价或库存冲突');
      const old=byISBN.get(a.isbn);
      if(a.merge&&(!old||old===b))throw Error('缺少绘本合并目标');
      if(old&&old!==b){
        if(!a.merge||old.price!==a.price||old.flags||!old.picture||old.picture.hold||old.picture.volumes>1||a.volumes>1)
          throw Error('绘本书号重复，请人工核对');
        const previous=old.picture;
        setPicture(ctx,old,[...previous.rows,...p.rows]);
        const group=old.picture;
        group.hold='';group.review=previous.review||a;group.volumes=1;
        if(a.binding)group.bindings=[a.binding];
        group.merged=[...(previous.merged||[]),a];
        remove.add(b);
      }else{
        b.isbn=a.isbn;b.flags&=~3;
        byISBN.set(b.isbn,b);
        if(!b.lines.length){
          b.price=a.price;
          if(a.status==='set'||a.useTitle)b.title=a.title;
          if(!b.publisher)b.publisher=a.publisher;
          b.priceDifference=false;
        }
        if(a.binding){p.bindings=[a.binding];b.meta.binding=a.binding;}
        p.volumes=a.volumes;p.hold='';
        if(!b.author&&a.author){
          b.author=a.author;b.authorProof=[a.author,a.site,sourceURL(a)];
        }
        if(a.year){
          b.years=unique([...(b.years||[]),a.year]);
          if(!b.proof)b.proof=[a.year,a.site,sourceURL(a)];
        }
        if(ctx.manual[b.isbn])b.proof=ctx.manual[b.isbn];
        BookEngine.searchIndex(b);
      }
      cleared++;
    }
    if(remove.size){
      ctx.books=ctx.books.filter(b=>!remove.has(b));
      ctx.books.forEach((b,i)=>{b.id=i;});
      stats.pictureNew-=remove.size;
      stats.pictureGroups-=remove.size;
    }
    stats.reviewedPictures=reviews.length;
    stats.pictureCleared=cleared;stats.pictureMerged=remove.size;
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
    applyReviews(ctx,byISBN);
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
  return {sourceURL,approved,statusLabel,parse,identity,applyMergedCells,classes,labels,holdReason,load,fits};
})();
if(typeof module!=='undefined'&&module.exports)module.exports=BookRecommendations;
