import importlib.util
from pathlib import Path

spec=importlib.util.spec_from_file_location("api_audit",Path(__file__).resolve().parents[1]/"scripts/audit_macos_apis.py")
audit=importlib.util.module_from_spec(spec);spec.loader.exec_module(audit)


def test_exact_symbols_distinguish_bindings_from_local_exports():
    lines="""                 (undefined) external _dgemm (from Accelerate)
000000001000abcd (__TEXT,__text) non-external _dcabs1_
                 (undefined) external _scipy_dgemm_
                 (undefined) external _dgemm_
                 (undefined) external _NSWindowDidOrderOnScreenNotification (from AppKit)
"""
    found=audit.matches(lines)
    assert [r["symbol"] for r in found]==["_dgemm","_dcabs1_","_NSWindowDidOrderOnScreenNotification"]
    assert [r["undefined"] for r in found]==[True,False,True]


def test_apple_versioned_symbols_are_checked_without_confusing_vendor_names():
    rows=audit.matches("(undefined) external _dgemm$NEWLAPACK (from Accelerate)\n(undefined) external _scipy_dgemm_\n")
    assert len(rows)==1 and rows[0]["symbol"]=="_dgemm" and rows[0]["undefined"]
