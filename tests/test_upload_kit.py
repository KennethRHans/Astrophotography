import importlib.util
import hashlib
from pathlib import Path
import pytest

spec=importlib.util.spec_from_file_location('prepare_app_store_upload',
    Path(__file__).resolve().parents[1]/'scripts/prepare_app_store_upload.py')
kit=importlib.util.module_from_spec(spec);spec.loader.exec_module(kit)


def test_wrong_app_archive_rejected_without_changing_files(tmp_path):
    archive=tmp_path/'tested.zip';archive.write_bytes(b'wrong build')
    with pytest.raises(ValueError,match='differs'):
        kit.verify_archive(archive,hashlib.sha256(b'accepted build').hexdigest())
    assert archive.read_bytes()==b'wrong build'
    assert list(tmp_path.iterdir())==[archive]


def test_accepted_archive_hash_is_exact_and_read_only(tmp_path):
    archive=tmp_path/'tested.zip';data=b'accepted app zip';archive.write_bytes(data)
    digest=hashlib.sha256(data).hexdigest()
    assert kit.verify_archive(archive,digest)==digest
    assert archive.read_bytes()==data


def test_existing_pkg_or_report_is_preserved(tmp_path):
    output=tmp_path/'build5.pkg'
    for existing in [output,output.with_suffix('.json')]:
        existing.write_text('keep')
        with pytest.raises(ValueError,match='already exists'):kit.require_new_output(output)
        assert existing.read_text()=='keep'
        existing.unlink()
    kit.require_new_output(output)


@pytest.mark.parametrize('build',['../6','0','5;echo bad','5/6','5\n6','10000'])
def test_unsafe_or_invalid_build_cannot_choose_output_path(tmp_path,build):
    with pytest.raises(ValueError,match='numeric'):kit.output_for(build,'1.60',tmp_path)


def test_next_build_uses_a_distinct_desktop_output(tmp_path):
    five=kit.output_for('5','1.60',tmp_path);five.parent.mkdir();five.write_text('keep old upload')
    six=kit.output_for('6','1.60',tmp_path)
    kit.require_new_output(six)
    assert six.parent==five.parent and six!=five
    assert five.read_text()=='keep old upload'
