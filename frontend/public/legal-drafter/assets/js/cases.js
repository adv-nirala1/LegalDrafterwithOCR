const CASES=(()=>{
const $=s=>document.querySelector(s),X=s=>String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
const rq=r=>new Promise((a,b)=>{r.onsuccess=()=>a(r.result);r.onerror=()=>b(r.error)});
let D;const db=()=>D||(D=new Promise((ok,no)=>{const q=indexedDB.open('ld-cases',1);q.onupgradeneeded=()=>q.result.createObjectStore('c',{keyPath:'id'});q.onsuccess=()=>ok(q.result);q.onerror=()=>no(q.error)}));
const all=async()=>rq((await db()).transaction('c').objectStore('c').getAll());
const tx=async(f)=>{const t=(await db()).transaction('c','readwrite');f(t.objectStore('c'));return new Promise(r=>t.oncomplete=r)};
const put=c=>{c.updated=Date.now();return tx(s=>s.put(c))},del=id=>tx(s=>s.delete(id));
const K=LD_DATA.kinds,DEF=LD_DATA.defaults,F=LD_DATA.fields;
const L=t=>String(t||'').split('\n').map(s=>s.trim()).filter(Boolean);
const amap=c=>{const m={},mp=(K[c.kind]||K.WPS).mp;L(c.annex).forEach((l,i)=>{const [k,d,co]=l.split('|').map(s=>(s||'').trim());m[k]={n:i+1,mark:mp+(i+1),colly:/^(y|yes|colly)/i.test(co||''),d,used:0}});return m};
const dt=s=>{const m=/^(\d{1,2})[.\/-](\d{1,2})[.\/-](\d{4})$/.exec((s||'').trim());return m?new Date(+m[3],m[2]-1,+m[1]):null};
const TXT=c=>[c.orderTxt,c.brief,c.facts,c.grounds,c.reliefs,c.synopsis,c.iaGrounds,c.iaPrayer,c.sqol].join('\n');
const CHECKS={
'c2':c=>!c.counsel||!c.date?'Counsel name and date are needed':null,
'c3':c=>!c.district?'Enter the district':null,
'c4':c=>['pname','ppart','resp'].some(k=>!c[k])?'Party details are incomplete':!L(c.facts).length?'No facts':!L(c.reliefs).length?'No relief or prayer':null,
'c5':c=>{const d=L(c.events).map(l=>dt(l.split('|')[0]));if(d.some(x=>!x))return d.length?'An event date is not dd.mm.yyyy':null;for(let i=1;i<d.length;i++)if(d[i]<d[i-1])return 'Events are not in chronological order (line '+(i+1)+')';return null},
'c6':(c,m,e)=>e.length?e[0]:Object.values(m).some(a=>!a.used)?'An annexure is registered but never referenced (warning)':null,
'c7':c=>/\[[^\]]{3,}\]/.test(JSON.stringify(c))?'Square-bracket placeholders remain (warning)':null,
'c8':c=>!c.prev?'Head 6 (earlier proceedings) is empty':null,
'c9':c=>!L(c.events).length?'No dates and events':!c.synopsis?'Synopsis is empty':(!c.laws||!c.auth)?'Provisions of law or authorities empty (warning)':null,
'c10':c=>!L(c.grounds).length?'No grounds':null,
'c11':c=>/\b(stay|interim|injunction)/i.test(c.reliefs||'')&&!c.ia?'A relief seeks stay/interim relief: choose an interim application so a separate one is generated (warning)':null,
'c13':c=>!c.courtBelow?'Court below and order details are empty':!c.valueApp?'Value of appeal and court fee are empty':!L(c.sqol).length?'Substantial question of law is empty':!L(c.grounds).length?'Grounds are empty':null,
'c14':c=>!/(\bP\.?S\.?\b|police station|post)/i.test((c.ppart||'')+(c.resp||''))?'Add police station and post office to the addresses (warning)':null,
'c15':c=>!c.prev?'State earlier applications, or write nil':null,
'c19':c=>!c.counsel?'Counsel name is needed for the affidavit':!c.prev?'State whether an earlier bail application was filed':null,
'c20':c=>!c.coacc?'State the co-accused position, or "no co-accused" (warning)':null,
'c21':c=>!c.crimeNo||!c.ps||!c.offence?'Crime no., police station or offence is empty':null,
'c24':c=>c.ia!=='condone'&&!c.caveat?'Add the caveat statement':null};
const RULES=LD_DATA.rules.map(r=>Object.assign({},r,{f:r.check?CHECKS[r.check]:undefined}));
function check(c){const e=[];resolveAll(c,e);const m=amap(c);L(TXT(c)).forEach(l=>l.replace(/\{a:([^}]+)\}/g,(x,k)=>{if(m[k.trim()])m[k.trim()].used++}));
 return RULES.filter(r=>(!r.k||new RegExp('^('+r.k+')$').test(c.kind))&&(!r.ia||c.ia)).map(r=>{const s=r.f?r.f(c,m,e):null;return {ref:r.r,rule:r.t,st:r.m?'manual':s?(/warning/.test(s)?'warn':'fail'):'ok',msg:s||(r.a||'')}})}
function resolveAll(c,e){const m=amap(c);L(TXT(c)).forEach(l=>l.replace(/\{a:([^}]+)\}/g,(x,k)=>{if(!m[k.trim()])e.push('Unknown annexure key {a:'+k+'}')}))}
/* ---------- real .docx writer ---------- */
const E=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
const runs=(t,o={})=>String(t).split(/([\u0900-\u097F]+)/).filter(x=>x!=='').map(x=>{const hi=/[\u0900-\u097F]/.test(x),z=hi?32:28;return '<w:r><w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:cs="Mangal"/>'+(o.b?'<w:b/><w:bCs/>':'')+(o.u?'<w:u w:val="single"/>':'')+'<w:sz w:val="'+z+'"/><w:szCs w:val="'+z+'"/></w:rPr><w:t xml:space="preserve">'+E(x)+'</w:t></w:r>'}).join('');
let BM=0;const P=(t,o={})=>{const bm=o.bm?(++BM,'<w:bookmarkStart w:id="'+BM+'" w:name="'+o.bm+'"/>'):'',be=o.bm?'<w:bookmarkEnd w:id="'+BM+'"/>':'';return '<w:p><w:pPr>'+(o.keep?'<w:keepNext/>':'')+(o.pb?'<w:pageBreakBefore/>':'')+'<w:spacing w:before="0" w:after="'+(o.after==null?120:o.after)+'" w:line="360" w:lineRule="auto"/>'+(o.ind?'<w:ind w:left="'+o.ind+'" w:hanging="'+(o.hang||0)+'"/>':'')+'<w:jc w:val="'+(o.jc||'both')+'"/></w:pPr>'+bm+(o.raw||runs(t,o))+be+'</w:p>'};
const NUM=(n,t,m)=>P('',{ind:720,hang:720,raw:runs(n)+'<w:r><w:tab/></w:r>'+runs(t)});
const FLD=(bm)=>'<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> PAGEREF '+bm+' \\h </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>1</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>';
const TW=7920;
function T(pc,rows,o={}){const bd=o.b?'<w:tblBorders>'+['top','left','bottom','right','insideH','insideV'].map(s=>'<w:'+s+' w:val="single" w:sz="4" w:space="0" w:color="000000"/>').join('')+'</w:tblBorders>':'';const w=pc.map(p=>Math.round(TW*p/100));
 return '<w:tbl><w:tblPr><w:tblW w:w="'+TW+'" w:type="dxa"/>'+bd+'<w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="80" w:type="dxa"/><w:right w:w="80" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>'+w.map(x=>'<w:gridCol w:w="'+x+'"/>').join('')+'</w:tblGrid>'+rows.map((r,ri)=>'<w:tr><w:trPr><w:cantSplit/>'+(o.h&&ri===0?'<w:tblHeader/>':'')+'</w:trPr>'+r.map((c,i)=>'<w:tc><w:tcPr><w:tcW w:w="'+w[i]+'" w:type="dxa"/></w:tcPr>'+(Array.isArray(c)?c:String(c).split('\n')).map(x=>x.startsWith('<w:p>')?x:P(x,{jc:(o.jc&&o.jc[i])||'left',after:0,b:o.h&&ri===0})).join('')+'</w:tc>').join('')+'</w:tr>').join('')+'</w:tbl>'+P('',{after:0})}
function build(c){BM=0;const e=[],m=amap(c),k=K[c.kind]||K.WPS,writ=c.kind==='WPS'||c.kind==='WPC';
 const R=t=>String(t||'').replace(/\{a:([^}]+)\}/g,(x,q)=>{const a=m[q.trim()];if(!a){e.push(q);return '[?]'}a.used++;return 'Annexure '+a.mark});
 const cn=k.n+' '+(c.caseNo||'          ')+' OF '+c.year,resp=L(c.resp),shortR=resp.length?resp[0].replace(/^\d+[.)]\s*/,'').split(',')[0]+(resp.length>1?' & others':''):'';
 const CH=(o={})=>P('IN THE HIGH COURT OF CHHATTISGARH AT BILASPUR',{b:1,u:1,jc:'center',after:0,pb:o.pb,bm:o.bm})+P(o.line||cn,{b:1,jc:'center',after:120});
 const SHORT=()=>T([27,4,69],[[k.pl,':',c.pname]],{jc:['left','center','left']})+P('VERSUS',{b:1,jc:'center'})+T([27,4,69],[[k.rl,':',shortR]],{});
 const sig=()=>T([50,50],[[[P((c.place||'').toUpperCase(),{jc:'left',after:0}),P('DATE: '+c.date,{jc:'left',after:0})],[P(c.counsel,{jc:'right',after:0}),P('COUNSEL FOR THE '+k.who.toUpperCase(),{jc:'right',after:0})]]],{});
 const dep=()=>'I, '+c.pname+', '+String(c.ppart||'').replace(/^.*?(S\/o|D\/o|W\/o)/i,'$1').replace(/\n/g,' ');
 const VER=n=>P('VERIFICATION',{b:1,jc:'center',keep:1})+P('I, '+c.pname+', the above named deponent, do hereby verify that the contents of paragraphs 1 to '+n+' of the aforesaid affidavit are true to my personal knowledge and belief. I have verified and signed on this ____ day of __________ '+c.year+' at '+c.place+'.')+P('DEPONENT',{jc:'right'});
 const AFF=(bm,paras,pb=1)=>CH({pb,bm})+SHORT()+P('AFFIDAVIT',{b:1,jc:'center',keep:1})+P(dep()+', do hereby affirm on oath as under:-')+paras.map((t,i)=>NUM((i+1)+'.',t)).join('')+P('DEPONENT',{jc:'right'})+VER(paras.length);
 const ev=L(c.events).map(l=>{const [d,...r]=l.split('|');return [d.trim(),r.join('|').trim()]});
 const alist=Object.values(m),hasSyn=writ||ev.length||c.synopsis,iaN={stay:'INTERIM RELIEF',condone:'CONDONATION OF DELAY',custom:(c.iaTitle||'APPLICATION').toUpperCase()}[c.ia];
 const fl=bm=>['<w:p><w:pPr><w:jc w:val="center"/></w:pPr>'+FLD(bm)+'</w:p>'];let x='';
 x+=CH()+SHORT()+P('INDEX',{b:1,u:1,jc:'center',keep:1});
 const idx=[['Sr. No.','PARTICULARS','ANNEXURE','PAGE NO.']];let n=0;const row=(t,a,p)=>idx.push([String(++n),t,a||'',p||'']);
 if(hasSyn)row('Synopsis with Dates & Events','',fl('bm_syn'));row(k.d+(writ?' with certificate':''),'',fl('bm_pet'));if(c.ia)row('Application for '+iaN.toLowerCase().replace(/^./,s=>s.toUpperCase())+', with affidavit','',fl('bm_ia'));row('Affidavit in support','',fl('bm_aff'));
 alist.forEach(a=>row('Copy of '+a.d,a.mark+(a.colly?' (Colly.)':'')));row('Vakalatnama');
 x+=T([8,57,20,15],idx,{b:1,h:1,jc:['center','left','center','center']})+sig();
 if(hasSyn)x+=CH({pb:1,bm:'bm_syn'})+SHORT()+P('SYNOPSIS',{b:1,jc:'center',keep:1})+P(R(c.synopsis))+(c.laws?P('Relevant provisions of law: '+c.laws):'')+(c.auth?P('Authorities relied on: '+c.auth):'')+(ev.length?P('LIST OF DATES & EVENTS',{b:1,jc:'center',keep:1})+T([24,76],[['DATE','EVENT'],...ev.map(r=>[r[0],R(r[1])])],{b:1,h:1,jc:['center','left']}):'')+sig();
 const rc=resp.map((r,i)=>P((resp.length>1?(i+1)+'. ':'')+r.replace(/^\d+[.)]\s*/,''),{jc:'left',after:60}));
 x+=CH({pb:1,bm:'bm_pet'})+P('DISTRICT: '+(c.district||'').toUpperCase(),{b:1,u:1,jc:'center',after:60})+T([27,4,69],[[k.pl,':',c.ppart]],{jc:['left','center','left']})+P('VERSUS',{b:1,jc:'center'})+T([27,4,69],[[k.rl,':',rc]],{});
 if(k.crim)x+=['Case No./B.A. No.: '+(c.baNo||''),'Crime No.: '+(c.crimeNo||''),'Police Station: '+(c.ps||''),'Offence u/s: '+(c.offence||'')].map(t=>P(t,{jc:'right',after:0})).join('')+P('',{after:60});
 x+=P(c.title||k.t,{b:1,jc:'center',keep:1});
 if(writ){const H=(q,t)=>P(q+') '+t,{b:1,keep:1,jc:'left'});
  x+=H(1,'PARTICULARS OF THE PETITIONER:')+P('As stated above in the cause title.')+H(2,'PARTICULARS OF THE RESPONDENTS:')+P('As stated above in the cause title.')+H(3,'PARTICULARS OF THE CAUSE/ORDER AGAINST WHICH THE PETITION IS MADE:')+P(R(c.orderTxt))+P('SUBJECT MATTER IN BRIEF:',{b:1,keep:1,jc:'left'})+P(R(c.brief))+H(4,'WHETHER CAVEAT FILED. IF YES, WHETHER COPY OF THE PETITION SUPPLIED TO THE CAVEATOR:')+P(c.caveat)+H(5,'DETAILS OF REMEDIES EXHAUSTED:')+P(c.remedies)+H(6,'MATTER NOT PREVIOUSLY FILED OR PENDING WITH ANY OTHER COURT OF LAW:')+P(c.prev)+H(7,'DELAY, IF ANY, IN FILING THE PETITION:')+P(c.delay);
  [[8,'FACTS OF THE CASE:',c.facts],[9,'GROUNDS:',c.grounds],[10,'RELIEF(S) SOUGHT:',c.reliefs]].forEach(([q,t,v])=>{x+=H(q,t);L(v).forEach((l,i)=>x+=NUM(q+'.'+(i+1),R(l)))});
  x+=P('An affidavit in support of this writ petition is attached herewith.');
 }else{
  if(c.courtBelow)x+=P('Court and order challenged: '+R(c.courtBelow));if(c.valueApp)x+=P('Value of appeal and court fee: '+c.valueApp);
  x+=P('The '+k.who+' most humbly and respectfully submits as under:-');let q=0;
  L(c.facts).forEach(l=>x+=NUM((++q)+'.',R(l)));
  if(c.sqol)x+=P('SUBSTANTIAL QUESTION(S) OF LAW',{b:1,jc:'center',keep:1})+L(c.sqol).map((l,i)=>NUM('('+(i+1)+')',R(l))).join('');
  if(L(c.grounds).length)x+=P('GROUNDS',{b:1,jc:'center',keep:1})+L(c.grounds).map(l=>NUM((++q)+'.',R(l))).join('');
  x+=P('PRAYER',{b:1,jc:'center',keep:1})+P('It is therefore most humbly prayed that this Hon\u2019ble Court may kindly be pleased to:-')+L(c.reliefs).map((l,i)=>NUM('('+String.fromCharCode(97+i)+')',R(l))).join('')+P('An affidavit in support is annexed herewith.');
 }
 x+=sig()+P('CERTIFICATE',{b:1,jc:'center',keep:1})+P('It is certified that due care has been taken to comply with the provisions of the Chhattisgarh High Court Rules.')+sig();
 /* optional interim application (R.46) with affidavit (R.126) */
 if(c.ia){x+=CH({pb:1,bm:'bm_ia',line:'I.A. NO. ________ OF '+c.year})+P('IN',{b:1,jc:'center',after:0})+P(cn,{b:1,jc:'center'})+SHORT()+P('APPLICATION FOR '+iaN,{b:1,jc:'center',keep:1})+P('The above named '+k.who+' most humbly and respectfully begs to submit as under:-');let g=0;
  L(c.iaGrounds).forEach(l=>x+=NUM((++g)+'.',R(l)));if(c.ia!=='condone'&&c.caveat)x+=NUM((++g)+'.',c.caveat);
  x+=P('PRAYER',{b:1,jc:'center',keep:1})+L(c.iaPrayer).map(l=>P(R(l),{ind:720,hang:0})).join('')+sig();
  x+=AFF(null,['That I am the '+k.who+' in the main matter and as such I am fully conversant with the facts and circumstances of the case.','That the contents of the accompanying application have been drafted by my counsel as per my instructions, and I have understood the same.','That the contents of the application are true to my personal knowledge and belief, for which this affidavit is executed.'])}
 /* main affidavit */
 const pa=k.aff==='bail'?['That, '+(c.prev||'[state whether this is the first, second or subsequent bail application and that none is pending]'),'That, I am the applicant in the instant application and as such I am fully conversant with the facts of the case.','That, I have engaged Mr. '+(c.counsel||'__________')+', Advocate, as my counsel to move and argue the application before this Hon\u2019ble Court on my behalf.','That, '+(c.coacc||'[state whether any co-accused\u2019s bail application is pending or disposed of in the High Court, or that there is no co-accused]'),'That the statement of facts in the application is true to my personal knowledge.']:writ?['That I am the petitioner in the instant petition and as such I am fully conversant with the facts and circumstances of the case.','That my counsel has drafted the contents of the instant writ petition as per my instructions, and I have understood the same.','That the contents of the writ petition from paragraph 1 to 10 are true to my personal knowledge and belief, for which this affidavit is executed.']:['That I am the '+k.who+' in the instant matter and as such I am fully conversant with the facts and circumstances of the case.','That the contents of the instant matter have been drafted by my counsel as per my instructions, and I have understood the same.','That the statement of facts is true and correct to my personal knowledge and belief.'];
 x+=AFF('bm_aff',pa);
 const NS='xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"';
 return {doc:'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document '+NS+'><w:body>'+x+'<w:sectPr><w:pgSz w:w="12240" w:h="20160"/><w:pgMar w:top="2880" w:right="1440" w:bottom="1440" w:left="2880" w:header="720" w:footer="720" w:gutter="0"/></w:sectPr></w:body></w:document>',errors:e}}
const CRCT=(()=>{const t=[];for(let n=0;n<256;n++){let c=n;for(let k=0;k<8;k++)c=c&1?0xEDB88320^(c>>>1):c>>>1;t[n]=c>>>0}return t})();
const crc=b=>{let c=-1;for(let i=0;i<b.length;i++)c=CRCT[(c^b[i])&255]^(c>>>8);return (c^-1)>>>0};
function zip(files){const en=new TextEncoder(),parts=[],cd=[];let off=0;files.forEach(([n,t])=>{const nb=en.encode(n),d=en.encode(t),cr=crc(d),h=new DataView(new ArrayBuffer(30));h.setUint32(0,0x04034b50,true);h.setUint16(4,20,true);h.setUint16(6,0x800,true);h.setUint16(12,0x21,true);h.setUint32(14,cr,true);h.setUint32(18,d.length,true);h.setUint32(22,d.length,true);h.setUint16(26,nb.length,true);parts.push(new Uint8Array(h.buffer),nb,d);
 const c=new DataView(new ArrayBuffer(46));c.setUint32(0,0x02014b50,true);c.setUint16(4,20,true);c.setUint16(6,20,true);c.setUint16(8,0x800,true);c.setUint16(14,0x21,true);c.setUint32(16,cr,true);c.setUint32(20,d.length,true);c.setUint32(24,d.length,true);c.setUint16(28,nb.length,true);c.setUint32(42,off,true);cd.push(new Uint8Array(c.buffer),nb);off+=30+nb.length+d.length});
 const cs=cd.reduce((a,x)=>a+x.length,0),z=new DataView(new ArrayBuffer(22));z.setUint32(0,0x06054b50,true);z.setUint16(8,files.length,true);z.setUint16(10,files.length,true);z.setUint32(12,cs,true);z.setUint32(16,off,true);return new Blob([...parts,...cd,new Uint8Array(z.buffer)],{type:'application/vnd.openxmlformats-officedocument.wordprocessingml.document'})}
function docx(c){const b=build(c),W='xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"',H='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>';
 return zip([['[Content_Types].xml',H+'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/><Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/></Types>'],
 ['_rels/.rels',H+'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>'],
 ['word/_rels/document.xml.rels',H+'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/></Relationships>'],
 ['word/styles.xml',H+'<w:styles '+W+'><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:cs="Mangal"/><w:sz w:val="28"/><w:szCs w:val="28"/></w:rPr></w:rPrDefault></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style></w:styles>'],
 ['word/settings.xml',H+'<w:settings '+W+'><w:updateFields w:val="true"/></w:settings>'],['word/document.xml',b.doc]])}
/* ---------- search ---------- */
const flat=c=>F.map(f=>c[f[0]]||'').join('\n');
const strip=h=>{try{return new DOMParser().parseFromString(h,'text/html').body.textContent.replace(/\s+/g,' ')}catch(e){return ''}};
async function search(q){const T=(q.toLowerCase().match(/[\p{L}\p{N}.\/]+/gu)||[]);if(!T.length)return[];const docs=(await all()).map(c=>({src:'Case',title:(c.pname||'Untitled')+' '+(c.caseNo||''),text:flat(c).replace(/\s+/g,' '),href:'#cases-'+c.id}));
 ldb.all().forEach(r=>docs.push({src:ldb.LABEL[r.type]||'Draft',title:r.name||'Draft',text:strip((r.data&&r.data.html)||''),href:'#e-'+ldb.TYPES.indexOf(r.type)+'-'+r.id}));
 return docs.map(d=>{const l=d.text.toLowerCase();let s=0;T.forEach(t=>{let i=-1,n=0;while((i=l.indexOf(t,i+1))>=0&&n<40)n++;s+=n});if(T.every(t=>l.includes(t)))s+=10;const j=l.indexOf(T[0]);d.sn=j<0?'':'…'+d.text.slice(Math.max(0,j-70),j+130)+'…';d.s=s;return d}).filter(d=>d.s>0).sort((a,b)=>b.s-a.s).slice(0,25)}
/* ---------- page ---------- */
async function page(){PRO.nav();const b=document.createElement('div');b.className='pg';document.body.append(b);let cur=null;
 const hid=location.hash.match(/^#cases-(.+)$/);
 const draw=async()=>{const cs=(await all()).sort((a,b)=>(b.updated||0)-(a.updated||0)),today=new Date();today.setHours(0,0,0,0);
  const up=cs.filter(c=>dt(c.nextDate)).map(c=>({c,d:dt(c.nextDate)})).filter(x=>x.d<=new Date(+today+30*864e5)).sort((a,b)=>a.d-b.d);
  b.innerHTML='<h2>Cases</h2><div class="card"><b>Search all cases and drafts</b><p><input id="q" placeholder="e.g. 103(1) BNS, Surguja, promotion" style="width:70%;padding:7px"> <button class="pb" id="qb">Search</button></p><div id="qr"></div></div>'
  +'<div class="card"><b>Hearing diary (next 30 days and overdue)</b>'+(up.length?'<table class="pt"><tr><th>Date</th><th>Case</th><th></th></tr>'+up.map(x=>'<tr><td>'+X(x.c.nextDate)+(x.d<today?' <b style="color:#b00">overdue</b>':'')+'</td><td>'+X((x.c.pname||'')+' '+(x.c.caseNo||''))+'</td><td><a href="#cases-'+x.c.id+'">Open</a></td></tr>').join('')+'</table>':'<p>No dates in the next 30 days.</p>')+'</div>'
  +'<p><button class="pb" id="nc">New case</button></p>'+(cs.length?'<table class="pt"><tr><th>Petitioner</th><th>Type</th><th>Case no.</th><th>Next date</th><th></th></tr>'+cs.map(c=>'<tr><td>'+X(c.pname)+'</td><td>'+X(c.kind)+'</td><td>'+X(c.caseNo)+'</td><td>'+X(c.nextDate)+'</td><td><button data-o="'+c.id+'" title="Open this case">Open</button> <button data-d="'+c.id+'" title="Delete this case">Delete</button></td></tr>').join('')+'</table>':'<p>No cases yet. A case holds the parties, facts, grounds, annexures and dates once; the petition, index, synopsis, affidavit and certificate are generated from it.</p>')+'<div id="ed"></div>';
  $('#nc').onclick=()=>{cur=Object.assign({id:ldb.newId(),created:Date.now()},DEF);edit()};
  b.querySelectorAll('[data-o]').forEach(e=>e.onclick=()=>{cur=cs.find(c=>c.id===e.dataset.o);edit()});
  b.querySelectorAll('[data-d]').forEach(e=>e.onclick=async()=>{if(confirm('Delete this case?')){await del(e.dataset.d);cur=null;draw()}});
  $('#qb').onclick=async()=>{const r=await search($('#q').value);$('#qr').innerHTML=r.length?'<table class="pt">'+r.map(d=>'<tr><td><a href="'+d.href+'"><b>'+X(d.title)+'</b></a><br><small>'+X(d.src)+' · '+X(d.sn)+'</small></td></tr>').join('')+'</table>':'<p>No matches.</p>'};$('#q').onkeydown=e=>{if(e.key==='Enter')$('#qb').click()};
  if(hid&&!cur){cur=cs.find(c=>c.id===hid[1]);if(cur)edit()}};
 const edit=()=>{const c=cur,vis=f=>!f[4]?true:f[4]==='ia'?!!c.ia:new RegExp('^('+f[4]+')$').test(c.kind),libs=ldb.all().sort((a,b)=>(b.updated||0)-(a.updated||0));
  const ctl=f=>f[2]==='sel'?'<select data-k="kind">'+Object.keys(K).map(q=>'<option value="'+q+'">'+K[q].d+'</option>').join('')+'</select>':f[2]==='sel2'?'<select data-k="ia"><option value="">None</option><option value="stay">Interim relief / stay</option><option value="condone">Condonation of delay</option><option value="custom">Other (custom title)</option></select>':f[2]==='a'?'<textarea data-k="'+f[0]+'" rows="'+f[3]+'" style="width:100%"></textarea>':'<input data-k="'+f[0]+'" style="width:100%;padding:6px">';
  $('#ed').innerHTML='<div class="card"><h3>'+X(c.pname||'New case')+'</h3>'+F.filter(vis).map(f=>'<p><label>'+f[1]+'<br>'+ctl(f)+'</label></p>').join('')
  +'<h4>Linked library drafts</h4>'+((c.links||[]).map(l=>'<p><a href="#e-'+ldb.TYPES.indexOf(l.type)+'-'+l.id+'" title="Open the linked draft">'+X(l.name)+'</a> <button data-ul="'+l.id+'" title="Remove this link">Unlink</button></p>').join('')||'<p>None yet.</p>')+'<p><select id="ls"><option value="">Choose a draft in the library…</option>'+libs.map(r=>'<option value="'+r.id+'">'+X((r.name||'Draft')+' ('+(ldb.LABEL[r.type]||r.type)+')')+'</option>').join('')+'</select> <button id="la" title="Link the chosen draft to this case">Link</button></p>'
  +'<p><button class="pb" id="sv" title="Save this case">Save</button> <button class="pb" id="ck" title="Run the Rules checklist for this draft type">Check against the Rules</button> <button class="pb" id="gn" title="Download the full set as a Word file">Generate .docx</button></p><div id="rs"></div></div>';
  b.querySelectorAll('[data-k]').forEach(e=>{e.value=c[e.dataset.k]||'';e.oninput=()=>c[e.dataset.k]=e.value;if(e.tagName==='SELECT')e.onchange=()=>{c[e.dataset.k]=e.value;if(e.dataset.k==='kind'&&!c.touched)Object.assign(c,{});edit()}});
  const save=async()=>{if(!c.pname)return alert('Enter the party short title first');await put(c);return true};
  $('#la').onclick=async()=>{const r=ldb.all().find(x=>x.id===$('#ls').value);if(!r)return;c.links=(c.links||[]).filter(l=>l.id!==r.id).concat([{id:r.id,type:r.type,name:r.name||'Draft'}]);if(c.pname)await put(c);edit()};
  b.querySelectorAll('[data-ul]').forEach(e=>e.onclick=async()=>{c.links=c.links.filter(l=>l.id!==e.dataset.ul);if(c.pname)await put(c);edit()});
  $('#sv').onclick=async()=>{if(await save()){await draw();edit();$('#rs').innerHTML='<p>Saved.</p>'}};
  $('#ck').onclick=()=>{const r=check(c),ic={ok:'✔',fail:'✖',warn:'⚠',manual:'☐'};$('#rs').innerHTML='<table class="pt">'+r.map(q=>'<tr><td>'+ic[q.st]+'</td><td><b>'+X(q.ref)+'</b></td><td>'+X(q.rule)+'</td><td>'+X(q.msg)+'</td></tr>').join('')+'</table><small>Rule numbers are from the Chhattisgarh High Court Rules, 2007 (as on 10.01.2025) you supplied. ☐ marks something to confirm by hand. Checks are aids; confirm against the current Rules.</small>'};
  $('#gn').onclick=async()=>{if(!await save())return;const r=check(c);if(r.some(q=>q.st==='fail')){$('#ck').click();if(!confirm('Some checks failed. Generate anyway?'))return}const a=document.createElement('a');a.href=URL.createObjectURL(docx(c));a.download=(c.pname||'case').replace(/[^\w\-]+/g,'_')+'_'+c.kind+'.docx';a.click();$('#rs').insertAdjacentHTML('afterbegin','<p>Generated. Word will ask to update fields on opening; choose Yes so the index page numbers fill in.</p>')}};
 draw()}
return {page,docx,check,search,build,K,RULES}})();
