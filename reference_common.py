"""Public pointing and fixed-service policy for Object Reference."""
import math
import re
from urllib.parse import urlsplit
SURVEY_PATHS={
 'stpubdata.s3.us-east-1.amazonaws.com':'/mast/skybackgrounds/DSSColor/',
 'casda.csiro.au':'/hips/DSS2/color/',
 'hips.china-vo.org':'/m/CDS_P_DSS2_color/',
 'skies.esac.esa.int':'/DSSColor/',
 'cdn.skies.esac.esa.int':'/DSSColor/',
 'skyview.gsfc.nasa.gov':'/current/cgi/runquery.pl',
}

def allowed_remote(url):
    if not isinstance(url,str) or len(url)>4096:return False
    try:
        parsed=urlsplit(url);port=parsed.port
    except ValueError:return False
    prefix=SURVEY_PATHS.get(parsed.hostname)
    return bool(parsed.scheme=='https' and not parsed.username and not parsed.password
                and port in (None,443) and prefix and parsed.path.startswith(prefix))


def reference_context(header=None,shape=None,solution=None):
    """Return only public pointing information, never the complete FITS header."""
    from object_identification import celestial_wcs,catalog
    from astropy.wcs.utils import proj_plane_pixel_scales
    name=str(header.get('OBJECT','')).strip() if header is not None else ''
    if shape is not None:
        try:
            wcs=celestial_wcs(solution if solution is not None else header,shape)
            height,width=shape[:2]
            ra,dec=wcs.pixel_to_world_values((width-1)/2,(height-1)/2)
            scales=proj_plane_pixel_scales(wcs)
            fov=max(float(scales[0])*width,float(scales[1])*height)
            if all(math.isfinite(float(x)) for x in (ra,dec,fov)) and fov>0:
                return dict(name=name or 'Current image field',ra=float(ra)%360,dec=float(dec),
                    fov=round(min(10,max(.05,fov)),5),
                    hint='Suggested from the current image’s sky solution. Check the field before loading. The reference is a square view, not registered to your image.')
        except (ValueError,TypeError,AttributeError):
            pass
    key=re.sub(r'[^A-Z0-9]','',name.upper())
    key={'C56':'NGC246'}.get(key,key)
    def canonical(value):
        value=re.sub(r'[^A-Z0-9]','',value.upper())
        return re.sub(r'^(NGC|IC|M|C)0+(?=\d)',r'\1',value)
    if key:
        for row in catalog():
            if canonical(key) in [canonical(alias) for alias in row['name'].split('/')]:
                return dict(name=name,ra=row['ra'],dec=row['dec'],fov=.5,
                    hint='Suggested from the object name in the bundled catalog. No complete sky solution was available. Set the field width and check the target before loading.')
    return dict(name=name or 'Custom sky coordinates',ra=None,dec=None,fov=.5,
        hint='No reliable sky position found. Select a listed object or enter RA and Dec in degrees. No request has been made.')
