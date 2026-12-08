/* Legal Drafter local database. Drafts are categorized in one IndexedDB store. */
const ldb=(()=>{
 const TYPES=['bail','abail','wps','wpc','pil','general','second_appeal','condonation','interim','mcc','bail_objection','covering_memo','criminal_revision','crmp','contempt','caveat','affidavit','vakalatnama'];
 const PAGE={bail:'Bail.html',abail:'Anticipatory_Bail.html',wps:'WPS.html',wpc:'WPC.html',pil:'PIL.html',general:'Blank.html'};
 const LABEL={bail:'Bail application',abail:'Anticipatory bail',wps:'Writ petition (Service)',wpc:'Writ petition (Civil)',pil:'Public interest litigation',general:'Blank / other',
  second_appeal:'Second appeal',condonation:'Condonation of delay',interim:'Interim application',mcc:'M.C.C. restoration',bail_objection:'Bail objection',covering_memo:'Covering memo',criminal_revision:'Criminal revision',crmp:'Criminal miscellaneous petition',contempt:'Contempt petition',caveat:'Caveat application',affidavit:'Affidavit',vakalatnama:'Vakalatnama'};
 ['second_appeal','condonation','interim','mcc','bail_objection','covering_memo','criminal_revision','crmp','contempt','caveat','affidavit','vakalatnama'].forEach(type=>{PAGE[type]='Blank.html?type='+type});
 let db=null,cache=[],migrationWarnings=[];
 const request=req=>new Promise((resolve,reject)=>{req.onsuccess=()=>resolve(req.result);req.onerror=()=>reject(req.error||new Error('Database request failed.'))});
 const completed=tx=>new Promise((resolve,reject)=>{tx.oncomplete=resolve;tx.onabort=tx.onerror=()=>reject(tx.error||new Error('Database transaction failed.'))});
 function open(){
  if(!('indexedDB' in window))return Promise.reject(new Error('This browser does not support local database storage.'));
  return new Promise((resolve,reject)=>{
   const req=indexedDB.open('legal-drafter',1);
   req.onupgradeneeded=()=>{
    const d=req.result;
    if(!d.objectStoreNames.contains('drafts')){
     const store=d.createObjectStore('drafts',{keyPath:'id'});
     store.createIndex('type','type',{unique:false});
     store.createIndex('updated','updated',{unique:false});
    }
    if(!d.objectStoreNames.contains('meta'))d.createObjectStore('meta',{keyPath:'key'});
   };
   req.onsuccess=()=>resolve(req.result);
   req.onerror=()=>reject(req.error||new Error('Could not open the local draft database.'));
   req.onblocked=()=>reject(new Error('The local database is busy in another Legal Drafter window. Close the other window and reload.'));
  })
 }
 function legacyDrafts(existing){
  const found=[],ids=new Set(existing.map(r=>r.id));
  const add=r=>{if(r&&r.id&&TYPES.includes(r.type)&&!ids.has(r.id)){found.push(r);ids.add(r.id)}};
  const map=x=>x==='service'?'wps':TYPES.includes(x)?x:'general';
  try{
   TYPES.forEach(type=>{
    const rows=JSON.parse(localStorage.getItem('ldb:'+type)||'[]');
    if(Array.isArray(rows))rows.forEach(add);
   });
   const previous=JSON.parse(localStorage.getItem('ld-previous')||'[]');
   if(Array.isArray(previous))previous.forEach(r=>{
    const v=(r.data&&r.data.values)||{},type=map(r.type),time=Date.parse(r.savedAt)||Date.now();
    add({id:r.id||api.newId(),type,name:r.name||api.defaultName(type),pname:v.pname||'',ref:v.crime_no||v.sess_ba_no||'',created:time,updated:time,data:r.data});
   });
   const current=JSON.parse(localStorage.getItem('ld')||'null');
   if(current&&current.h){
    const v=current.v||{},type=map(v.documentType||v.ctype);
    add({id:api.newId(),type,name:'Autosaved draft (older version)',pname:v.pname||'',ref:v.crime_no||'',created:Date.now(),updated:Date.now(),data:{format:'legal-drafter-draft',version:1,savedAt:new Date().toISOString(),values:v,page:current.pf||current.p,showMargins:current.sm!==false,html:current.h}});
   }
  }catch(error){console.error('Could not read all older browser drafts during migration.',error);migrationWarnings.push('Some older browser drafts could not be migrated: '+error.message)}
  return found;
 }
 async function initialize(){
  db=await open();
  const first=await request(db.transaction('drafts','readonly').objectStore('drafts').getAll());
  const marker=await request(db.transaction('meta','readonly').objectStore('meta').get('legacy-imported'));
  if(!marker){
   const imported=legacyDrafts(first);
   const tx=db.transaction(['drafts','meta'],'readwrite'),done=completed(tx);
   imported.forEach(r=>tx.objectStore('drafts').put(r));
   tx.objectStore('meta').put({key:'legacy-imported',value:true});
   await done;
  }
  cache=await request(db.transaction('drafts','readonly').objectStore('drafts').getAll());
  return true;
 }
 const ready=initialize();
 const api={TYPES,PAGE,LABEL,ready,get migrationWarnings(){return migrationWarnings.slice()},
  list:type=>cache.filter(r=>r.type===type).sort((a,b)=>(b.updated||0)-(a.updated||0)),
  get:(type,id)=>cache.find(r=>r.type===type&&r.id===id)||null,
  async put(record){
   await ready;
   if(!record||!record.id||!TYPES.includes(record.type))throw new Error('Cannot save a draft with an invalid document type.');
   const tx=db.transaction('drafts','readwrite'),done=completed(tx);
   tx.objectStore('drafts').put(record);
   await done;
   const i=cache.findIndex(r=>r.id===record.id);
   if(i<0)cache.unshift(record);else cache[i]=record;
   return record;
  },
  async del(type,id){
   await ready;
   const tx=db.transaction('drafts','readwrite'),done=completed(tx);
   tx.objectStore('drafts').delete(id);
   await done;
   cache=cache.filter(r=>!(r.type===type&&r.id===id));
  },
  all:()=>cache.slice(),
  newId:()=>Date.now().toString(36)+Math.random().toString(36).slice(2,6),
  defaultName:type=>LABEL[type]+' – '+new Date().toLocaleDateString('en-GB'),
  migrate:()=>ready
 };
 return api;
})();
