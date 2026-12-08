
const $=s=>document.querySelector(s),esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const IC=n=>'<svg class="ic"><use href="#i-'+n+'"/></svg>';let st={t:location.hash.slice(1)||'all',q:'',sort:'updated'};
function toast(m){const t=$('#toast');t.textContent=m;t.style.display='block';clearTimeout(t._t);t._t=setTimeout(()=>t.style.display='none',2600)}
function dl(name,obj){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(obj,null,2)],{type:'application/json'}));a.download=name;document.body.append(a);a.click();a.remove()}
function dlWord(record){
 const data=record.data;if(!data||data.format!=='legal-drafter-draft'||typeof data.html!=='string')throw new Error('This draft has no supported Word content.');
 const raw=data.page||{},paper=['legal','a4','letter'].includes(raw.paper)?raw.paper:'legal',sizes={legal:[21.59,35.56],a4:[21,29.7],letter:[21.59,27.94]},fonts=['Times New Roman','Liberation Serif','Arial','Liberation Sans','Bitstream Charter','Bookman Old Style'],font=fonts.includes(raw.font)?raw.font:'Times New Roman';
 const profile=raw.k==='cg'?{T:4.5,R:3,B:3,L:4.5,size:14,hd:14,lh:1.5}:{T:Number(raw.T),R:Number(raw.R),B:Number(raw.B),L:Number(raw.L),size:Number(raw.size),hd:Number(raw.hd),lh:Number(raw.lh)};
 if(Object.values(profile).some(n=>!Number.isFinite(n)))throw new Error('This draft has invalid page settings.');
 const doc=new DOMParser().parseFromString(data.html,'text/html'),body=doc.body,values=data.values||{},allowed=new Set(['P','BR','B','STRONG','I','EM','U','S','SUB','SUP','SPAN','A','UL','OL','LI','TABLE','THEAD','TBODY','TFOOT','TR','TH','TD','IMG']),blocked=new Set(['SCRIPT','STYLE','IFRAME','OBJECT','EMBED','SVG','MATH','FORM','INPUT','BUTTON','LINK','META','BASE']);
 body.querySelectorAll('.pbk,.sel').forEach(el=>el.remove());
 body.querySelectorAll('.ph').forEach(el=>{const key=el.dataset.k,value=values[key]||el.textContent;if(key==='district'){const b=doc.createElement('b'),u=doc.createElement('u');u.textContent=value.toUpperCase();b.append(u);el.replaceWith(b)}else el.replaceWith(doc.createTextNode(value))});
 body.querySelectorAll('p[data-kind="cause-title"]').forEach(p=>{const label=p.querySelector('.party-label'),colon=p.querySelector('.party-colon'),name=p.querySelector('.party-name');if(!label||!colon||!name)return;const table=doc.createElement('table');table.className='party-table';const row=table.insertRow();[[label,'party-label'],[colon,'party-colon'],[name,'party-name']].forEach(([span,cls])=>{const cell=row.insertCell();cell.className=cls;cell.innerHTML=span.innerHTML;if(cls==='party-name')cell.style.textAlign='right'});p.replaceWith(table)});
 body.querySelectorAll('p.signature').forEach(p=>{const left=p.querySelector('.sig-left'),right=p.querySelector('.sig-right');if(!left||!right)return;const table=doc.createElement('table');table.className='signature-table';const row=table.insertRow(),l=row.insertCell(),r=row.insertCell();l.className='sig-left';r.className='sig-right';l.innerHTML=left.innerHTML;r.innerHTML=right.innerHTML;p.replaceWith(table)});
 function sanitize(node){
  [...node.children].forEach(el=>{if(blocked.has(el.tagName)){el.remove();return}sanitize(el);if(!allowed.has(el.tagName)){el.replaceWith(...el.childNodes);return}
   const cls=(el.getAttribute('class')||'').split(/\s+/),tag=el.tagName,kind=el.getAttribute('data-kind'),align=el.style.textAlign,href=el.getAttribute('href'),src=el.getAttribute('src'),id=el.getAttribute('id'),colSpan=el.getAttribute('colspan'),rowSpan=el.getAttribute('rowspan');[...el.attributes].forEach(a=>el.removeAttribute(a.name));
   if(tag==='P')el.className=cls.filter(x=>['h','signature','page-break','auto-added'].includes(x)).join(' ');
   if(tag==='TABLE'&&cls.some(x=>['party-table','signature-table'].includes(x)))el.className=cls.find(x=>['party-table','signature-table'].includes(x));
   if(['TD','TH'].includes(tag)&&cls.some(x=>['party-label','party-colon','party-name','sig-left','sig-right'].includes(x)))el.className=cls.find(x=>['party-label','party-colon','party-name','sig-left','sig-right'].includes(x));
   if(tag==='SPAN'&&cls.some(x=>['fluid','sig-left','sig-right','party-label','party-colon','party-name'].includes(x)))el.className=cls.find(x=>['fluid','sig-left','sig-right','party-label','party-colon','party-name'].includes(x));
   if(tag==='P'&&['fact','ground','deponent','cause-title','counsel-signature','place-date','page-break'].includes(kind))el.dataset.kind=kind;
   if(tag==='P'&&['left','center','right','justify'].includes(align))el.style.textAlign=align;
   if(/^annex-[a-z0-9-]+$/i.test(id||''))el.id=id;
   if(['TD','TH'].includes(tag)){if(/^\d+$/.test(colSpan||'')&&+colSpan<=20)el.colSpan=+colSpan;if(/^\d+$/.test(rowSpan||'')&&+rowSpan<=20)el.rowSpan=+rowSpan}
   if(tag==='A'&&href&&(/^(https?:|mailto:)/i.test(href)||/^#annex-[a-z0-9-]+$/i.test(href)))el.setAttribute('href',href);
   if(tag==='IMG'){if(src&&/^data:image\/(?:png|jpeg|gif|webp);base64,[a-z0-9+/]+=*$/i.test(src))el.setAttribute('src',src);else el.remove()}
  });
 }
 sanitize(body);
 const cm=x=>x.toFixed(2)+'cm',g=sizes[paper],pt=x=>(x*28.3465).toFixed(1)+'pt',css=`@page WordSection1{size:${pt(g[0])} ${pt(g[1])};mso-page-orientation:portrait;margin:${cm(profile.T)} ${cm(profile.R)} ${cm(profile.B)} ${cm(profile.L)}}
div.WordSection1{page:WordSection1}body{font-family:"${font}","Mangal";font-size:${profile.size}pt}
p{margin:0 0 10pt;line-height:${Math.round(profile.lh*100)}%;text-align:justify}p.h{text-align:center;font-weight:bold;font-size:${profile.hd}pt}
table{border-collapse:collapse;width:100%}td,th{border:1px solid #000;padding:3pt}table.party-table,table.signature-table{border:0;width:100%;margin:0 0 10pt}table.party-table td,table.signature-table td{border:0;padding:0 3pt;vertical-align:bottom}table.party-table .party-label{width:30%;font-weight:bold}table.party-table .party-colon{width:14px;text-align:center}table.party-table .party-name{text-align:right;white-space:pre-line}table.signature-table .sig-left{width:50%;white-space:pre-line}table.signature-table .sig-right{width:50%;white-space:pre-line;text-align:right}p.page-break{break-before:page;page-break-before:always;mso-break-type:page-break;display:block;height:1px;min-height:1px;line-height:1px;margin:0;padding:0;font-size:1pt;color:#fff}`;
 const escTitle=s=>String(s||'Draft').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
 const html='<html xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:w="urn:schemas-microsoft-com:office:word" xmlns="http://www.w3.org/TR/REC-html40"><head><meta charset="utf-8"><title>'+escTitle(record.name)+'</title><style>'+css+'</style></head><body><div class="WordSection1">'+body.innerHTML+'</div></body></html>';
 const a=document.createElement('a'),url=URL.createObjectURL(new Blob(['\ufeff'+html],{type:'application/msword'}));a.href=url;a.download=(record.name||'draft').replace(/[\\/:*?"<>|]/g,'_')+'.doc';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
function editorUrl(type,id){return '#e-'+ldb.TYPES.indexOf(type)+'-'+encodeURIComponent(id)}
function render(){const all=ldb.all(),cnt=t=>all.filter(r=>r.type===t).length;
 $('#nav2').innerHTML='<button data-t="all" class="'+(st.t==='all'?'on':'')+'"><span>All drafts</span><span class="cnt">'+all.length+'</span></button>'+ldb.TYPES.map(t=>'<button data-t="'+t+'" class="'+(st.t===t?'on':'')+'"><span>'+ldb.LABEL[t]+'</span><span class="cnt">'+cnt(t)+'</span></button>').join('');
 const typeSelect=$('#newType');if(!typeSelect.options.length)[...ldb.TYPES].sort((a,b)=>ldb.LABEL[a].localeCompare(ldb.LABEL[b])).forEach(t=>typeSelect.add(new Option(ldb.LABEL[t],t)));
 const q=st.q.toLowerCase();let rows=all.filter(r=>(st.t==='all'||r.type===st.t)&&(!q||((r.name||'')+' '+(r.pname||'')+' '+(r.ref||'')+' '+ldb.LABEL[r.type]).toLowerCase().includes(q)));
 rows.sort(st.sort==='name'?(a,b)=>(a.name||'').localeCompare(b.name||''):(a,b)=>(b.updated||0)-(a.updated||0));
 $('#list').innerHTML=rows.length?'<table class="l"><tr><th>Name</th><th class="hm">Party</th><th class="hm">Crime / B.A. no.</th><th>Type</th><th class="hm">Updated</th><th></th></tr>'+rows.map(r=>'<tr data-t="'+r.type+'" data-id="'+esc(r.id)+'"><td><a href="'+editorUrl(r.type,r.id)+'"><b>'+esc(r.name||'Untitled')+'</b></a></td><td class="hm">'+esc(r.pname)+'</td><td class="hm">'+esc(r.ref)+'</td><td><span class="tag">'+ldb.LABEL[r.type]+'</span></td><td class="hm">'+(r.updated?new Date(r.updated).toLocaleString('en-GB'):'')+'</td><td class="a"><button class="ib" data-a="open" title="Open">'+IC('open')+'</button><button class="ib" data-a="ren" title="Rename">'+IC('edit')+'</button><button class="ib" data-a="dup" title="Duplicate (identical new petition)">'+IC('dup')+'</button><button class="ib" data-a="word" title="Download Word file">'+IC('word')+'</button><button class="ib" data-a="del" title="Delete">'+IC('trash')+'</button></td></tr>').join('')+'</table>':'<div class="empty">'+(q?'No drafts match your search.':'No drafts here yet. Start one above.')+'</div>'}
$('#createDraft').onclick=()=>{const type=$('#newType').value,name=$('#newName').value.trim();try{sessionStorage.setItem('ldname',name)}catch(e){}location.hash='#n-'+ldb.TYPES.indexOf(type)};
$('#nav2').onclick=e=>{const b=e.target.closest('button');if(!b)return;st.t=b.dataset.t;location.hash=st.t;render()};
$('#q').oninput=e=>{st.q=e.target.value;render()};$('#sort').onchange=e=>{st.sort=e.target.value;render()};
$('#list').onclick=async e=>{const b=e.target.closest('button[data-a]');if(!b)return;const tr=b.closest('tr'),t=tr.dataset.t,id=tr.dataset.id,r=ldb.get(t,id);if(!r)return;const a=b.dataset.a;
 try{
  if(a==='open')location.hash=editorUrl(t,id);
  if(a==='ren'){const n=prompt('Rename draft',r.name||'');if(n){r.name=n.trim().slice(0,120);r.updated=Date.now();await ldb.put(r);render()}}
  if(a==='dup'){const c=JSON.parse(JSON.stringify(r));c.id=ldb.newId();c.history=[];c.name=(r.name||'Draft')+' (copy)';c.created=c.updated=Date.now();await ldb.put(c);toast('Copy created – review every fact and ground before use');render()}
  if(a==='word')dlWord(r);
  if(a==='del'&&confirm('Delete “'+(r.name||'this draft')+'” permanently?')){await ldb.del(t,id);render()}
 }catch(error){console.error('Library operation failed',error);toast('Could not update the library: '+error.message)}};
$('#bkAll').onclick=()=>{const stores={};ldb.TYPES.forEach(t=>stores[t]=ldb.list(t));dl('legal-drafter-library-'+new Date().toISOString().slice(0,10)+'.json',{format:'legal-drafter-library',version:1,stores})};
$('#bkIn').onchange=async e=>{const f=e.target.files[0];if(!f)return;try{const j=JSON.parse(await f.text());let n=0;
 if(j.format==='legal-drafter-library'){for(const t of Object.keys(j.stores||{}))for(const r of j.stores[t]||[])if(ldb.TYPES.includes(r.type)&&!ldb.get(r.type,r.id)){await ldb.put(r);n++}}
 else if(j.format==='legal-drafter-draft'){const v=j.values||{},candidate=v.documentType||v.ctype,t=candidate==='service'?'wps':ldb.TYPES.includes(candidate)?candidate:'general';await ldb.put({id:ldb.newId(),type:t,name:f.name.replace(/\.json$/i,''),pname:v.pname||'',ref:v.crime_no||'',created:Date.now(),updated:Date.now(),data:j});n=1}
 else throw new Error('Not a Legal Drafter file');toast(n+' draft(s) imported');render()}catch(x){toast('Import failed: '+x.message)}e.target.value=''};
ldb.ready.then(()=>{render();ldb.migrationWarnings.forEach(message=>toast(message))}).catch(error=>{console.error('Could not open the local draft database',error);$('#list').textContent='The local draft database could not be opened: '+error.message;toast('Draft database unavailable: '+error.message)});
