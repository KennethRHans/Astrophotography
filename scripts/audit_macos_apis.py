"""Inspect actual Mach-O symbols and bindings cited by App Review (read-only)."""
import argparse
import json
from pathlib import Path
import re
import subprocess

FLAGGED = frozenset("""
_caxpy _ccopy _cgemm _cgemv _cswap _ctrsm _ctrsv
_dasum _daxpy _dcopy _dgemm _dgemv _dnrm2 _dswap _dtrsm _dtrsv
_dzasum _dznrm2 _icamax _idamax _isamax _izamax
_sasum _saxpy _scasum _scnrm2 _scopy _sgemm _sgemv _snrm2 _sswap _strsm _strsv
_zaxpy _zcopy _zgemm _zgemv _zswap _ztrsm _ztrsv
_dcabs1_ _lsame_ _xerbla_array__ _NSWindowDidOrderOnScreenNotification
""".split())
MAGIC = {bytes.fromhex(s) for s in (
    "feedface","cefaedfe","feedfacf","cffaedfe","cafebabe","bebafeca","cafebabf","bfbafeca")}


def matches(text):
    result=[]
    for line in text.splitlines():
        for symbol in FLAGGED.intersection(line.split()):
            result.append(dict(symbol=symbol,undefined="(undefined)" in line,line=line.strip()))
    return result


def audit(root):
    files=[]
    count=0
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.is_file():continue
        with path.open("rb") as stream:
            if stream.read(4) not in MAGIC:continue
        count+=1
        symbols=subprocess.check_output(["nm","-m",str(path)],stderr=subprocess.PIPE,text=True)
        linked=subprocess.check_output(["otool","-L",str(path)],text=True)
        found=matches(symbols)
        if found or "openblas" in path.name.lower() or "tk8" in path.name.lower():
            files.append(dict(path=str(path.relative_to(root)),matches=found,libraries=linked.splitlines()[1:]))
    return dict(root=str(root),mach_o_count=count,flagged_symbol_references=sum(len(f["matches"]) for f in files),files=files)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    result=audit(args.root)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k!="files"},indent=2))
    for item in result["files"]:
        if item["matches"]:
            print(item["path"],len(item["matches"]),"flagged symbol(s)")


if __name__=="__main__":main()
