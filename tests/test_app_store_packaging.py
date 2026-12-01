import datetime as dt
import importlib.util
from pathlib import Path
import plistlib
import sys
import pytest
import macos_distribution

spec=importlib.util.spec_from_file_location('package_app_store',Path(__file__).resolve().parents[1]/'scripts/package_app_store.py')
release=importlib.util.module_from_spec(spec);spec.loader.exec_module(release)


def profile():
    return dict(Platform=['OSX'],TeamIdentifier=[release.TEAM],ExpirationDate=dt.datetime(2099,1,1),Entitlements={
        'com.apple.application-identifier':release.TEAM+'.'+release.BUNDLE,
        'com.apple.developer.team-identifier':release.TEAM})


def test_distribution_entitlements_and_build_validation():
    p=profile();ent=release.validate_profile(p,'1.60','1')
    assert ent['com.apple.security.app-sandbox'] is True
    assert ent['com.apple.security.files.user-selected.read-write'] is True
    assert ent['com.apple.security.network.client'] is True
    assert 'com.apple.security.app-sandbox' not in p['Entitlements']
    for build in ('0','bad','1;echo','123456789'):
        with pytest.raises(ValueError):release.validate_profile(p,'1.60',build)


@pytest.mark.parametrize('change',[
    {'Platform':['iOS']}, {'TeamIdentifier':['OTHER']}, {'ExpirationDate':dt.datetime(2000,1,1)},
    {'ProvisionedDevices':['test']}, {'ProvisionsAllDevices':True},
    {'Entitlements':{'com.apple.application-identifier':'OTHER.app'}},
])
def test_wrong_distribution_profiles_rejected(change):
    p=profile();p.update(change)
    with pytest.raises(ValueError):release.validate_profile(p,'1.60','1')


def test_development_entitlement_rejected():
    p=profile();p['Entitlements']['get-task-allow']=True
    with pytest.raises(ValueError):release.validate_profile(p,'1.60','1')


def test_macho_discovery_ignores_resources_and_symlinks(tmp_path):
    binary=tmp_path/'Contents/MacOS/EasyAstroStudio';binary.parent.mkdir(parents=True)
    binary.write_bytes(bytes.fromhex('cffaedfe')+b'code')
    (tmp_path/'resource.txt').write_text('content')
    (tmp_path/'alias').symlink_to(binary)
    assert release.macho_paths(tmp_path)==[binary]


def test_store_marker_requires_frozen_bundle(tmp_path,monkeypatch):
    executable=tmp_path/'Test.app/Contents/MacOS/Test';executable.parent.mkdir(parents=True)
    info=executable.parent.parent/'Info.plist';info.write_bytes(plistlib.dumps({'EASMacAppStoreBuild':True}))
    monkeypatch.setattr(sys,'platform','darwin');monkeypatch.setattr(sys,'executable',str(executable))
    monkeypatch.setattr(sys,'frozen',True,raising=False)
    assert macos_distribution.app_store_build()
    monkeypatch.setattr(sys,'frozen',False)
    assert not macos_distribution.app_store_build()


@pytest.mark.parametrize('store',[False,True])
def test_apple_builds_omit_external_tipping_control(tmp_path,monkeypatch,store):
    from test_session_updates import app_and_window,settle
    monkeypatch.setattr(macos_distribution,'app_store_build',lambda:store)
    app,window=app_and_window(tmp_path)
    assert not hasattr(window,'coffee_button')
    import community_links
    assert not hasattr(community_links,'COFFEE_URL')
    assert not window.feedback_button.isHidden()
    window.close();settle(app,window)


def test_duplicate_names_resolve_to_profile_authorized_fingerprint():
    import hashlib
    chosen=b'profile-authorized-cert';other=b'other-cert'
    chosen_hash=hashlib.sha1(chosen).hexdigest().upper();other_hash=hashlib.sha1(other).hexdigest().upper()
    name='3rd Party Mac Developer Application: Kenneth Hans ('+release.TEAM+')'
    listing=f'1) {other_hash} "{name}"\n2) {chosen_hash} "{name}"\n3) {chosen_hash} "{name}"'
    p=profile();p['DeveloperCertificates']=[chosen]
    assert release.resolve_app_identity(name,p,listing)==chosen_hash
    assert release.resolve_app_identity(chosen_hash.lower(),p,listing)==chosen_hash
    with pytest.raises(ValueError):release.resolve_app_identity(other_hash,p,listing)
    p['DeveloperCertificates']=[chosen,other]
    with pytest.raises(ValueError):release.resolve_app_identity(name,p,listing)
    assert release.resolve_app_identity(chosen_hash,p,listing)==chosen_hash


def test_minimum_macos_matches_highest_shipped_deployment_target(tmp_path,monkeypatch):
    a=tmp_path/'a';b=tmp_path/'b'
    monkeypatch.setattr(release,'macho_paths',lambda app:[a,b])
    commands={a:b'cmd LC_BUILD_VERSION\n cmdsize 32\n platform 1\n minos 14.0\n sdk 26.0\n',
              b:b'cmd LC_VERSION_MIN_MACOSX\n cmdsize 16\n version 15.2\n sdk 26.0\n'}
    monkeypatch.setattr(release,'run',lambda *args:commands[args[-1]])
    assert release.minimum_system_version(tmp_path)=='15.2'
    commands[a]=b' minos 11.0\n';commands[b]=b' minos 10.15\n'
    assert release.minimum_system_version(tmp_path)=='12.0'
    commands[b]=b' minos 14.1.2\n'
    assert release.minimum_system_version(tmp_path)=='14.1.2'
    commands[b]=b' sdk 26.0\n'
    with pytest.raises(ValueError,match='deployment target'):release.minimum_system_version(tmp_path)


def test_store_metadata_includes_deployment_target_before_signing():
    source={'CFBundleIdentifier':release.BUNDLE,'CFBundleShortVersionString':'1.60'}
    info=release.store_bundle_info(source,'2','14.0')
    assert info['LSMinimumSystemVersion']=='14.0' and info['CFBundleVersion']=='2'
    assert info['CFBundleShortVersionString']=='1.60' and info['EASMacAppStoreBuild']
    assert 'LSMinimumSystemVersion' not in source


def test_installer_duplicate_names_require_explicit_hash_and_correct_team():
    name='3rd Party Mac Developer Installer: Kenneth Hans ('+release.TEAM+')'
    a='73945653EA85FD5429E955CDC2B63FE4A59F7B4C';b='E91D11A2FC2299B6FE392B2FAC46892B6B3B37A2'
    listing=f'1) {a} "{name}"\n2) {b} "{name}"\n3) {b} "{name}"'
    with pytest.raises(ValueError):release.resolve_installer_identity(name,listing)
    assert release.resolve_installer_identity(b.lower(),listing)==b
    assert release.resolve_installer_identity(name,f'1) {b} "{name}"')==b
    for other in (name.replace(release.TEAM,'OTHER'),name.replace('Installer','Application')):
        with pytest.raises(ValueError):release.resolve_installer_identity(b,f'1) {b} "{other}"')


def test_staged_quarantine_cleanup_and_final_guard(tmp_path,monkeypatch):
    calls=[]
    def clean(*args):calls.append(args);return b''
    monkeypatch.setattr(release,'run',clean)
    release.clear_download_attributes(tmp_path)
    release.verify_no_quarantine(tmp_path)
    assert calls==[('xattr','-cr',tmp_path),('xattr','-r',tmp_path)]
    monkeypatch.setattr(release,'run',lambda *args:b'app/Contents/_CodeSignature/CodeResources: com.apple.quarantine\n')
    with pytest.raises(ValueError,match='quarantine'):release.verify_no_quarantine(tmp_path)
