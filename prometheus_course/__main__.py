"""Run only the built-in fictional course-material workflow."""
from argparse import ArgumentParser
from pathlib import Path
import sqlite3
import sys
from . import __version__
from .core import Blocked, canonical, init, operate, run_export


def main(argv=None):
    p=ArgumentParser(description=__doc__)
    p.add_argument("--version",action="version",version=__version__)
    sub=p.add_subparsers(dest="action",required=True)
    a=sub.add_parser("init")
    a.add_argument("source",type=Path)
    a.add_argument("workspace",type=Path)
    a.add_argument("--budget",type=int,required=True)
    a.add_argument("--workers",type=int,default=2)
    for name in ("status","verify","claim","finish","offline","pause","resume",
                 "revise","approve","cancel-export","export","reconcile"):
        a=sub.add_parser(name)
        a.add_argument("workspace",type=Path)
        if name in {"claim","finish","offline"}:
            a.add_argument("worker")
        if name in {"claim","finish"}:
            a.add_argument("task",choices=("roster","inventory","report","review"))
        if name=="finish":
            a.add_argument("token")
        if name=="revise":
            a.add_argument("source",type=Path)
        if name=="export":
            a.add_argument("--interrupt",choices=("before","after"))
    a=p.parse_args(argv)
    args=vars(a)
    action=args.pop("action")
    root=args.pop("workspace")
    try:
        if action=="init":
            result=init(root=root,**args)
        elif action=="export":
            result=run_export(root,**args)
        else:
            result=operate(root,action,**args)
    except Blocked as exc:
        print(str(exc),file=sys.stderr)
        return 2
    except (OSError, ValueError, sqlite3.Error, RecursionError):
        print("Local operation could not complete. Inspect state before retrying.",file=sys.stderr)
        return 2
    sys.stdout.buffer.write(canonical(result))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
