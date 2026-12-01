"""Offline packaged-browser verification (never requests a survey)."""
import json
import time
from PySide6 import QtCore

def wait_for(app,predicate,timeout=25):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        app.processEvents()
        if predicate():return
        time.sleep(.01)
    raise AssertionError('Reference viewer timed out')

def javascript(panel,app,source):
    result=[]
    panel.page.runJavaScript('JSON.stringify('+source+')',lambda value:result.append(value))
    wait_for(app,lambda:bool(result))
    return json.loads(result[0])

def smoke_reference(window,app):
    signature=window.project_signature();source=window.original_linear.copy()
    window.toggle_reference();panel=window.reference_panel
    wait_for(app,lambda:panel.ready)
    assert not panel.guard.enabled,'Reference requested network access without consent'
    panel.set_context(dict(name='Public test field',ra=40.6696,dec=-.0133,fov=.5,hint='Offline packaging test'))
    wait_for(app,lambda:javascript(panel,app,"$('ra').value")=='40.6696')
    assert javascript(panel,app,"$('consent').checked") is False
    assert javascript(panel,app,"$('loadReference').disabled") is True
    # Isolated synthetic cached reference: do not change the user's saved cache.
    result=javascript(panel,app,"""(()=>{
      const original=localStorage.getItem(referenceCacheKey);
      try {
       const canvas=document.createElement('canvas');canvas.width=32;canvas.height=32;
       canvas.getContext('2d').fillRect(0,0,32,32);const data=canvas.toDataURL();
       localStorage.setItem(referenceCacheKey,JSON.stringify([{key:cacheField('DSS2/color',40.6696,-.0133,.5),data,caption:'Synthetic offline test',survey:'DSS2/color',stored:'2026-11-15'}]));
       $('loadSaved').click();return !$('referenceImage').hidden&&$('referenceCaption').textContent.includes('Synthetic offline test');
      } finally {
       if(original===null)localStorage.removeItem(referenceCacheKey);else localStorage.setItem(referenceCacheKey,original);
      }
    })()""")
    assert result,'Saved reference did not load offline'
    assert not panel.guard.enabled
    # Native picker path, in-memory decode, and local rendering without upload.
    import tempfile
    from pathlib import Path
    from unittest.mock import patch
    from PIL import Image
    with tempfile.TemporaryDirectory() as folder:
        photo=Path(folder)/'local-offline-reference.png'
        Image.new('RGB',(48,48),(20,80,140)).save(photo)
        with patch('macos_access.select_files',return_value=[str(photo)]):
            panel.open_local()
        wait_for(app,lambda:javascript(panel,app,"$('referenceCaption').textContent.includes('local-offline-reference.png')"))
    assert not panel.guard.enabled
    panel.set_theme(dict(bg='#fff',fg='#000',panel='#eee',button='#ddd',border='#888',muted='#444',link='#00f',base='#fff',light=True))
    generation=javascript(panel,app,'refGeneration')
    javascript(panel,app,"(()=>{colorCancel=()=>{window.cancelledSyntheticRequest=true};return true})()")
    panel.cancel()
    assert javascript(panel,app,'Boolean(window.cancelledSyntheticRequest)')
    assert javascript(panel,app,'refGeneration')>generation
    window.reference_dock.hide()
    import numpy as np
    assert window.project_signature()==signature,'Reference changed the editing/project state'
    assert np.array_equal(window.original_linear,source),'Reference changed processing pixels'
    if '--reference-live-test' in __import__('sys').argv:
        smoke_reference_online(window,app)
        assert window.project_signature()==signature
        assert np.array_equal(window.original_linear,source)


def smoke_reference_online(window,app):
    """Explicit public-field integration check; no user's capture is sent."""
    window.toggle_reference();panel=window.reference_panel
    wait_for(app,lambda:panel.ready)
    panel.set_context(dict(name='M77 (public sandbox test)',ra=40.6696,dec=-.0133,fov=.5,
        hint='Explicit public field used to verify the sandbox download'))
    webgl=javascript(panel,app,"Boolean(document.createElement('canvas').getContext('webgl2'))")
    assert webgl,'Default WebKit WebGL2 unavailable on this test runner'
    javascript(panel,app,"(()=>{$('grayFallback').checked=false;$('saveReference').checked=false;$('consent').checked=true;$('consent').onchange();return true})()")
    wait_for(app,lambda:javascript(panel,app,"!$('loadReference').disabled"))
    javascript(panel,app,"(()=>{delete window.lastColorRender;$('loadReference').click();return true})()")
    wait_for(app,lambda:javascript(panel,app,"Boolean(window.lastColorRender)||$('referenceStatus').textContent.startsWith('Color reference unavailable')"),140)
    result=javascript(panel,app,"({result:window.lastColorRender||null,status:$('referenceStatus').textContent,diagnostics:window.colorDiagnostics})")
    print('FROZEN_REFERENCE_RESULT '+json.dumps(result),flush=True)
    assert result['result'] and result['result']['variance']>1,'Frozen sandbox color reference failed'
    panel.cancel();window.reference_dock.hide()
