"""Offline policies and host adaptation; no survey requests."""
import base64
import importlib.util
import json
from pathlib import Path
import pytest
from reference_common import allowed_remote
from reference_transport import ReferenceCache,ReferenceNetwork
from PySide6 import QtCore


def test_request_policy_bounds_and_credentials():
    assert allowed_remote('https://casda.csiro.au/hips/DSS2/color/properties')
    for url in ['http://casda.csiro.au/hips/DSS2/color/properties',
        'https://casda.csiro.au.evil.example/hips/DSS2/color/',
        'https://user:secret@casda.csiro.au/hips/DSS2/color/properties',
        'https://casda.csiro.au:bad/hips/DSS2/color/properties','file:///private/capture.fit']:
        assert not allowed_remote(url)


def test_cache_is_bounded_color_only_and_clear_is_scoped(tmp_path):
    cache=ReferenceCache(tmp_path);assert cache.read()=='[]'
    row=dict(key='DSS2/color|1|2|.5',data='data:image/png;base64,'+base64.b64encode(b'\x89PNG\r\n\x1a\nsample').decode(),
        caption='Public reference',survey='DSS2/color',stored='2026-12-01T00:00:00Z')
    cache.write(json.dumps([row]));assert json.loads(cache.read())==[row]
    for rows in [[row]*6,[dict(row,survey='local')],[dict(row,data='file:///private/photo.png')]]:
        with pytest.raises(ValueError):cache.write(json.dumps(rows))
    sentinel=tmp_path/'capture.fit';sentinel.write_text('unchanged')
    cache.write(None);assert cache.read()=='[]' and sentinel.read_text()=='unchanged'


def test_network_permission_requires_load_and_generation_cancels():
    app=QtCore.QCoreApplication.instance()
    network=ReferenceNetwork()
    try:
        assert not network.live(0)
        network.permission(True);assert not network.live(network.generation)
        assert network.begin();generation=network.generation;assert network.live(generation,'token')
        network.cancel_group('token');assert not network.live(generation,'token')
        network.cancel();assert not network.live(generation) and not network.enabled
        assert not network.begin()
    finally:network.shutdown()


def test_host_html_adaptation_preserves_renderer_and_checks_token():
    spec=importlib.util.spec_from_file_location('mac_reference_prepare',Path(__file__).resolve().parents[1]/'scripts/prepare_macos_reference.py')
    prepare=importlib.util.module_from_spec(spec);spec.loader.exec_module(prepare)
    root=Path(__file__).resolve().parents[1]
    original=(root/'assets/reference/reference.template.html').read_text()
    html=prepare.adapt_html(original)
    assert 'new QWebChannel' not in html
    assert 'nativeBridge=window.appleReferenceBridge' in html
    assert "event.source!==frame.contentWindow||event.data?.token!==token" in html
    assert 'window.__easNative.fetchPublic(request.url,request.method,token)' in html
    assert 'window.__easNative.cancelGroup(token)' in html
    assert 'const browserFetch=window.fetch.bind(window)' in html
    assert 'A.HiPS(config.base' in html and "logo:true" in html
    assert '<script id="aladinModule"' in html


def test_native_bridge_rejects_subframes_wrong_nonce_and_stale_context():
    from types import SimpleNamespace
    from reference_view import ReferencePanel
    class Panel:
        closed=False
        nonce='secret'
        _epoch=7
        def __init__(self):self.actions=[];self.responses=[]
        def is_main_url(self,url):return url=='file:///viewer/reference.html'
        def on_screen(self):return True
        def reply(self,identifier,result):self.responses.append(result)
        guard=SimpleNamespace(permission=lambda value:(_ for _ in ()).throw(AssertionError('Unauthorized permission')))
    def message(**values):
        main=values.pop('main',True);url=values.pop('url','file:///viewer/reference.html')
        data=dict(nonce='secret',epoch=7,id='1',op='permission',enabled=True);data.update(values)
        return SimpleNamespace(frameInfo=lambda:SimpleNamespace(isMainFrame=lambda:main,
            request=lambda:SimpleNamespace(URL=lambda:SimpleNamespace(absoluteString=lambda:url))),
            body=lambda:json.dumps(data))
    for invalid in [dict(main=False),dict(url='https://example.com/'),dict(nonce='other'),dict(epoch=6)]:
        panel=Panel();ReferencePanel.receive_message(panel,message(**invalid))
        assert not panel.actions
    panel=Panel();panel._network_epochs={'old':(6,'group'),'current':(7,'group')}
    ReferencePanel.network_reply(panel,'old',dict(ok=True))
    assert not panel.responses
    ReferencePanel.network_reply(panel,'current',dict(ok=True))
    assert panel.responses==[dict(ok=True)]


@pytest.mark.skipif(__import__('sys').platform!='darwin',reason='macOS callback metadata')
def test_navigation_callback_has_callable_block_metadata():
    from reference_view import EASReferenceNavigation
    import objc
    metadata=EASReferenceNavigation.webView_decidePolicyForNavigationAction_decisionHandler_.__metadata__()
    block=metadata['arguments'][4]['callable']
    assert block['retval']['type']==b'v'
    assert block['arguments'][1]['type']==objc._C_NSInteger
