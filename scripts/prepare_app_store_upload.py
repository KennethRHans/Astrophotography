"""Create the next Store PKG from the exact sandbox Ken accepted. Never uploads."""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
APP_CERT='4ADC3FFE12696E7627BBD425DBFA4444FB2A108B'
INSTALLER_CERT='E91D11A2FC2299B6FE392B2FAC46892B6B3B37A2'


def verify_archive(path,expected):
    if not re.fullmatch(r'[0-9a-f]{64}',expected):
        raise ValueError('Invalid tested-app checksum in the release manifest')
    digest=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):digest.update(chunk)
    if digest.hexdigest()!=expected:
        raise ValueError('App ZIP checksum differs from the tested download; signing stopped')
    return digest.hexdigest()


def output_for(build,version,home):
    if not re.fullmatch(r'[1-9]\d{0,3}(?:\.\d{1,2}){0,2}',build):
        raise ValueError('Use a numeric Apple build number, such as 5 or 6')
    return home/'Desktop'/('EasyAstroStudio-'+version+'-build'+build+'.pkg')


def require_new_output(path):
    if path.exists() or path.with_suffix('.json').exists():
        raise ValueError('Output already exists: '+str(path)+
            '. Keep the old files and choose --build-number 6 (or the next unused number).')


def prepare(args):
    if sys.platform!='darwin':raise ValueError('Run this signing kit on your Mac')
    manifest=json.loads((ROOT/'release-manifest.json').read_text(encoding='utf-8'))
    sys.path.insert(0,str(ROOT))
    from app_version import APPLE_VERSION
    if manifest['version']!=APPLE_VERSION:raise ValueError('Release kit version mismatch')
    output=(args.output or output_for(args.build_number,APPLE_VERSION,Path.home())).expanduser().resolve()
    # Validate even when --output is supplied.
    output_for(args.build_number,APPLE_VERSION,Path.home())
    require_new_output(output)
    archive=ROOT/manifest['app_archive']
    archive_hash=verify_archive(archive,manifest['app_archive_sha256'])
    profile=args.profile.expanduser().resolve()
    keychain=args.keychain.expanduser().resolve()
    if not profile.is_file():
        raise ValueError('Provisioning profile not found: '+str(profile)+
            '. Use --profile followed by your existing Mac App Store profile path.')
    if not keychain.is_file():raise ValueError('Keychain not found: '+str(keychain))
    work=ROOT/'work';work.mkdir(exist_ok=True)
    audit_path=work/('upload-build'+args.build_number+'-api-audit.json')
    with tempfile.TemporaryDirectory(prefix='tested-upload-',dir=work) as folder:
        stage=Path(folder)
        subprocess.run(['ditto','-x','-k',str(archive),str(stage)],check=True)
        app=stage/'EasyAstroStudio.app'
        info=plistlib.loads((app/'Contents/Info.plist').read_bytes())
        if (info.get('CFBundleIdentifier')!=manifest['bundle_id'] or
                info.get('CFBundleShortVersionString')!=APPLE_VERSION):
            raise ValueError('Extracted app does not match the accepted release')
        subprocess.run(['codesign','--verify','--deep','--strict',str(app)],check=True)
        subprocess.run([sys.executable,str(ROOT/'scripts/audit_macos_apis.py'),str(app),
            '--output',str(audit_path),'--require-clean'],check=True)
        print('Signing tested app '+manifest['tested_runtime_commit']+' as build '+args.build_number,flush=True)
        subprocess.run([sys.executable,str(ROOT/'scripts/package_app_store.py'),
            '--app',str(app),'--profile',str(profile),'--app-identity',args.app_identity,
            '--installer-identity',args.installer_identity,'--keychain',str(keychain),
            '--build-number',args.build_number,'--output',str(output)],check=True)
    report_path=output.with_suffix('.json')
    report=json.loads(report_path.read_text())
    audit=json.loads(audit_path.read_text())
    report.update(tested_runtime_commit=manifest['tested_runtime_commit'],
        tested_app_archive_sha256=archive_hash,tested_download_run=manifest['tested_download_run'],
        api_audit=dict(mach_o_count=audit['mach_o_count'],
            flagged_symbol_references=audit['flagged_symbol_references']))
    report_path.write_text(json.dumps(report,indent=2)+'\n')
    print('\nReady for Transporter: '+str(output),flush=True)
    print('Package report: '+str(report_path),flush=True)
    print('This script has not uploaded or submitted the app.',flush=True)
    return output


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-number',default='5')
    parser.add_argument('--profile',type=Path,default=Path.home()/'Documents/comastrivantaeasyastrostudio.provisionprofile')
    parser.add_argument('--app-identity',default=APP_CERT)
    parser.add_argument('--installer-identity',default=INSTALLER_CERT)
    parser.add_argument('--keychain',type=Path,default=Path.home()/'Library/Keychains/login.keychain-db')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    try:prepare(args)
    except (ValueError,KeyError,OSError,subprocess.CalledProcessError) as error:
        parser.exit(1,'Upload preparation stopped: '+str(error)+'\n')


if __name__=='__main__':main()
