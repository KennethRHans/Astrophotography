"""Mac App Store reference panel using public WKWebView APIs, not Chromium."""
import base64
import io
import json
from pathlib import Path
import secrets
import sys
from urllib.parse import unquote,urlsplit
import weakref
from PySide6 import QtCore,QtGui,QtWidgets as W
from reference_common import reference_context,allowed_remote
from reference_transport import ReferenceCache,ReferenceNetwork,CACHE_KEY

if sys.platform=='darwin':
    import objc
    from Foundation import NSObject,NSURL
    import WebKit

    class EASReferenceMessages(NSObject,protocols=[objc.protocolNamed('WKScriptMessageHandler')]):
        def userContentController_didReceiveScriptMessage_(self,controller,message):
            panel=self.owner()
            if panel is not None:panel.receive_message(message)

    # Formal runtime protocol encodings omit block argument metadata. Keep the
    # complete public decision-handler signature when bridging this callback.
    objc.registerMetaDataForSelector(b'EASReferenceNavigation',
        b'webView:decidePolicyForNavigationAction:decisionHandler:',
        {'retval':{'type':b'v'},'arguments':{
            4:{'type':b'@?','callable':{'retval':{'type':b'v'},
                'arguments':{0:{'type':b'^v'},1:{'type':objc._C_NSInteger}}}}}})
    class EASReferenceNavigation(NSObject):
        def webView_decidePolicyForNavigationAction_decisionHandler_(self,web,action,decision):
            panel=self.owner()
            if panel is None or panel.closed:decision(0);return
            url=str(action.request().URL().absoluteString())
            frame=action.targetFrame()
            if frame is None:decision(0);return
            if frame.isMainFrame():allowed=panel.is_main_url(url) or url=='about:blank'
            else:allowed=url.startswith(('about:','blob:','data:'))
            decision(1 if allowed else 0)
        def webView_didFailProvisionalNavigation_withError_(self,web,navigation,error):
            panel=self.owner()
            if panel is not None and not panel.closed:panel.status.setText('Reference page failed to load: '+str(error.localizedDescription()))


class NativePage:
    def __init__(self,panel):self.panel=weakref.ref(panel)
    def runJavaScript(self,source,callback=None):
        panel=self.panel()
        if panel is not None:panel.evaluate(source,callback)


class ReferencePanel(W.QWidget):
    contextRequested=QtCore.Signal()
    rulesReady=QtCore.Signal(object,object)
    def __init__(self,parent=None,storage_path=None):
        super().__init__(parent)
        if sys.platform!='darwin':raise RuntimeError('Apple reference panel requires macOS WebKit')
        self.closed=False;self.ready=False;self._epoch=0;self._network_epochs={};self._context=reference_context();self._theme=None
        self.root=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))/'assets/reference'
        self.html=self.root/'reference.html'
        if not self.html.is_file():raise RuntimeError('Reference assets are missing; run scripts/prepare_macos_reference.py')
        self.nonce=secrets.token_urlsafe(24)
        self.guard=ReferenceNetwork(self);self.guard.completed.connect(self.network_reply)
        location=Path(storage_path or QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.AppLocalDataLocation))/'object-reference'
        self.cache=ReferenceCache(location)
        layout=W.QVBoxLayout(self);layout.setContentsMargins(0,0,0,0)
        self.refresh=W.QPushButton('Use current image’s object / sky position');self.refresh.clicked.connect(self.contextRequested);layout.addWidget(self.refresh)
        self.local=W.QPushButton('Open local reference…');self.local.clicked.connect(self.open_local);layout.addWidget(self.local)
        self.status=W.QLabel('Preparing the local reference viewer…');self.status.setWordWrap(True);layout.addWidget(self.status)
        configuration=WebKit.WKWebViewConfiguration.alloc().init()
        configuration.setWebsiteDataStore_(WebKit.WKWebsiteDataStore.nonPersistentDataStore())
        configuration.preferences().setJavaScriptCanOpenWindowsAutomatically_(False)
        if hasattr(configuration.preferences(),'setFraudulentWebsiteWarningEnabled_'):configuration.preferences().setFraudulentWebsiteWarningEnabled_(False)
        controller=configuration.userContentController()
        self.messages=EASReferenceMessages.alloc().init();self.messages.owner=weakref.ref(self)
        controller.addScriptMessageHandler_name_(self.messages,'referenceBridge')
        try:saved=self.cache.read()
        except (ValueError,OSError) as error:saved='[]';self.status.setText('Saved reference cache unavailable: '+str(error))
        bridge=(self.root/'native-bridge.js').read_text(encoding='utf-8').replace('__NONCE__',json.dumps(self.nonce)).replace('__CACHE__',json.dumps(saved))
        script=WebKit.WKUserScript.alloc().initWithSource_injectionTime_forMainFrameOnly_(bridge,0,True)
        controller.addUserScript_(script)
        self.web=WebKit.WKWebView.alloc().initWithFrame_configuration_(((0,0),(440,650)),configuration)
        signature=EASReferenceNavigation.webView_decidePolicyForNavigationAction_decisionHandler_.__metadata__()
        if 'callable' not in signature['arguments'][4]:raise RuntimeError('WebKit navigation callback signature is unavailable')
        self.navigation=EASReferenceNavigation.alloc().init();self.navigation.owner=weakref.ref(self)
        self.web.setNavigationDelegate_(self.navigation)
        self.foreign=QtGui.QWindow.fromWinId(objc.pyobjc_id(self.web))
        if self.foreign is None:raise RuntimeError('Could not host the native WebKit view')
        self.view=W.QWidget.createWindowContainer(self.foreign,self);layout.addWidget(self.view,1)
        self.page=NativePage(self);self.setMinimumWidth(360)
        # Navigation delegates do not intercept all subresources. These public
        # content rules block browser HTTP(S)/WebSocket requests entirely.
        # Only the consent-gated native GET/HEAD/OPTIONS broker reaches surveys.
        rules=json.dumps([
            {'trigger':{'url-filter':'^https?://'},'action':{'type':'block'}},
            {'trigger':{'url-filter':'^wss?://'},'action':{'type':'block'}}])
        self.rulesReady.connect(self._rules_ready)
        def rule_completion(rules,error):
            if not self.closed:
                try:self.rulesReady.emit(rules,error)
                except RuntimeError:pass
        self._rule_completion=rule_completion
        WebKit.WKContentRuleListStore.defaultStore().compileContentRuleListForIdentifier_encodedContentRuleList_completionHandler_(
            'EasyAstroReferenceBlockDirectNetwork',rules,self._rule_completion)

    def _rules_ready(self,rules,error):
        if self.closed:return
        if error is not None or rules is None:
            self.status.setText('Reference network protections could not initialize. Viewer remains disabled.');return
        self.web.configuration().userContentController().addContentRuleList_(rules)
        self.web.loadFileURL_allowingReadAccessToURL_(NSURL.fileURLWithPath_(str(self.html)),NSURL.fileURLWithPath_(str(self.root)))

    def is_main_url(self,value):
        try:
            url=urlsplit(value)
            return url.scheme=='file' and Path(unquote(url.path)).resolve()==self.html.resolve()
        except (ValueError,OSError):return False

    def receive_message(self,message):
        if self.closed or not message.frameInfo().isMainFrame():return
        request=message.frameInfo().request()
        if not request or not self.is_main_url(str(request.URL().absoluteString())):return
        identifier=None
        try:
            text=str(message.body())
            if len(text)>13*1024*1024:raise ValueError('Reference message exceeds limit')
            data=json.loads(text)
            if not isinstance(data,dict) or data.get('nonce')!=self.nonce:return
            identifier=data.get('id')
            if not isinstance(identifier,str) or len(identifier)>32:return
            op=data.get('op')
            if op not in ('ready','cache') and data.get('epoch')!=self._epoch:raise ValueError('Reference context changed')
            if op=='ready':
                self.ready=True;self.status.hide();self.set_context(self._context)
                if self._theme:self.set_theme(self._theme)
                value=True
            elif op=='permission':
                if type(data.get('enabled')) is not bool:raise ValueError('Invalid permission')
                value=self.guard.permission(data['enabled'] and self.on_screen())
            elif op=='begin':value=self.guard.begin() if self.on_screen() else False
            elif op=='cancel':self.guard.cancel(False);value=True
            elif op=='cancelGroup':
                group=data.get('group')
                if not isinstance(group,str) or not 1<=len(group)<=64:raise ValueError('Invalid request group')
                self.guard.cancel_group(group)
                self._network_epochs={k:v for k,v in self._network_epochs.items() if v[1]!=group};value=True
            elif op=='fetch':
                if not self.on_screen():raise ValueError('Reference is hidden or disabled')
                url=data.get('url');method=data.get('method','GET')
                if not isinstance(url,str) or len(url)>4096 or not isinstance(method,str):raise ValueError('Invalid request')
                group=data.get('group','')
                if not isinstance(group,str) or len(group)>64:raise ValueError('Invalid request group')
                self._network_epochs[identifier]=(self._epoch,group)
                self.guard.request(identifier,url,method,group);return
            elif op=='cache':
                value=data.get('value')
                if value is not None and not isinstance(value,str):raise ValueError('Invalid cache payload')
                self.cache.write(value);value=True
            elif op=='external':
                url=data.get('url','');parsed=urlsplit(url)
                docs={'github.com','skyview.gsfc.nasa.gov','aladin.cds.unistra.fr','alasky.cds.unistra.fr'}
                if not isinstance(url,str) or len(url)>4096:raise ValueError('Invalid link')
                if not ((self.guard.enabled and allowed_remote(url)) or
                        (parsed.scheme=='https' and parsed.hostname in docs and not parsed.username and not parsed.password and parsed.port in (None,443))):
                    raise ValueError('External reference URL blocked')
                QtGui.QDesktopServices.openUrl(QtCore.QUrl(url));value=True
            else:raise ValueError('Unsupported reference operation')
            self.reply(identifier,dict(ok=True,value=value))
        except Exception as error:
            if identifier is not None:self.reply(identifier,dict(ok=False,error=str(error)[:500]))

    def on_screen(self):
        return self.isEnabled() and self.isVisible() and not self.visibleRegion().isEmpty()

    def network_reply(self,identifier,result):
        expected=self._network_epochs.pop(identifier,None)
        if expected is not None and expected[0]==self._epoch and not self.closed:self.reply(identifier,result)

    def reply(self,identifier,result):
        if not self.closed:self.evaluate('window.__easNative.resolve('+json.dumps(identifier)+','+json.dumps(result)+');')

    def evaluate(self,source,callback=None):
        if self.closed:
            if callback:callback(None)
            return
        def finished(result,error):
            if callback and not self.closed:callback(None if error is not None else result)
        self.web.evaluateJavaScript_completionHandler_(source,finished)

    def set_context(self,context):
        self._context=context;self.guard.cancel();self._epoch+=1;self._network_epochs.clear()
        if self.ready:self.evaluate('window.__easNative.advance('+str(self._epoch)+');window.setReferenceContext('+json.dumps(context)+');')

    def set_theme(self,theme):
        self._theme=theme
        if self.ready:self.evaluate('window.setReferenceTheme('+json.dumps(theme)+');')

    def cancel(self):
        self.guard.cancel();self._epoch+=1;self._network_epochs.clear()
        if self.ready:self.evaluate('window.__easNative.advance('+str(self._epoch)+');revokeReferenceConsent();')

    def open_local(self):
        if self.closed or not self.ready:return
        from macos_access import select_files
        self.cancel()
        paths=select_files('Open local reference',['jpg','jpeg','png','webp'],multiple=False)
        if not paths:return
        try:
            from PIL import Image,ImageOps
            path=Path(paths[0])
            if path.stat().st_size>24*1024*1024:raise ValueError('Choose a reference photo smaller than 24 MB')
            with Image.open(path) as source:
                if source.format not in ('JPEG','PNG','WEBP'):raise ValueError('Choose a JPG, PNG or WebP reference')
                image=ImageOps.exif_transpose(source).convert('RGB');image.thumbnail((3000,3000))
                output=io.BytesIO();image.save(output,format='PNG')
            self.cancel()
            data='data:image/png;base64,'+base64.b64encode(output.getvalue()).decode('ascii')
            self.evaluate('window.loadNativeReference('+json.dumps(data)+','+json.dumps(path.name)+');')
        except Exception as error:self.status.setText('Local reference could not load: '+str(error));self.status.show()

    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type()==QtCore.QEvent.EnabledChange and hasattr(self,'guard') and not self.isEnabled():self.cancel()

    def shutdown(self):
        if self.closed:return
        self.cancel();self.closed=True;self.ready=False;self.guard.shutdown()
        self.web.stopLoading()
        controller=self.web.configuration().userContentController()
        controller.removeScriptMessageHandlerForName_('referenceBridge');controller.removeAllUserScripts()
        self.web.setNavigationDelegate_(None)
        import shiboken6
        shiboken6.delete(self.view)
        self.web.removeFromSuperview()
        self.web=None;self.foreign=None
