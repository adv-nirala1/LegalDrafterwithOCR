const CMP=(()=>{
const $=s=>document.querySelector(s),X=s=>String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
const rq=r=>new Promise((a,b)=>{r.onsuccess=()=>a(r.result);r.onerror=()=>b(r.error)});
const open=(n,s,kp)=>new Promise((ok,no)=>{const q=indexedDB.open(n,1);q.onupgradeneeded=()=>q.result.createObjectStore(s,{keyPath:kp});q.onsuccess=()=>ok(q.result);q.onerror=()=>no(q.error)});
const putTo=async(n,s,kp,rec)=>{const d=await open(n,s,kp),t=d.transaction(s,'readwrite');t.objectStore(s).put(rec);return new Promise(r=>t.oncomplete=r)};
const flatP=P=>P.flatMap(p=>typeof p==='string'?[p]:p.table.map(r=>r.join(' | ')));
const norm=s=>s.toLowerCase().replace(/[^\p{L}\p{N}\s]/gu,' ').replace(/\s+/g,' ').trim();
const sim=(a,b)=>{const A=new Set(norm(a).split(' ')),B=new Set(norm(b).split(' '));if(A.size<1||B.size<1)return 0;let i=0;A.forEach(w=>B.has(w)&&i++);return i/(A.size+B.size-i)};
const TOK=s=>s.match(/[^\s,;:()]+|[,;:()]/g)||[];
const JOIN=t=>t.join(' ').replace(/ ([,;:)])/g,'$1').replace(/\( /g,'(');
/* align paragraphs of B to reference A (dynamic programming over similarity) */
function align(A,B,th=0.4){const n=A.length,m=B.length,S=Array.from({length:n+1},()=>new Float64Array(m+1)),Q=[];
 for(let i=1;i<=n;i++){Q[i]=[];for(let j=1;j<=m;j++){const s=sim(A[i-1],B[j-1]);Q[i][j]=s;S[i][j]=Math.max(S[i-1][j],S[i][j-1],s>=th?S[i-1][j-1]+s:-1)}}
 const map=new Array(n).fill(null);let i=n,j=m;while(i>0&&j>0){const s=Q[i][j];if(s>=th&&Math.abs(S[i][j]-(S[i-1][j-1]+s))<1e-9){map[i-1]=j-1;i--;j--}else if(S[i-1][j]>=S[i][j-1])i--;else j--}return map}
/* token-level diff of two paragraphs: returns equal-token pairs */
function tokPairs(a,b){const n=a.length,m=b.length,D=Array.from({length:n+1},()=>new Uint16Array(m+1));for(let i=n-1;i>=0;i--)for(let j=m-1;j>=0;j--)D[i][j]=a[i]===b[j]?D[i+1][j+1]+1:Math.max(D[i+1][j],D[i][j+1]);
 const p=[];let i=0,j=0;while(i<n&&j<m){if(a[i]===b[j]){p.push([i,j]);i++;j++}else if(D[i+1][j]>=D[i][j+1])i++;else j++}return p}
function compare(drafts){ // drafts: [{name,paras}] ; first is the reference
 const P=drafts.map(d=>flatP(d.paras)),A=P[0],others=P.slice(1),maps=others.map(B=>align(A,B)),items=[],vars={},order=[];
 const addVar=(vals,ctx)=>{const key=JSON.stringify(vals);if(!vars[key]){vars[key]={id:'v'+(order.length+1),vals,uses:0,ctx};order.push(key)}vars[key].uses++;return vars[key].id};
 let i=0;while(i<A.length){const ms=maps.map(m=>m[i]);
  if(ms.every(x=>x==null)){let e=i;while(e<A.length&&maps.every(m=>m[e]==null))e++;
   const blk=[A.slice(i,e)];maps.forEach((m,k)=>{let pj=-1;for(let q=i-1;q>=0;q--)if(m[q]!=null){pj=m[q];break}let nj=others[k].length;for(let q=e;q<A.length;q++)if(m[q]!=null){nj=m[q];break}blk.push(others[k].slice(pj+1,nj))});
   items.push({k:'free',id:'free'+(items.filter(x=>x.k==='free').length+1),per:blk});i=e;continue}
  const ta=TOK(A[i]),flag=new Array(ta.length).fill(false),pair=[];
  maps.forEach((m,k)=>{if(m[i]==null){pair[k]=null;return}const tb=TOK(others[k][m[i]]),pr=tokPairs(ta,tb);pair[k]={tb,pr};const eq=new Set(pr.map(x=>x[0]));ta.forEach((_,q)=>{if(!eq.has(q))flag[q]=true})});
  if(!flag.some(Boolean)){items.push({k:'const',text:A[i]});i++;continue}
  if(flag.filter(Boolean).length/ta.length>0.4){const blk=[[A[i]]];maps.forEach((m,k)=>blk.push(m[i]==null?[]:[others[k][m[i]]]));items.push({k:'free',id:'free'+(items.filter(x=>x.k==='free').length+1),per:blk});i++;continue}
  const parts=[];let q=0;while(q<ta.length){if(!flag[q]){let e=q;while(e<ta.length&&!flag[e])e++;parts.push({c:ta.slice(q,e)});q=e}else{let e=q;while(e<ta.length&&flag[e])e++;
    const vals=[JOIN(ta.slice(q,e))];pair.forEach(pp=>{if(!pp){vals.push('');return}const mb=new Map(pp.pr);let pj=-1;for(let z=q-1;z>=0;z--)if(mb.has(z)){pj=mb.get(z);break}let nj=pp.tb.length;for(let z=e;z<ta.length;z++)if(mb.has(z)){nj=mb.get(z);break}vals.push(JOIN(pp.tb.slice(pj+1,nj)))});
    parts.push({v:addVar(vals,A[i])});q=e}}
  items.push({k:'para',parts});i++}
 return {items,vars:order.map(k=>vars[k]),names:drafts.map(d=>d.name)}}
/* name variables using the field extractor on the reference draft */
function nameVars(res,refPlain){const f=PRO.fields(refPlain),used={};const hit=v=>{for(const k of Object.keys(f)){if(f[k]&&(f[k]===v||(v.length>=8&&f[k].includes(v))))return k}return null};
 res.vars.forEach(v=>{const a=v.vals[0];let n=hit(a);if(!n)n=/^\d{1,2}[.\/-]\d{1,2}[.\/-]\d{2,4}$/.test(a)?'date':/\d/.test(a)?'number':'text';used[n]=(used[n]||0)+1;v.name=used[n]>1||['date','number','text'].includes(n)?n+'_'+used[n]:n})}
const tmplText=(res,sep)=>res.items.map(it=>it.k==='const'?it.text:it.k==='free'?'{{'+it.id+'}}':it.parts.map(p=>p.c?JOIN(p.c):'{{'+(res.vars.find(v=>v.id===p.v)||{}).name+'}}').join(' ').replace(/ ([,;:)])/g,'$1')).join(sep||'\n')
/* structure-based case extractor: reads one draft into the case model */
const KMAP={abail:'ABAIL',bail:'BAIL',contempt:'CONT',wpc:'WPC',pil:'WPC',wps:'WPS',second_appeal:'SA',criminal_revision:'CRR',crmp:'CRMP'};
const HEAD=[[/^synopsis\b/i,'synopsis'],[/^(list of )?dates?\s*(&|and)\s*events/i,'events'],[/^facts\b/i,'facts'],[/^grounds?\b/i,'grounds'],[/^(relief|prayer)/i,'reliefs'],[/^affidavit$/i,'aff'],[/^index$/i,'index'],[/^certificate$/i,'cert'],[/^verification$/i,'ver'],[/^subject matter in brief/i,'brief']];
function parseCase(paras){const sec={pre:[]},ann={},annTxt=[];let cur='pre';const num=s=>s.replace(/^\(?[0-9ivx]+(\.\d+)*[.)]\s+/i,'').replace(/^\([a-z]\)\s+/,'');
 const events=[];
 paras.forEach(p=>{if(typeof p!=='string'){const rows=p.table;rows.forEach(r=>{const a=(r[2]||'').trim(),m=/^([A-Z]{1,2})[\/-](\d+)/.exec(a);if(m&&r.length>=3)ann['a'+m[2]]={mark:a.replace(/\s*\(.*$/,''),d:(r[1]||'').replace(/^(a\s+)?copy of\s+/i,'').trim(),colly:/colly/i.test(a)};
   else if(/^\d{1,2}[.\/-]\d{1,2}[.\/-]\d{4}/.test((r[0]||'').trim())&&r.length>=2)events.push(r[0].trim()+' | '+r.slice(1).join(' ').trim())});return}
  const s=p.trim().replace(/^\d+\)?\s*(?=[A-Z])/,'');let h=null;if(s.length<95)for(const [re,n] of HEAD)if(re.test(s.replace(/[:\-]+$/,''))){h=n;break}
  if(h){cur=h;return}(sec[cur]=sec[cur]||[]).push(p.trim())});
 let txt=paras.filter(p=>typeof p==='string').join('\n'),flatT=flatP(paras).join('\n');
 Object.entries(ann).forEach(([k,a])=>{txt=txt.split(new RegExp('Annexure\\s*[:\\-]?\\s*'+a.mark.replace(/[\/\-]/g,'[\\/\\-]'),'g')).join('{a:'+k+'}')});
 const fx=PRO.fields(flatT),kind=KMAP[PRO.classify(flatT)]||'WPS',clip=a=>(a||[]).filter(l=>!/^(an affidavit|bilaspur|date|counsel|place|dated)\b/i.test(l)&&!/COUNSEL FOR/i.test(l)).map(num).map(l=>{Object.entries(ann).forEach(([k,a])=>{l=l.replace(new RegExp('Annexure\\s*[:\\-]?\\s*'+a.mark.replace(/[\/\-]/g,'[\\/\\-]'),'g'),'{a:'+k+'}')});return l});
 const intro=(sec.pre||[]).findIndex(l=>/submits? as under|begs? to submit/i.test(l)),pre=sec.pre||[];
 let facts=clip(sec.facts);if(!facts.length&&intro>=0)facts=clip(pre.slice(intro+1).filter(l=>/^\d+[.)]\s/.test(l)));
 const resp=[];pre.forEach((l,i)=>{if(/^respondents?\b|^non-applicant/i.test(l)){const r=l.replace(/^[A-Za-z\- ]+:?\s*:?\s*/,'');if(r)resp.push(r);for(let q=i+1;q<pre.length&&/^\d+[.)]\s/.test(pre[q]);q++)resp.push(pre[q].replace(/^\d+[.)]\s*/,''))}});
 const ppart=fx.pname?[fx.pname,fx.pfather?'S/o '+fx.pfather:'',fx.page?'aged about '+fx.page+' years':'',fx.paddr?'R/o '+fx.paddr:''].filter(Boolean).join(', '):'';
 return {id:ldb.newId(),created:Date.now(),kind,year:String(new Date().getFullYear()),place:fx.place||'BILASPUR',district:fx.district||'',counsel:fx.counsel||'',date:fx.date||'',pname:fx.pname||'',ppart,resp:resp.join('\n'),
  crimeNo:fx.crime_no||'',ps:fx.ps||'',offence:fx.sections||'',baNo:fx.case_no||'',synopsis:(sec.synopsis||[]).join(' '),brief:(sec.brief||[]).join(' '),events:events.join('\n'),facts:facts.join('\n'),grounds:clip(sec.grounds).join('\n'),reliefs:clip(sec.reliefs).join('\n'),
  annex:Object.entries(ann).map(([k,a])=>k+' | '+a.d+(a.colly?' | colly':'')).join('\n'),caveat:'No notice of any caveat has been received with regard to this matter.',prev:'',source:'compare'}}
/* ---------- page ---------- */
function page(){PRO.nav();const b=document.createElement('div');b.className='pg';b.innerHTML='<h2>Compare drafts</h2><p>Choose 2 or 3 of your own drafts of the <b>same type</b> (Word, PDF, text). The first is the reference. Text that is the same in every draft is fixed; parts that change become fields; long passages that differ become free-text blocks. You can then save a template, turn any draft into a Case, or add it to the Library.</p><div class="drop" id="dz">Choose 2 or 3 files (the first is the reference)</div><input id="fi" type="file" multiple accept=".docx,.pdf,.txt,.md" hidden><div id="out"></div>';document.body.append(b);
 let D=[],R=null;
 const show=()=>{const nC=R.items.filter(x=>x.k==='const').length,nP=R.items.filter(x=>x.k==='para').length,nF=R.items.filter(x=>x.k==='free').length,tot=R.items.length;
  const prev=R.items.map(it=>it.k==='const'?'<p>'+X(it.text)+'</p>':it.k==='free'?'<p style="background:#fff3cd;border-left:4px solid #e0a800;padding:3px 6px">[free-text block: '+it.id+'] '+X((it.per[0][0]||'').slice(0,110))+'…</p>':'<p>'+it.parts.map(p=>p.c?X(JOIN(p.c)):'<mark title="'+X((R.vars.find(v=>v.id===p.v)||{}).name)+'">'+X(R.vars.find(v=>v.id===p.v).vals[0])+'</mark>').join(' ')+'</p>').join('');
  $('#out').innerHTML='<div class="card"><b>Result:</b> '+tot+' blocks · '+nC+' fixed · '+nP+' with fields · '+nF+' free-text · '+R.vars.length+' distinct fields</div><div class="card"><b>Fields found</b> (rename if you like)<table class="pt"><tr><th>Field</th>'+R.names.map(n=>'<th>'+X(n)+'</th>').join('')+'<th>Used</th></tr>'+R.vars.map((v,i)=>'<tr><td><input data-n="'+i+'" value="'+X(v.name)+'"></td>'+v.vals.map(x=>'<td>'+X(x)+'</td>').join('')+'<td>'+v.uses+'</td></tr>').join('')+'</table></div>'
  +'<div class="card"><b>Actions</b><p><button class="pb" id="st" title="Keep this template in the browser database">Save template</button> <button class="pb" id="dj" title="Download the template as a JSON file">Download template (.json)</button> '+D.map((d,i)=>'<button class="pb" data-c="'+i+'" title="Read this draft into a new Case">Case from '+X(d.name)+'</button> <button class="pb" data-l="'+i+'" title="Add this draft to the Library">Library from '+X(d.name)+'</button>').join(' ')+'</p><div id="am"></div></div><div class="card"><b>Reference with fields marked</b><div style="max-height:360px;overflow:auto;font-size:13px">'+prev+'</div></div>';
  $('#out').querySelectorAll('[data-n]').forEach(e=>e.oninput=()=>R.vars[e.dataset.n].name=e.value.replace(/\W+/g,'_'));
  const tpl=()=>({format:'legal-drafter-template',version:1,created:Date.now(),type:PRO.classify(flatP(D[0].paras).join('\n')),sources:R.names,fields:R.vars.map(v=>({name:v.name,examples:v.vals,uses:v.uses})),text:tmplText(R)});
  $('#st').onclick=async()=>{const t=tpl();t.id=ldb.newId();await putTo('ld-templates','t','id',t);$('#am').textContent='Template saved ('+t.fields.length+' fields).'};
  $('#dj').onclick=()=>{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(tpl(),null,1)],{type:'application/json'}));a.download='template.json';a.click()};
  $('#out').querySelectorAll('[data-c]').forEach(e=>e.onclick=async()=>{const c=parseCase(D[e.dataset.c].paras);c.pname=c.pname||D[e.dataset.c].name.replace(/\.[^.]+$/,'');await putTo('ld-cases','c','id',c);$('#am').innerHTML='Case created. <a href="#cases-'+c.id+'">Open it</a> and review each field.'});
  $('#out').querySelectorAll('[data-l]').forEach(e=>e.onclick=async()=>{const d=D[e.dataset.l],fl=flatP(d.paras).join('\n'),vals=PRO.fields(fl),type=PRO.classify(fl),now=Date.now();vals.ctype=({wps:'service',wpc:'wpc',pil:'wpc',bail:'bail',abail:'abail'})[type]||'general';vals.documentType=type;
   await ldb.put({id:ldb.newId(),type,name:d.name.replace(/\.[^.]+$/,''),pname:vals.pname||'',ref:vals.crime_no||vals.case_no||'',created:now,updated:now,source:'compare',data:{format:'legal-drafter-draft',version:1,savedAt:new Date().toISOString(),values:vals,page:{k:'cg',paper:'legal',font:'Times New Roman'},showMargins:true,html:PRO.html(d.paras,vals)}});$('#am').innerHTML='Added to the Library as "'+X(d.name)+'".'})};
 const take=async fs=>{if(fs.length<2||fs.length>3){$('#out').innerHTML='<p>Please choose 2 or 3 files.</p>';return}D=[];$('#out').innerHTML='<p>Reading…</p>';
  try{for(const f of fs){const r=await PRO.readFile(f);D.push({name:f.name,paras:r.blocks||PRO.toParas(r.t,r.re)})}R=compare(D);nameVars(R,flatP(D[0].paras).join('\n'));show()}catch(e){$('#out').innerHTML='<p>Could not compare: '+X(e.message)+'</p>'}};
 $('#dz').onclick=()=>$('#fi').click();$('#fi').onchange=e=>take([...e.target.files]);$('#dz').ondragover=e=>e.preventDefault();$('#dz').ondrop=e=>{e.preventDefault();take([...e.dataTransfer.files])}}
return {page,compare,parseCase,align,tmplText}})();
