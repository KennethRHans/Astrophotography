"""Prepare the unchanged Aladin library and adapt only the host HTML for WebKit."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.prepare_reference_assets import prepare,ROOT


def adapt_html(html):
    old="new QWebChannel(qt.webChannelTransport,channel=>{\n nativeBridge=channel.objects.referenceBridge;window.referenceReady=true;nativeBridge.ready();\n});"
    new="nativeBridge=window.appleReferenceBridge;window.referenceReady=true;nativeBridge.ready();"
    if html.count(old)!=1:raise ValueError('Reference bridge source changed; review WebKit integration')
    html=html.replace(old,new)
    old=" const realFetch=window.fetch.bind(window);"
    new=""" let requestSequence=0;const replies=new Map();
 window.addEventListener('message',event=>{
  if(event.source!==parent||event.data?.token!==config.token||event.data.type!=='native-fetch-result')return;
  const reply=replies.get(event.data.id);if(!reply)return;replies.delete(event.data.id);
  if(!event.data.ok){reply.reject(Error(event.data.error||'Reference request failed'));return;}
  const value=event.data.value,bytes=Uint8Array.from(atob(value.data),c=>c.charCodeAt(0));
  const response=new Response(bytes,{status:value.status,headers:{'Content-Type':value.contentType}});
  Object.defineProperty(response,'url',{value:value.url});reply.resolve(response);
 });
 const browserFetch=window.fetch.bind(window);
 const realFetch=(input,options={})=>{
  const url=typeof input==='string'?input:input instanceof URL?input.href:input.url;
  if(!/^https?:/.test(url||''))return browserFetch(input,options);
  const method=options.method||input.method||'GET';
  return new Promise((resolve,reject)=>{const id=String(++requestSequence);replies.set(id,{resolve,reject});
   parent.postMessage({token:config.token,type:'native-fetch',id,url,method},'*');
  });
 };"""
    if html.count(old)!=1:raise ValueError('Renderer fetch source changed')
    html=html.replace(old,new)
    old="   if(generation!==refGeneration){cancel();return;}"
    new="""   if(generation!==refGeneration){cancel();return;}
   if(event.data.type==='native-fetch'){
    const request=event.data;
    window.__easNative.fetchPublic(request.url,request.method,token).then(async response=>{
     const bytes=new Uint8Array(await response.arrayBuffer());let binary='';
     for(let i=0;i<bytes.length;i+=16384)binary+=String.fromCharCode(...bytes.subarray(i,i+16384));
     if(generation===refGeneration&&frame.isConnected)frame.contentWindow.postMessage({token,type:'native-fetch-result',id:request.id,ok:true,value:{data:btoa(binary),status:response.status,contentType:response.headers.get('Content-Type'),url:response.url}},'*');
    }).catch(error=>{if(generation===refGeneration&&frame.isConnected)frame.contentWindow.postMessage({token,type:'native-fetch-result',id:request.id,ok:false,error:error.message},'*');});
    return;
   }"""
    if html.count(old)!=1:raise ValueError('Renderer message validation changed')
    html=html.replace(old,new)
    old="  img.src=url;"
    new="""  window.__easNative.fetchPublic(url).then(response=>response.blob()).then(blob=>{
   const reader=new FileReader();reader.onload=()=>{if(id===refGeneration)img.src=reader.result;};reader.readAsDataURL(blob);
  }).catch(()=>img.onerror());"""
    if html.count(old)!=1:raise ValueError('NASA image source changed')
    html=html.replace(old,new)
    html=html.replace("const finish=(error,value)=>{clearTimeout(timer);","const finish=(error,value)=>{window.__easNative.cancelGroup(token);clearTimeout(timer);")
    html=html.replace('<label class="filebutton">Open local reference…','<label class="filebutton" style="display:none">Open local reference…')
    return html


def prepare_macos_reference():
    prepare()
    html=ROOT/'reference.html'
    html.write_text(adapt_html(html.read_text(encoding='utf-8')),encoding='utf-8')


if __name__=='__main__':prepare_macos_reference()
