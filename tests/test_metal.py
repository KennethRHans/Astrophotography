import sys
import numpy as np
import pytest
import engine


def test_mac_stacking_factory_does_not_request_metal(monkeypatch):
    import gpu
    monkeypatch.setattr(sys, 'platform', 'darwin')
    assert gpu.create_gpu_processor(for_stacking=True) is None


@pytest.mark.skipif(sys.platform != 'darwin', reason='Metal requires macOS')
def test_metal_matches_cpu_and_preserves_input():
    import ctypes
    from metal_gpu import MetalProcessor
    probe = ctypes.CDLL('/System/Library/Frameworks/Metal.framework/Metal')
    probe.MTLCreateSystemDefaultDevice.restype = ctypes.c_void_p
    if not probe.MTLCreateSystemDefaultDevice():
        pytest.skip('Runner has no Metal device; numerical GPU validation needs a real Mac')
    processor = MetalProcessor()  # Shader/bridge/validation failures must fail, not skip.
    try:
        image = np.random.default_rng(44).uniform(100, 1500, (80, 100, 3)).astype('float32')
        image[:2] = 0
        original = image.copy()
        for stretch, smoothing, saturation, brightness, contrast in [
            (0, 0, 0, 0, 1), (30, .8, 1.3, .5, 1.4),
            (17, 1.5, 2, -.5, .8), (60, 3, 1, 0, 1),
        ]:
            settings = dict(stretch=stretch, denoise=smoothing, saturation=saturation,
                            brightness=brightness, contrast=contrast, sky=.75, midtones=.35,
                            star_denoise=.4, star_protection=.8, curve=(0,350,650,820,1000), background_neutralization=.75)
            expected = engine.render(image, **settings)
            actual = engine.render(image, gpu=processor, **settings)
            assert not processor.disabled, processor.last_error
            np.testing.assert_allclose(actual, expected, atol=3e-5, rtol=3e-5)
            np.testing.assert_array_equal(image, original)
        from preview_render import PreviewRenderer
        renderer=PreviewRenderer()
        settings=(30,.1,1,.8,0,(1,1,.75),.2,1.1,0,0,0,1,(0,250,500,750,1000),0,.75)
        draft=renderer.render(image,(50,40),settings,None,processor,False)
        settled=renderer.render(image,(100,80),settings,None,processor,False)
        assert not processor.disabled
        np.testing.assert_array_equal(draft['bins'],settled['bins'])
        assert (draft['black'],draft['white'])==(settled['black'],settled['white'])
    finally:
        processor.close()


def test_gpu_switch_requests_adjustments_backend(monkeypatch):
    import gpu
    from app import Window
    from PySide6.QtWidgets import QApplication
    qt = QApplication.instance() or QApplication([])
    class Adjustments:
        name = 'Test adjustments GPU'
        disabled = False
        last_error = None
    calls = []
    def factory(for_stacking=False):
        calls.append(for_stacking)
        return None if for_stacking else Adjustments()
    monkeypatch.setattr(gpu, 'create_gpu_processor', factory)
    window = Window(ask_on_close=False)
    window.use_gpu.setChecked(True)
    assert calls == [False]
    assert window.gpu is not None and window.use_gpu.isChecked()
    window.use_gpu.setChecked(False)
    window.close()


@pytest.mark.skipif(sys.platform != 'darwin', reason='Metal requires macOS')
def test_adaptive_metal_matches_cpu():
    import ctypes
    from metal_gpu import MetalProcessor
    from opening_stretch import opening_statistics
    from test_opening_stretch import image
    probe=ctypes.CDLL('/System/Library/Frameworks/Metal.framework/Metal')
    probe.MTLCreateSystemDefaultDevice.restype=ctypes.c_void_p
    if not probe.MTLCreateSystemDefaultDevice():
        pytest.skip('Runner has no Metal device')
    processor=MetalProcessor()
    data=image();original=data.copy()
    model=dict(opening_stretch=opening_statistics(data),background=np.zeros((6,3)))
    try:
        for stretch,exposure in [(0,0),(7,.2),(0,-.3)]:
            kwargs=dict(stretch=stretch,black=0,brightness=exposure,saturation=1.2,
                midtones=.1,star_denoise=.2,background_neutralization=.3,model=model)
            expected=engine.render(data,**kwargs);actual=engine.render(data,gpu=processor,**kwargs)
            assert not processor.disabled,processor.last_error
            np.testing.assert_allclose(actual,expected,atol=3e-5,rtol=3e-5)
            np.testing.assert_array_equal(data,original)
    finally:processor.close()
