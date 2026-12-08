(function(){
  var key='ldocr.integration.pending';
  var typeIndex={bail:0,abail:1,wps:2,wpc:3,pil:4,general:5,second_appeal:6,condonation:7,interim:8,mcc:9,bail_objection:10,covering_memo:11,criminal_revision:12,crmp:13,contempt:14,caveat:15,affidavit:16,vakalatnama:17};
  function deliverPending(){
    if(!window.LD_OCR_EDITOR_READY||typeof window.LD_APPLY_OCR_FIELDS!=='function')return;
    var raw=sessionStorage.getItem(key);
    if(!raw)return;
    var payload=JSON.parse(raw);
    if(window.LD_TYPE!==payload.kind)return;
    sessionStorage.removeItem(key);
    window.LD_APPLY_OCR_FIELDS(payload.fields,payload.document);
  }
  window.addEventListener('ldocr-editor-ready',deliverPending);
  window.addEventListener('hashchange',function(){setTimeout(deliverPending,0)});
  window.addEventListener('message',function(event){
    if(event.source!==parent||event.origin!==location.origin)return;
    var message=event.data;
    if(!message||message.type!=='LDOCR_IMPORT'||!message.fields||typeof message.fields!=='object')return;
    var kind=String(message.kind||'wps').toLowerCase();
    if(!Object.prototype.hasOwnProperty.call(typeIndex,kind))return;
    sessionStorage.setItem(key,JSON.stringify({kind:kind,fields:message.fields,document:message.document||null}));
    if(window.LD_TYPE!==kind||!/^#e-/.test(location.hash))location.hash='#n-'+typeIndex[kind];
    else deliverPending();
  });
})();
