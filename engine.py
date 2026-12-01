"""Linear FITS processing. Never modifies input files."""
from pathlib import Path
import numpy as np
import cv2
import astroalign
from astropy.io import fits
from scipy.ndimage import gaussian_filter
import tifffile
from PIL import Image
from stack_store import AlignedFrames, combine
from opening_stretch import validate_opening_stretch,linked_midtones
from astro_adjustments import NEUTRAL_CURVE,tone_adjust,star_preserving_denoise


def read_fits(path, bayer='Auto'):
    with fits.open(path, memmap=False) as hdus:
        hdu = next((h for h in hdus if h.data is not None and h.data.ndim in (2, 3)), None)
        if hdu is None:
            raise ValueError('No 2D or RGB image found in FITS file.')
        data = np.array(hdu.data, dtype=np.float32)
        header = hdu.header.copy()
    if not np.isfinite(data).all():
        raise ValueError('FITS contains nonfinite pixels; repair the source before processing.')
    if data.ndim == 3:
        if data.shape[0] == 3:
            data = np.moveaxis(data, 0, -1)
        if data.shape[-1] != 3:
            raise ValueError('Only RGB cubes with three channels are supported.')
    else:
        pattern = str(header.get('BAYERPAT', '')).strip().upper() if bayer == 'Auto' else bayer
        if pattern in ('RGGB', 'BGGR', 'GRBG', 'GBRG'):
            if int(header.get('XBAYROFF', 0)) % 2 or int(header.get('YBAYROFF', 0)) % 2:
                raise ValueError('Odd Bayer offsets require a corrected Bayer pattern/header.')
            low, high = float(data.min()), float(data.max())
            scale = max(high - low, 1e-12)
            raw = np.round(np.clip((data-low)/scale, 0, 1)*65535).astype(np.uint16)
            # Explicit four-letter OpenCV codes avoid its ambiguous two-letter aliases.
            code = getattr(cv2, 'COLOR_Bayer'+pattern+'2RGB')
            data = cv2.cvtColor(raw, code).astype(np.float32)/65535*scale+low
        elif pattern not in ('', 'None'):
            raise ValueError(f'Unsupported Bayer pattern: {pattern}')
        else:
            data = np.repeat(data[..., None], 3, axis=-1)
    return data, header



def read_image(path,bayer='Auto'):
    if Path(path).suffix.lower() in ('.fit','.fits'):return read_fits(path,bayer)
    from PIL import ImageOps
    with Image.open(path) as source:
        if source.format not in ('JPEG','PNG'):raise ValueError('Choose a FITS, JPG or PNG image.')
        oriented=ImageOps.exif_transpose(source)
        if 'A' in oriented.getbands() or 'transparency' in oriented.info:
            rgba=oriented.convert('RGBA');base=Image.new('RGBA',rgba.size,(0,0,0,255));rgb=Image.alpha_composite(base,rgba).convert('RGB')
        else:rgb=oriented.convert('RGB')
        data=np.asarray(rgb,dtype=np.float32)/255
    header=fits.Header({'OBJECT':Path(path).stem,'EASRASTR':True})
    header.add_history('Imported display-encoded JPG/PNG; not linear sensor data.')
    return data,header


def frame_count(header):
    """Seestar uses STACKCNT; our stacks use NCOMBINE."""
    return max(int(header.get('STACKCNT', 1)), int(header.get('NCOMBINE', 1)))


def image_summary(data, header):
    count = frame_count(header)
    exposure = header.get('TOTALEXP')
    if exposure is None:
        exposure = float(header.get('EXPTIME', header.get('EXPOSURE', 0))) * count
    return (f"{header.get('OBJECT', 'Unknown target')} • {data.shape[1]} × {data.shape[0]} RGB"
            f" • {count} exposure(s) • {float(exposure):g} seconds total")


def stack(paths, bayer='Auto', progress=lambda s: None, cancelled=lambda: False,
          report_progress=lambda completed, total, stage: None, gpu=None, rejection='robust', quality=True, normalize_exposure=False):
    if len(paths) < 2:
        raise ValueError('Select at least two individual exposures, or open one finished stack.')
    for path in paths:
        if frame_count(fits.getheader(path)) > 1:
            raise ValueError(f'{Path(path).name} is already stacked. Use Open existing FITS stack.')
    if rejection not in ('legacy','robust'):raise ValueError('Unknown rejection mode')
    if rejection=='legacy':quality=False;normalize_exposure=False
    reference, header = read_fits(paths[0], bayer)
    from frame_quality import measure
    from stack_quality import quality_weights
    def exposure(hdr):
        try:value=float(hdr.get('EXPTIME',hdr.get('EXPOSURE',0)))
        except (ValueError,TypeError):return 0.
        return value if np.isfinite(value) and value>0 else 0.
    reference_exposure=exposure(header)
    all_exposures=[exposure(fits.getheader(path)) for path in paths]
    if normalize_exposure and not all(t>0 for t in all_exposures):
        progress('Exposure normalization disabled: every input needs positive finite exposure metadata.')
        normalize_exposure=False
    if not normalize_exposure and len(set(all_exposures))>1:
        progress('Exposure normalization unavailable/off: mixed exposure levels may reduce rejection reliability.')
    metrics=[]
    def metric(data,hdr):
        if not quality:return None
        try:
            hdr=hdr.copy()
            if normalize_exposure:hdr['EXPTIME']=reference_exposure
            return measure(data,hdr)
        except (ValueError,RuntimeError):return None

    h, w, _ = reference.shape
    # Explicit disk I/O and bounded staging buffers keep the entire stack out
    # of process RAM even after every aligned frame has been accessed.
    with AlignedFrames(reference.shape) as frames:
        frames.append(reference)
        metrics.append(metric(reference,header))
        report_progress(1, len(paths), 'Aligning exposures')
        total_exposure = reference_exposure
        accepted_times=[reference_exposure]
        for i, path in enumerate(paths[1:], 1):
            if cancelled():
                raise InterruptedError('Cancelled')
            progress(f'Aligning {i+1}/{len(paths)}: {Path(path).name}')
            moving, moving_header = read_fits(path, bayer)
            if moving.shape != reference.shape:
                raise ValueError(f'Image dimensions differ: {Path(path).name}')
            if normalize_exposure:moving *= reference_exposure/exposure(moving_header)
            measured=metric(moving,moving_header)
            try:
                transform, _ = astroalign.find_transform(moving.mean(axis=-1), reference.mean(axis=-1))
                aligned, footprint = astroalign.apply_transform(transform, moving, reference)
                aligned[footprint] = np.nan
                frames.append(aligned)
                metrics.append(measured)
                total_exposure += exposure(moving_header)
                accepted_times.append(exposure(moving_header))
                del aligned, footprint
            except (astroalign.MaxIterError, ValueError, RuntimeError) as exc:
                progress(f'Skipped {Path(path).name}: {exc}')
            del moving
            report_progress(i+1, len(paths), 'Aligning exposures')
        accepted = frames.count
        if accepted < 2:
            raise ValueError('Could not align a second exposure. Try a sharper reference frame first.')
        del reference
        weights=quality_weights(metrics) if quality else None
        progress(('Robust 4-MAD rejection (at least 8 covered frames)' if rejection=='robust' else 'Legacy 3-sigma rejection')+
                 ('; quality weights %.2f–%.2f.'%(weights.min(),weights.max()) if weights is not None else '; equal weights.'))
        if quality:
            unknown=sum(row is None or row.get('stars',0)<6 for row in metrics)
            progress(f'Quality weighting: {unknown} frame(s) lack reliable star metrics and keep neutral weight.')
        output = combine(frames, gpu, progress, cancelled, report_progress,weights=weights,rejection=rejection)
    header['NCOMBINE'] = accepted
    header['TOTALEXP'] = (total_exposure, 'Total accepted exposure time in seconds')
    header['EASREJ']=(rejection,'Pixel rejection mode')
    header['EASWGHT']=(bool(quality),'Relative quality weighting enabled')
    header['EASNORM']=(bool(normalize_exposure),'Pixels normalized to reference exposure')
    header['EXPMIN']=(min(accepted_times),'Minimum accepted exposure seconds')
    header['EXPMAX']=(max(accepted_times),'Maximum accepted exposure seconds')
    if weights is not None:
        header['WGHTMIN']=float(weights.min());header['WGHTMAX']=float(weights.max())
        header['EFFRAMES']=(float(weights.sum()**2/np.sum(weights**2)),'Global effective frame count before pixel rejection')
    header.add_history('Easy Astro Studio: star similarity alignment; '+rejection+' rejection.')
    if normalize_exposure:header.add_history('Linear values scaled to reference EXPTIME; TOTALEXP is actual accepted time.')
    if len(set(accepted_times))>1:header.add_history('Mixed exposure times: EXPTIME describes reference; see EXPMIN/EXPMAX/TOTALEXP.')
    return output, header


def background_model(linear):
    """Robust quadratic sky fit to grid medians; may also fit extended nebulosity.

    Coordinates are normalized to [-1, 1]. Coefficients can be reused at any
    preview size without refitting or touching the original image.
    """
    h, w, _ = linear.shape
    if min(h, w) < 24:
        return np.zeros((6, 3), dtype=np.float64)
    ys = np.linspace(0, h, 13, dtype=int)
    xs = np.linspace(0, w, 13, dtype=int)
    design, samples = [], []
    for y0, y1 in zip(ys[:-1], ys[1:]):
        for x0, x1 in zip(xs[:-1], xs[1:]):
            # Sampling every few pixels limits computation on very large frames.
            tile = linear[y0:y1:max(1, (y1-y0)//64), x0:x1:max(1, (x1-x0)//64)]
            valid = np.isfinite(tile).all(axis=-1) & (tile > 0).all(axis=-1)
            if valid.sum() < tile.shape[0]*tile.shape[1]*.8:
                continue
            x = (x0+x1-1)/max(w-1, 1)-1
            y = (y0+y1-1)/max(h-1, 1)-1
            design.append([1, x, y, x*x, x*y, y*y])
            samples.append(np.median(tile[valid], axis=0))
    if len(samples) < 24:
        return np.zeros((6, 3), dtype=np.float64)
    design, samples = np.array(design), np.array(samples)
    coefficients = np.zeros((6, 3), dtype=np.float64)
    for channel in range(3):
        keep = np.ones(len(samples), dtype=bool)
        for _ in range(5):
            fit = np.linalg.lstsq(design[keep], samples[keep, channel], rcond=None)[0]
            residual = samples[:, channel]-design@fit
            center = np.median(residual[keep])
            scatter = max(float(1.4826*np.median(np.abs(residual[keep]-center))), 1e-6)
            new_keep = np.abs(residual-center) < 2.5*scatter
            if new_keep.sum() < 24 or np.array_equal(new_keep, keep):
                break
            keep = new_keep
        coefficients[:, channel] = fit
    return coefficients


def correct_background(linear, strength=0, model=None):
    image = linear.astype(np.float32).copy()
    np.nan_to_num(image,copy=False,nan=0.,posinf=0.,neginf=0.)
    if isinstance(model,dict):model=model.get('background')
    if strength == 0:
        return image
    if model is None:
        model = background_model(linear)
    h, w, _ = image.shape
    x = np.linspace(-1, 1, w, dtype=np.float32)[None, :, None]
    # Row blocks avoid allocating another full image for the fitted background.
    for first in range(0, h, 64):
        last = min(first+64, h)
        y = np.linspace(-1, 1, h, dtype=np.float32)[first:last, None, None]
        # Leave the constant term intact; remove only spatial variation.
        sky = x*model[1]+y*model[2]+x*x*model[3]+x*y*model[4]+y*y*model[5]
        image[first:last] -= strength*sky.astype(np.float32)
    return image


def adjust_sky(image,amount=0):
    """Display shadow adjustment; bright stars receive progressively less change."""
    if amount==0:return image
    light=image @ np.array([.2126,.7152,.0722],dtype=np.float32)
    weight=np.clip((.6-light)/.6,0,1)**2
    return np.clip(image+np.float32(amount*.25)*weight[...,None],0,1)


def normalization_statistics(linear,black=.1,gradient=0,gains=(1,1,1),model=None):
    """Measure shared preview black/white points on a fixed source sample."""
    if isinstance(model,dict) and model.get('display_encoded'):
        image=correct_background(linear,gradient,model['background'])
        return (np.percentile(image,black,axis=(0,1)) if black else 0),1.
    image=correct_background(linear,gradient,model)
    valid=np.isfinite(linear).all(axis=-1)&(linear>0).all(axis=-1)
    if isinstance(model,dict) and model.get('opening_stretch') is not None:
        opening=validate_opening_stretch(model['opening_stretch'])
        floor=opening[0]
        if black and np.any(valid):
            light=image[valid]@np.array([.2126,.7152,.0722],dtype=np.float32)
            floor=max(floor,float(np.percentile(light,black)))
        return floor,max(opening[1]-floor,1e-12)
    if not np.any(valid):return np.zeros(3),1.
    floor=np.percentile(image[valid],black,axis=0)
    scaled=np.maximum(image-floor,0)*np.asarray(gains,dtype=np.float32)
    return floor,max(float(np.percentile(scaled[valid],99.9)),1e-12)


def normalize_image(linear,black=.1,gradient=0,gains=(1,1,1),model=None,statistics=None):
    if isinstance(model,dict) and model.get('display_encoded'):
        image=correct_background(linear,gradient,model['background'])
        floor=(np.percentile(image,black,axis=(0,1)) if black else 0) if statistics is None else statistics[0]
        return np.clip((image-floor)*np.asarray(gains,dtype=np.float32),0,1),np.ones(linear.shape[:2],dtype=bool)
    image=correct_background(linear,gradient,model)
    valid=np.isfinite(linear).all(axis=-1)&(linear>0).all(axis=-1)
    if isinstance(model,dict) and model.get('opening_stretch') is not None:
        floor,white=statistics if statistics is not None else normalization_statistics(linear,black,gradient,gains,model)
        return np.clip(np.maximum(image-floor,0)*np.asarray(gains,dtype=np.float32)/white,0,1),valid
    sample=image[valid]
    if not sample.size:return np.zeros_like(image),valid
    floor=np.percentile(sample,black,axis=0) if statistics is None else statistics[0]
    image=np.maximum(image-floor,0)
    image*=np.asarray(gains,dtype=np.float32)
    white=max(float(np.percentile(image[valid],99.9)),1e-12) if statistics is None else statistics[1]
    return np.clip(image/white,0,1),valid


def background_color_offsets(image,valid=None):
    """Estimate a global sky-color offset, not a photometric calibration.

    Use a fixed source-grid sample and a middle-low luminance band to reduce
    influence from bright stars, dark borders and isolated outliers. Diffuse
    colored objects can still enter this band, hence the opt-in strength.
    """
    step=max(1,int(np.ceil(max(image.shape[:2])/512)))
    sample=image[::step,::step]
    good=np.isfinite(sample).all(axis=-1)
    if valid is not None:good &= valid[::step,::step]
    pixels=sample[good]
    if len(pixels)<16:return np.zeros(3,dtype=np.float32)
    luma=np.array([.2126,.7152,.0722],dtype=np.float32)
    light=pixels@luma
    low,high=np.percentile(light,[25,60])
    sky=pixels[(light>=low)&(light<=high)]
    if len(sky)<16:return np.zeros(3,dtype=np.float32)
    color=np.median(sky,axis=0)
    neutral=float(color@luma)
    return np.asarray(color-neutral,dtype=np.float32)


def neutralize_background(image,amount=0,valid=None,offsets=None):
    if amount==0:return image
    if not np.isfinite(amount) or not 0<=amount<=1:
        raise ValueError('Background neutralization must be between 0 and 1')
    offsets=background_color_offsets(image,valid) if offsets is None else offsets
    result=np.clip(image-np.float32(amount)*np.asarray(offsets,dtype=np.float32),0,1)
    if valid is not None:result[~valid]=0
    return result


def render(linear, stretch=30, black=0.1, saturation=1, denoise=0,
           gradient=0, gains=(1, 1, 1), brightness=0, contrast=1, sky=0, midtones=0, star_denoise=0, star_protection=1, curve=NEUTRAL_CURVE, legacy_sky=0, background_neutralization=0, model=None, gpu=None,normalization=None,prepared=None):
    image,valid=normalization if normalization is not None else normalize_image(linear,black,gradient,gains,model)
    if not np.any(valid):return np.zeros_like(image)
    image=prepared if prepared is not None else star_preserving_denoise(neutralize_background(image,background_neutralization,valid),star_denoise,star_protection,valid)
    if isinstance(model,dict) and model.get('opening_stretch') is not None:
        image=linked_midtones(image,validate_opening_stretch(model['opening_stretch'])[2])
    if gpu is not None and not gpu.disabled:
        try:
            result = gpu.process(image, stretch, saturation, denoise, brightness, contrast)
            if not np.isfinite(result).all():
                raise RuntimeError('GPU returned nonfinite pixels')
        except Exception as exc:
            gpu.disabled = True
            gpu.last_error = str(exc)
            # Re-run from the same normalized image on CPU after a GPU failure.
        else:
            result=tone_adjust(adjust_legacy_sky(adjust_sky(result,sky),legacy_sky),midtones,curve)
            result[~valid] = 0
            return result
    image = np.arcsinh(image*stretch)/np.arcsinh(stretch) if stretch > 0 else image
    if denoise:
        image = gaussian_filter(image, sigma=(denoise, denoise, 0))
    luminance = image @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    image = np.clip(luminance[..., None]+saturation*(image-luminance[..., None]), 0, 1)
    if brightness != 0 or contrast != 1:
        image = np.clip((image*(2.**brightness)-.18)*contrast+.18,0,1)
    image=tone_adjust(adjust_legacy_sky(adjust_sky(image,sky),legacy_sky),midtones,curve)
    image[~valid] = 0
    return image


def adjust_legacy_sky(image, stops=0):
    if stops == 0:
        return image
    luminance = image @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    # Smooth luminance weighting, not an inferred sky/object segmentation.
    weight = (1-np.clip(luminance, 0, 1))**3
    gain = np.exp2(np.float32(stops)*weight)
    return np.clip(image*gain[..., None], 0, 1)


def fit_crop_ratio(bounds, ratio):
    """Center the largest exact integer-ratio rectangle inside pixel bounds."""
    from math import gcd
    x0, y0, x1, y1 = map(int, bounds)
    if x1 <= x0 or y1 <= y0:
        raise ValueError('Crop must have positive width and height.')
    if ratio is None:
        return x0, y0, x1, y1
    rw, rh = map(int, ratio)
    if rw <= 0 or rh <= 0:
        raise ValueError('Crop ratio must be positive.')
    factor = gcd(rw, rh); rw //= factor; rh //= factor
    multiple = min((x1-x0)//rw, (y1-y0)//rh)
    if multiple < 1:
        raise ValueError('Selection is too small for this pixel ratio.')
    width, height = rw*multiple, rh*multiple
    left, top = x0+((x1-x0)-width)//2, y0+((y1-y0)-height)//2
    return left, top, left+width, top+height


def resize_crop(bounds, edges, point, image_size, ratio=None):
    """Resize a crop, keeping opposite edges fixed and optional ratio exact."""
    from math import gcd
    x0,y0,x1,y1=map(int,bounds);px,py=map(int,point);w,h=map(int,image_size)
    if ratio is None:
        if 'l' in edges:x0=max(0,min(px,x1-1))
        if 'r' in edges:x1=min(w,max(px,x0+1))
        if 't' in edges:y0=max(0,min(py,y1-1))
        if 'b' in edges:y1=min(h,max(py,y0+1))
        return x0,y0,x1,y1
    rw,rh=map(int,ratio);divisor=gcd(rw,rh);rw//=divisor;rh//=divisor
    horizontal='l' in edges or 'r' in edges;vertical='t' in edges or 'b' in edges
    ax=x1 if 'l' in edges else x0
    ay=y1 if 't' in edges else y0
    if horizontal and vertical:
        available_x=ax if 'l' in edges else w-ax
        available_y=ay if 't' in edges else h-ay
        maximum=min(available_x//rw,available_y//rh)
        wanted=min(round(abs(px-ax)/rw),round(abs(py-ay)/rh))
    elif horizontal:
        cy=(y0+y1)/2
        maximum=min((ax if 'l' in edges else w-ax)//rw,int(2*min(cy,h-cy)//rh))
        wanted=round(abs(px-ax)/rw)
    else:
        cx=(x0+x1)/2
        maximum=min((ay if 't' in edges else h-ay)//rh,int(2*min(cx,w-cx)//rw))
        wanted=round(abs(py-ay)/rh)
    if maximum<1:return bounds
    k=max(1,min(maximum,wanted));width,height=k*rw,k*rh
    if horizontal:
        left=ax-width if 'l' in edges else ax
    else:left=round((x0+x1-width)/2)
    if vertical:
        top=ay-height if 't' in edges else ay
    else:top=round((y0+y1-height)/2)
    left=max(0,min(w-width,left));top=max(0,min(h-height,top))
    return left,top,left+width,top+height


def crop_image(linear, header, left=0, right=0, top=0, bottom=0):
    """Crop RGB pixels and shift FITS WCS reference pixels without resampling."""
    h, w, _ = linear.shape
    margins = (left, right, top, bottom)
    if any(not isinstance(v, (int, np.integer)) or v < 0 for v in margins):
        raise ValueError('Crop margins must be nonnegative whole pixels.')
    if left+right >= w or top+bottom >= h:
        raise ValueError('Crop must leave at least one pixel in each dimension.')
    cropped = linear[top:h-bottom, left:w-right]
    hdr = header.copy()
    # Alternate WCS versions use letter suffixes. SIP offsets share CRPIX.
    for suffix in ['', *'ABCDEFGHIJKLMNOPQRSTUVWXYZ']:
        for axis, shift in ((1, left), (2, top)):
            key = f'CRPIX{axis}{suffix}'
            if key in hdr:
                hdr[key] = float(hdr[key])-shift
    hdr['IMAGEW'] = cropped.shape[1]
    hdr['IMAGEH'] = cropped.shape[0]
    hdr.add_history(f'Crop: left={left}, right={right}, top={top}, bottom={bottom} pixels.')
    return cropped, hdr


def export_basename(header, fallback='image'):
    """Use the target name as a safe Windows filename, without an extension."""
    import re
    name = str(header.get('OBJECT', '')).strip() or str(fallback).strip() or 'image'
    # Normalize common catalogue names: C 56 -> C56, NGC 7000 -> NGC7000.
    name = re.sub(r'^([A-Za-z]+)\s+(\d+[A-Za-z]?)$', r'\1\2', name)
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name)
    name = re.sub(r'\s+', '_', name).strip(' .')[:100].rstrip(' .') or 'image'
    if name.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*[f'COM{i}' for i in range(1,10)],*[f'LPT{i}' for i in range(1,10)]}:
        name = 'Object_'+name
    return name


def save(path, linear, rendered, header):
    suffix = Path(path).suffix.lower()
    if suffix in ('.fit', '.fits'):
        hdr = header.copy()
        for key in ('BAYERPAT', 'XBAYROFF', 'YBAYROFF'):
            hdr.remove(key, ignore_missing=True, remove_all=True)
        hdr.add_history(('Saved display-encoded RGB imported from JPG/PNG.' if header.get('EASRASTR') else 'Saved linear RGB; axis 3 is R,G,B.')+' Display adjustments not applied.')
        fits.writeto(path, np.moveaxis(linear, -1, 0), hdr, overwrite=True)
    elif suffix in ('.tif', '.tiff'):
        tifffile.imwrite(path, np.round(rendered*65535).astype(np.uint16), photometric='rgb')
    elif suffix in ('.jpg', '.jpeg'):
        Image.fromarray(np.round(rendered*255).astype(np.uint8)).save(path,quality=95,subsampling=0,progressive=True)
    elif suffix == '.png':
        Image.fromarray(np.round(rendered*255).astype(np.uint8)).save(path)
    else:
        raise ValueError('Choose .fits, .tif, .tiff, .png, .jpg or .jpeg.')


def auto_sky_adjustments(linear,settings,model=None,size=None,target=.12):
    """Suggest a reversible darker display; never alter source pixels/black point.

    A lower-middle luminance estimate is not a semantic sky mask. Extended
    nebulosity can affect it. Work at preview scale to keep the action bounded.
    """
    h,w=linear.shape[:2]
    size=size or (w,h);factor=max(1,max(size)/768)
    size=(max(1,round(size[0]/factor)),max(1,round(size[1]/factor)))
    sample=linear if size==(w,h) else cv2.resize(linear,size,interpolation=cv2.INTER_AREA)
    values=list(settings);normalization=normalize_image(sample,values[1],values[4],values[5],model)
    valid=normalization[1]
    if valid.sum()<16:return tuple(values)
    def level(v):
        image=render(sample,*v,model=model,normalization=normalization)
        return float(np.percentile((image@np.array([.2126,.7152,.0722],dtype=np.float32))[valid],35))
    if level(values)<=target:return tuple(values)
    values[8]=0  # No shadow-offset clipping is introduced by the suggestion.
    low=list(values);low[0]=0
    if level(low)<=target:
        lo,hi=0,int(values[0])
        while lo<hi:
            mid=(lo+hi+1)//2;candidate=list(values);candidate[0]=mid
            if level(candidate)<=target:lo=mid
            else:hi=mid-1
        values[0]=lo
    else:
        values[0]=0;lo,hi=-2.,float(values[6])
        for _ in range(9):
            mid=(lo+hi)/2;candidate=list(values);candidate[6]=mid
            if level(candidate)<=target:lo=mid
            else:hi=mid
        values[6]=round(lo,2)
    return tuple(values)
