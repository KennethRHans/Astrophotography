/* Native WebKit bridge: main frame only; no image-processing or file APIs. */
(() => {
  const nonce=__NONCE__,saved=__CACHE__;
  let sequence=0,lastClick=0,epoch=0;
  const pending=new Map(),memory=new Map([['easy-astro-reference-cache-v1',saved]]);
  function post(op,args={}) {
    return new Promise((resolve,reject)=>{
      const id=String(++sequence);pending.set(id,{resolve,reject,op,group:args.group||''});
      window.webkit.messageHandlers.referenceBridge.postMessage(JSON.stringify({nonce,epoch,id,op,...args}));
    });
  }
  window.__easNative={
    advance(value){epoch=value;for(const [id,item] of pending){if(['fetch','permission','begin'].includes(item.op)){pending.delete(id);item.reject(Error('Reference context changed'));}}},
    resolve(id,result){const item=pending.get(id);if(!item)return;pending.delete(id);result.ok?item.resolve(result.value):item.reject(Error(result.error||'Native reference error'));},
    cancelRequests(){for(const [id,item] of pending){if(item.op==='fetch'){pending.delete(id);item.reject(Error('Cancelled'));}}},
    cancelGroup(group){for(const [id,item] of pending){if(item.op==='fetch'&&item.group===group){pending.delete(id);item.reject(Error('Cancelled'));}}post('cancelGroup',{group});},
    response(value) {
      const bytes=Uint8Array.from(atob(value.data),c=>c.charCodeAt(0));
      const response=new Response(bytes,{status:value.status,headers:{'Content-Type':value.contentType}});
      Object.defineProperty(response,'url',{value:value.url});return response;
    },
    async fetchPublic(url,method='GET',group=''){return this.response(await post('fetch',{url:String(url),method:String(method).toUpperCase(),group}));}
  };
  const storage={
    getItem(key){return memory.has(key)?memory.get(key):null;},
    setItem(key,value){if(key!=='easy-astro-reference-cache-v1')throw Error('Unknown reference storage key');memory.set(key,String(value));post('cache',{value:String(value)}).catch(e=>{if(window.message)message('referenceStatus','Reference loaded, but cache could not be saved: '+e.message,true);});},
    removeItem(key){if(key!=='easy-astro-reference-cache-v1')return;memory.delete(key);post('cache',{value:null}).catch(e=>{if(window.message)message('referenceStatus','Could not clear saved references: '+e.message,true);});}
  };
  Object.defineProperty(window,'localStorage',{value:storage});
  window.appleReferenceBridge={
    setPermission(value,callback){if(!value)window.__easNative.cancelRequests();post('permission',{enabled:Boolean(value)}).then(value=>{if(callback)callback(value);}).catch(()=>{if(callback)callback(false);});},
    ready(){post('ready');},
    openExternal(url){if(Date.now()-lastClick<1200)post('external',{url:String(url)});}
  };
  document.addEventListener('click',event=>{
    if(event.isTrusted)lastClick=Date.now();
    if(event.target.closest('#loadReference')&&document.getElementById('consent').checked)post('begin');
    if(event.target.closest('#cancelReference')){window.__easNative.cancelRequests();post('cancel');}
  },true);
  window.loadNativeReference=(data,name)=>{
    revokeReferenceConsent();clearReference('Opening local reference…');
    const id=refGeneration,img=new Image();
    img.onload=()=>{if(id!==refGeneration)return;
      $('referenceImage').src=data;$('referenceImage').hidden=false;$('referenceEmpty').hidden=true;enableRef(true);
      $('referenceCaption').textContent=name+' · local reference supplied by you · source and processing are not verified.';
      message('referenceStatus','Local reference loaded. No upload was made.');
    };
    img.onerror=()=>message('referenceStatus','Could not display the local reference.',true);
    img.src=data;
  };
})();
