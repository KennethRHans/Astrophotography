"""Pointing fallback and fixed-service boundaries for the optional reference."""
from astropy.io import fits
from reference_view import allowed_remote,reference_context

def test_reference_consent_service_boundaries():
    assert allowed_remote('https://casda.csiro.au/hips/DSS2/color/properties')
    assert allowed_remote('https://stpubdata.s3.us-east-1.amazonaws.com/mast/skybackgrounds/DSSColor/Norder3/Dir0/Npix1.jpg')
    for url in ['http://casda.csiro.au/hips/DSS2/color/properties','https://casda.csiro.au/other',
                'https://casda.csiro.au.evil.example/hips/DSS2/color/',
                'https://user:secret@casda.csiro.au/hips/DSS2/color/properties',
                'https://casda.csiro.au:444/hips/DSS2/color/properties','file:///capture.fits']:
        assert not allowed_remote(url)

def test_unknown_object_is_not_silently_m77():
    context=reference_context(fits.Header({'OBJECT':'unknown capture'}),(100,100,3))
    assert context['ra'] is None and context['dec'] is None

def test_valid_sky_solution_takes_priority_over_name():
    from astropy.wcs import WCS
    wcs=WCS(naxis=2);wcs.wcs.ctype=['RA---TAN','DEC--TAN'];wcs.wcs.crpix=[50.5,50.5]
    wcs.wcs.crval=[12.,30.];wcs.wcs.cdelt=[-.001,.001]
    header=wcs.to_header();header['OBJECT']='M77'
    context=reference_context(header,(100,100,3))
    assert abs(context['ra']-12)<1e-6 and abs(context['dec']-30)<1e-6
    assert abs(context['fov']-.1)<1e-6
    assert set(context)=={'name','ra','dec','fov','hint'}

def test_catalog_aliases_suggest_without_network():
    for name,ra in [('M 77',40.6696),('NGC 1068',40.6696),('C56',11.763)]:
        context=reference_context(fits.Header({'OBJECT':name}),(100,100,3))
        assert abs(context['ra']-ra)<.01
        assert 'object name' in context['hint']

def test_toolbar_switches_tabbed_panels_in_one_click(tmp_path,monkeypatch):
    import app as application
    from PySide6 import QtCore,QtWidgets as W
    from test_session_updates import app_and_window
    class LocalPanel(W.QWidget):
        contextRequested=QtCore.Signal()
        def set_context(self,*args):pass
        def set_theme(self,*args):pass
        def cancel(self):pass
        def shutdown(self):pass
    monkeypatch.setattr(application,'ReferencePanel',LocalPanel)
    qt,window=app_and_window(tmp_path);window.show();qt.processEvents()
    window.toggle_reference();qt.processEvents()
    assert not window.reference_panel.visibleRegion().isEmpty()
    window.toggle_labels();qt.processEvents()
    assert not window.labels_panel.visibleRegion().isEmpty()
    window.toggle_reference();qt.processEvents()
    assert not window.reference_panel.visibleRegion().isEmpty()
    window.toggle_labels();qt.processEvents()
    assert not window.labels_panel.visibleRegion().isEmpty()
    window.close()


def test_reference_context_is_independent_from_editing_and_project_history(tmp_path,monkeypatch):
    import app as application
    import numpy as np
    from PySide6 import QtCore,QtWidgets as W
    from test_session_updates import app_and_window,settle,sample
    class LocalPanel(W.QWidget):
        contextRequested=QtCore.Signal()
        def __init__(self,parent=None):super().__init__(parent);self.contexts=[];self.cancels=0
        def set_context(self,context):self.contexts.append(context)
        def set_theme(self,*args):pass
        def cancel(self):self.cancels+=1
        def shutdown(self):pass
    monkeypatch.setattr(application,'ReferencePanel',LocalPanel)
    qt,window=app_and_window(tmp_path);window.show()
    data=sample();original=data.copy();window.loaded(data,fits.Header({'OBJECT':'M77'}));settle(qt,window)
    transfer=window.opening_stretch.copy();signature=window.project_signature()
    window.toggle_reference();qt.processEvents()
    panel=window.reference_panel;contexts=list(panel.contexts)
    assert window.project_signature()==signature and window.opening_stretch==transfer
    window.sliders['Brightness (stops ×100)'].setValue(20);window.commit_history();settle(qt,window)
    window.opening_mode.setCurrentIndex(1);settle(qt,window)
    window.undo_edit();settle(qt,window)
    window.select_crop(5,0,window.linear.shape[1],window.linear.shape[0])
    window.apply_crop.click();settle(qt,window)
    window.set_theme('Light');qt.processEvents()
    assert panel.contexts==contexts
    assert window.opening_stretch==transfer
    np.testing.assert_array_equal(window.original_linear,original)
    window.new_project();qt.processEvents()
    assert panel.contexts[-1]['ra'] is None and window.opening_stretch is None
    window.close();settle(qt,window)
