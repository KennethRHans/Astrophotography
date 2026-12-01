"""Install audited OpenBLAS-backed wheels for the Apple Silicon app only."""
from pathlib import Path
import platform
import subprocess
import sys

NUMPY="2.5.5"
SCIPY="1.18.1"


def main():
    if sys.platform!="darwin" or platform.machine()!="arm64":
        raise SystemExit("This dependency configuration targets Apple Silicon macOS")
    root=Path(__file__).resolve().parents[1]
    destination=root/"work/macos-openblas-wheels"
    destination.mkdir(parents=True,exist_ok=True)
    run=lambda *args:subprocess.run([sys.executable,"-m","pip",*map(str,args)],check=True)
    run("download","--only-binary=:all:","--no-deps","--platform","macosx_12_0_arm64",
        "--implementation","cp","--python-version","3.12","--abi","cp312",
        "--dest",destination,"numpy=="+NUMPY,"scipy=="+SCIPY)
    wheels=[]
    for project,version in (("numpy",NUMPY),("scipy",SCIPY)):
        matches=list(destination.glob(project+"-"+version+"-cp312-cp312-*.whl"))
        if len(matches)!=1:raise SystemExit("Need one audited wheel for "+project)
        wheels.append(matches[0])
    run("install","--force-reinstall","--no-deps",*wheels)
    constraints=root/"work/macos-numerics.txt"
    constraints.write_text("numpy=="+NUMPY+"\nscipy=="+SCIPY+"\n")
    run("install","-r",root/"requirements.txt","-c",constraints,*sys.argv[1:])


if __name__=="__main__":main()
