"""Bounded, consent-gated public survey requests. Never receives image pixels or file paths."""
import base64
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import threading
import uuid
import urllib.request
from PySide6 import QtCore
from reference_common import allowed_remote

MAX_BYTES=8*1024*1024
CACHE_KEY='easy-astro-reference-cache-v1'


def validate_cache(value):
    rows=json.loads(value)
    if not isinstance(rows,list) or len(rows)>5:raise ValueError('Invalid reference cache')
    for row in rows:
        if not isinstance(row,dict) or row.get('survey')!='DSS2/color':raise ValueError('Only downloaded color references may be cached')
        for key,limit in [('key',512),('caption',4096),('stored',100),('data',2500000)]:
            if not isinstance(row.get(key),str) or len(row[key])>limit:raise ValueError('Invalid reference cache entry')
        prefix,separator,encoded=row['data'].partition(',')
        if not separator or prefix not in ('data:image/png;base64','data:image/jpeg;base64'):raise ValueError('Invalid cached image type')
        data=base64.b64decode(encoded,validate=True)
        if not (data.startswith(b'\x89PNG\r\n\x1a\n') or data.startswith(b'\xff\xd8')):raise ValueError('Invalid cached image')
    return rows


class ReferenceCache:
    def __init__(self,folder):
        self.path=Path(folder)/'reference-cache.json'
    def read(self):
        try:
            if self.path.stat().st_size>13*1024*1024:raise ValueError('Reference cache exceeds size limit')
            text=self.path.read_text(encoding='utf-8');validate_cache(text);return text
        except FileNotFoundError:return '[]'
    def write(self,text):
        if text is None:
            self.path.unlink(missing_ok=True);return
        if len(text)>13*1024*1024:raise ValueError('Reference cache exceeds size limit')
        validate_cache(text);self.path.parent.mkdir(parents=True,exist_ok=True)
        temp=self.path.with_name('.reference-'+uuid.uuid4().hex+'.tmp')
        try:
            temp.write_text(text,encoding='utf-8')
            temp.replace(self.path)
        finally:temp.unlink(missing_ok=True)


class ReferenceNetwork(QtCore.QObject):
    completed=QtCore.Signal(str,object)
    def __init__(self,parent=None):
        super().__init__(parent)
        self.enabled=False;self.loading=False;self.generation=0;self.closed=False
        self.lock=threading.RLock();self.pool=ThreadPoolExecutor(max_workers=6,thread_name_prefix='Reference')
        self.pending=set();self.cancelled_groups=set()
    def permission(self,value):
        with self.lock:
            self.enabled=bool(value)
            if not value:self.cancel(False)
        return self.enabled
    def begin(self):
        with self.lock:
            self.generation+=1;self.cancelled_groups.clear();self.loading=self.enabled and not self.closed
            return self.loading
    def cancel(self,revoke=True):
        with self.lock:
            self.generation+=1;self.loading=False
            if revoke:self.enabled=False
            for future in tuple(self.pending):future.cancel()
    def cancel_group(self,group):
        with self.lock:
            self.cancelled_groups.add(group)
            for future in tuple(self.pending):
                if getattr(future,'reference_group',None)==group:future.cancel()
    def live(self,generation,group=''):
        with self.lock:return not self.closed and self.enabled and self.loading and generation==self.generation and group not in self.cancelled_groups
    def request(self,identifier,url,method='GET',group=''):
        with self.lock:
            generation=self.generation
            if not self.live(generation,group) or not allowed_remote(url) or method not in ('GET','HEAD','OPTIONS'):
                self.completed.emit(identifier,dict(ok=False,error='Reference request blocked by consent or service policy'));return
            if len(self.pending)>=96:
                self.completed.emit(identifier,dict(ok=False,error='Too many pending reference requests'));return
            future=self.pool.submit(self.fetch,url,method,generation,group)
            future.reference_group=group
            self.pending.add(future)
        def finished(result):
            with self.lock:self.pending.discard(result)
            if not self.live(generation,group):return
            try:value=dict(ok=True,value=result.result())
            except Exception as error:value=dict(ok=False,error=str(error)[:500])
            try:self.completed.emit(identifier,value)
            except RuntimeError:pass
        future.add_done_callback(finished)
    def fetch(self,url,method,generation,group):
        owner=self
        class Redirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,request,fp,code,msg,headers,newurl):
                if not owner.live(generation,group) or not allowed_remote(newurl):raise ValueError('Reference redirect blocked')
                return super().redirect_request(request,fp,code,msg,headers,newurl)
        if not self.live(generation,group):raise ValueError('Cancelled')
        from network_tls import https_context
        opener=urllib.request.build_opener(Redirect(),urllib.request.HTTPSHandler(context=https_context()))
        request=urllib.request.Request(url,method=method,headers={'User-Agent':'EasyAstroStudio-ObjectReference','Accept':'*/*'})
        chunks=[];size=0
        with opener.open(request,timeout=10) as response:
            if not allowed_remote(response.geturl()):raise ValueError('Reference response origin blocked')
            while True:
                if not self.live(generation,group):raise ValueError('Cancelled')
                chunk=response.read(65536)
                if not chunk:break
                size+=len(chunk)
                if size>MAX_BYTES:raise ValueError('Reference response exceeds size limit')
                chunks.append(chunk)
            return dict(data=base64.b64encode(b''.join(chunks)).decode('ascii'),
                        status=response.status,contentType=response.headers.get('Content-Type','application/octet-stream'),
                        url=response.geturl())
    def shutdown(self):
        with self.lock:self.cancel();self.closed=True
        self.pool.shutdown(wait=False,cancel_futures=True)
