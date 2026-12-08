/* Legal Drafter Pro: page router. Works in the multi-file package and in the single-file build (window.LD_LOAD / LD_STYLE are supplied by the host page). */
(async function(){
var T=['bail','abail','wps','wpc','pil','general','second_appeal','condonation','interim','mcc','bail_objection','covering_memo','criminal_revision','crmp','contempt','caveat','affidavit','vakalatnama'],L=window.LD_LOAD;
try{
await L('data');await L('tpl');await L('pro');
var u=await PRO.gate();if(!u)return;PRO.tips();
var h=location.hash.slice(1),m=/^([en])-(\d+)(?:-(.+))?$/.exec(h),cur;
function modeOf(x){return /^[en]-\d/.test(x)?'editor':/^(import|admin|compare)$/.test(x)?x:/^cases(-.+)?$/.test(x)?'cases':'library'}
cur=modeOf(h);if(cur==='admin'&&u.role!=='admin'){location.hash='#all';return location.reload()}
window.addEventListener('hashchange',function(){var n=modeOf(location.hash.slice(1));if(n!==cur||n==='editor'||n==='cases')location.reload()});
if(cur==='editor'){var type=T[+m[2]]||'general',p='type='+type;if(m[1]==='e'&&m[3])p+='&id='+m[3];
 else{var nm='';try{nm=sessionStorage.getItem('ldname')||'';sessionStorage.removeItem('ldname')}catch(e){}if(nm)p+='&name='+encodeURIComponent(nm)}
 window.LD_TYPE=type;window.LD_PARAMS=p;document.body.insertAdjacentHTML('afterbegin',LD_TPL.editor);
 await L('mam');await L('db');document.getElementById('typeLabel').textContent=type.replace(/_/g,' ');await L('core');
 var tb=document.getElementById('titlebar'),cb=document.createElement('button');cb.className='tbtn';cb.id='bClose';cb.title='Close and return to the Library';cb.setAttribute('aria-label','Close and return to the Library');cb.innerHTML='<span style="font-size:18px;line-height:1">&#x2715;</span>';cb.style.marginLeft='6px';tb.appendChild(cb);cb.onclick=function(){document.getElementById('bDashboard').click()}}
else if(cur==='import'){await L('mam');await L('db');await ldb.ready;PRO.importPage()}
else if(cur==='compare'){await L('mam');await L('db');await ldb.ready;await L('compare');CMP.page()}
else if(cur==='admin'){await L('db');await ldb.ready;PRO.adminPage()}
else if(cur==='cases'){await L('db');await ldb.ready;await L('cases');CASES.page()}
else{LD_STYLE('library');document.body.insertAdjacentHTML('afterbegin',LD_TPL.library);await L('db');await L('lib');PRO.nav()}
}catch(e){document.body.insertAdjacentHTML('afterbegin','<div style="padding:24px;font:15px system-ui;color:#9d3327">Legal Drafter could not start: '+String(e.message).replace(/</g,'&lt;')+'<br>Check that the whole folder was extracted and nothing was moved.</div>')}
})();
