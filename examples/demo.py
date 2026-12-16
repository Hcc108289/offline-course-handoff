"""Run the complete fictional course handoff locally through the real CLI.

From this source checkout: python -B examples/demo.py NEW_DIR
Worker labels and interrupted acknowledgement are simulated. All database
transitions, verification, and the two authorized sandbox file writes are real.
"""
from __future__ import annotations

from argparse import ArgumentParser
from hashlib import sha256
from html import escape
from pathlib import Path
import json
import os
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
FIX=Path(__file__).resolve().parent/"fixtures"
BUDGET=12
SLOTS=2
BASE=FIX/"planning.json"
REVISED=FIX/"student-edition.json"


def check(ok,message):
    if not ok:
        raise ValueError(message)


def hx(data):
    return sha256(data).hexdigest()


def write(p,b):
    with p.open("xb") as f:
        f.write(b)


def json_doc(p,d):
    write(p,(json.dumps(d,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode("utf-8"))


def cli(*args,code=0):
    env=dict(os.environ,PYTHONUTF8="1",PYTHONNOUSERSITE="1")
    env.pop("PYTHONPATH",None)
    proc=subprocess.run([sys.executable,"-B","-m","prometheus_course",*map(str,args)],
                        cwd=ROOT,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=25)
    check(proc.returncode==code,"exit did not reproduce: "+args[0])
    if code:
        check(not proc.stdout and bool(proc.stderr),"a blocked operation did not explicitly fail")
        return None
    check(not proc.stderr,"unexpected local diagnostic: "+args[0])
    return json.loads(proc.stdout)


def task(s,name):
    matches=[v for v in s["tasks"] if v["id"]==name]
    check(len(matches)==1,"task status missing: "+name)
    return matches[0]


def observe(root):
    ws=root/"workspace"
    old_goal=BASE.read_bytes()
    new_goal=REVISED.read_bytes()
    old=json.loads(old_goal)
    revised=json.loads(new_goal)
    check(old["roster"]==revised["roster"] and len(old["lessons"])==3 and len(revised["lessons"])==2,
          "goal fixtures changed")
    initial=cli("init",BASE,ws,"--budget",BUDGET,"--workers",SLOTS)
    check(initial["revision"]==1 and initial["workers"]==SLOTS and initial["budget_remaining"]==BUDGET
          and task(initial,"roster")["status"]==task(initial,"inventory")["status"]=="READY"
          and task(initial,"report")["status"]=="WAITING" and initial["export"]=="WAITING",
          "initial dependency or budget state incorrect")
    notes={"initial":initial}
    def call(*args,code=0):
        return cli(args[0],ws,*args[1:],code=code)
    def get():
        return call("status")
    def snap(label):
        status=get()
        notes[label]=status
        return status
    def work(w,t):
        ticket=call("claim",w,t)["token"]
        done=call("finish",w,t,ticket)
        check(task(done,t)["status"]=="ACCEPTED","the task did not produce a verified output: "+t)
        return done

    call("claim","ash","report",code=2)
    roster=call("claim","ash","roster")["token"]
    lost=call("claim","elm","inventory")["token"]
    # Mark the fictional worker offline explicitly rather than claiming a wall-clock timeout.
    offline=call("offline","elm")
    check(task(offline,"inventory")["status"]=="READY" and offline["budget_remaining"]==10,
          "released work must remain charged")
    call("pause")
    paused=snap("paused")
    check(paused["paused"] is True and task(paused,"roster")["worker"]=="ash","pause hid an active lease")
    call("claim","birch","inventory",code=2)
    call("finish","ash","roster",roster)
    call("resume")
    takeover=call("claim","birch","inventory")["token"]
    call("finish","elm","inventory",lost,code=2)
    handed=snap("handoff")
    check(takeover!=lost and task(handed,"inventory")["worker"]=="birch" and not handed["paused"]
          and handed["budget_remaining"]==9,"stale worker changed the current lease")
    call("finish","birch","inventory",takeover)
    work("ash","report")
    work("ash","review")
    accepted=snap("old_review")
    roster_digest=task(accepted,"roster")["digest"]
    check(accepted["budget_remaining"]==7 and accepted["export"]=="WAITING"
          and task(accepted,"review")["status"]=="ACCEPTED","old review did not wait for explicit approval")
    call("export",code=2)
    have_old=ws/"export-v1/course-package.json"
    check(not have_old.exists(),"export occurred before approval")
    call("approve")
    interrupted=call("export","--interrupt","after")
    check(interrupted=={"status":"UNKNOWN","effect":"POSSIBLY_WRITTEN","revision":1},
          "lost acknowledgement did not enter UNKNOWN")
    uncertain=snap("unknown")
    before=have_old.read_bytes()
    check(uncertain["export"]=="UNKNOWN" and uncertain["budget_remaining"]==accepted["budget_remaining"]
          and hx(before)==task(uncertain,"export")["digest"]
          and json.loads(before)=={**old,"schema":"prometheus.course-package.v1"},
          "unknown reference bytes are unexpected")
    call("export",code=2)
    call("revise",REVISED,code=2)
    check(have_old.read_bytes()==before and get()==uncertain,
          "an unresolved effect or revision was accidentally changed")
    checked=call("reconcile")
    check(checked["detail"]=={"observed":"MATCH"} and checked["export"]=="COMPLETED",
          "reconciliation did not verify the existing file")
    snap("old_confirmed")
    change=call("revise",REVISED)
    second=snap("revised")
    check(change["detail"]=={"reused":["roster"]} and second["revision"]==2
          and task(second,"roster")["reused"] and task(second,"roster")["digest"]==roster_digest
          and task(second,"inventory")["status"]=="READY"
          and task(second,"report")["status"]==task(second,"review")["status"]=="WAITING"
          and second["budget_remaining"]==uncertain["budget_remaining"],
          "new goal reused stale output or charged unchanged accepted work")
    work("birch","inventory")
    work("ash","report")
    work("ash","review")
    hold=snap("approval_needed")
    check(hold["export"]=="WAITING" and task(hold,"review")["status"]=="ACCEPTED",
          "old approval leaked into the new goal")
    call("export",code=2)
    out=ws/"export-v2/course-package.json"
    check(not out.exists(),"new revision was written without fresh approval")
    call("approve")
    complete=call("export")
    current=snap("final")
    final=out.read_bytes()
    check(complete["status"]==current["export"]=="COMPLETED"
          and complete["digest"]==hx(final)==task(current,"export")["digest"]
          and have_old.read_bytes()==before,
          "one of the approved version files was lost or changed")
    check(json.loads(final)=={**revised,"schema":"prometheus.course-package.v1"}
          and "teacher-key" not in [r["id"] for r in json.loads(final)["lessons"]],
          "student output mixed old requirements")
    audit=call("verify")
    check(audit["verified"] is True and audit["revisions"]==2 and audit["effect"]=="COMPLETED"
          and task(current,"export")["cost"]==0
          and current["budget_remaining"]==hold["budget_remaining"]==4 and current["attempts"]==8
          and BASE.read_bytes()==old_goal and REVISED.read_bytes()==new_goal,
          "integrity or charging not reproduced")
    # Status has no active ticket or secret. The authoritative event chain lives
    # in SQLite; these named checkpoints are a local teaching projection.
    json_doc(root/"checkpoints.json",notes)
    json_doc(root/"final-status.json",current)
    json_doc(root/"verification.json",audit)
    return {"final_status":current,"audit":audit,"roster_digest":roster_digest,
            "old_package_sha256":hx(before),"student_package_sha256":hx(final),
            "student_lessons":json.loads(final)["lessons"],"budget":BUDGET,
            "failed_worker":"elm","takeover_worker":"birch","reused":["roster"],
            "confirmed_without_retry":True,"synthetic_workers_and_fault":True}


CSS="""
:root{--ink:#173436;--muted:#496362;--line:#cdd9d2;--mint:#e8f2ea;--green:#135344;--warm:#fbefe1;--amber:#855025;color-scheme:light}
*{box-sizing:border-box}
body{margin:0;background:#eef1eb;color:var(--ink);font:16px/1.65 "Segoe UI","PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif;overflow-wrap:anywhere}
main{max-width:1000px;margin:1.6rem auto;background:#fffefa;padding:1.4rem clamp(1rem,5vw,3.5rem);border-top:5px solid var(--ink)}
header,footer{display:flex;justify-content:space-between;gap:.3rem 1rem;align-items:baseline;flex-wrap:wrap}
header{border-bottom:1px solid var(--line);padding-bottom:.65rem}
header b{font:700 1.15rem Georgia,serif}
header span,footer,small,.tag{font-size:.85rem;color:var(--muted)}
h1,h2,p,ul,ol{margin:0}
h1{font:700 clamp(1.65rem,4.3vw,2.5rem)/1.35 "Songti SC","Noto Serif CJK SC","STSong",serif;margin:1.35rem 0 .35rem}
h2{font-size:1.1rem}
.hero{margin:.95rem 0 1.2rem;padding:.8rem 1rem;background:var(--mint);border-left:4px solid var(--green)}
.hero h2,.ok{color:var(--green)}
.hero p{margin:.22rem 0}
a,summary{color:var(--green)}
a{text-underline-offset:.2em;text-decoration-thickness:1px}
summary:focus-visible,a:focus-visible{outline:2px solid var(--green);outline-offset:3px}
.events{margin:1rem 0}
.events ol{list-style:none;padding-left:0;margin-top:.35rem}
.events li{display:grid;grid-template-columns:minmax(0,.62fr) minmax(0,1.5fr);gap:.35rem 1rem;border-top:1px solid var(--line);padding:.52rem 0}
.events li:last-child{border-bottom:1px solid var(--line)}
.events p{font-size:.92rem}
.hold{color:var(--amber)}
.table{margin:.95rem 0}
table{width:100%;table-layout:fixed;border-collapse:collapse}
caption{text-align:left;font-size:.85rem;color:var(--muted);padding:.3rem 0}
td,th{font-size:.91rem;text-align:left;border-bottom:1px solid var(--line);vertical-align:top;padding:.34rem .35rem}
td:first-child,th:first-child{padding-left:0;width:26%}
small{display:block}
details{border-block:1px solid var(--line);margin-top:1rem}
summary{padding:.65rem .08rem;cursor:pointer;font-weight:650}
details div{padding:0 .15rem 1rem}
code{font-size:.86em}
footer{margin-top:.75rem}
@media(max-width:615px){main{margin:0;padding-top:.9rem}body{font-size:15px}h1{margin-top:.95rem}.events li{grid-template-columns:1fr;gap:.15rem}.hero{padding:.65rem .72rem}td,th{padding-inline:.16rem;font-size:.84rem}}
@media print{@page{size:A4;margin:12mm}body{background:#fff;font-size:10pt}main{margin:0;padding:.4rem 0}section,table{break-inside:avoid}.hero{print-color-adjust:exact;-webkit-print-color-adjust:exact}}
"""


def page(d):
    dstatus=d["final_status"]
    rows=[]
    labels={"roster":"名册","inventory":"课程与练习目录","report":"汇总","review":"复核","export":"学生版交付"}
    for row in dstatus["tasks"]:
        kind="沿用旧版" if row["reused"] else "新版已独立导出" if row["id"]=="export" else "新版已验收"
        sha=row["digest"] or ""
        rows.append(f'<tr><th scope="row">{labels[row["id"]]}</th>'
                    f'<td><strong class="ok">{kind}</strong></td><td><code>{escape(sha[:12])}</code></td></tr>')
    return f"""<!doctype html><html lang="zh-Hans"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none';form-action 'none'">
<title>Prometheus · 可恢复的课程交付</title><style>{CSS}</style></head><body><main>
<header><b>Project Prometheus</b><span>离线课程工作流 · 合成演练</span></header>
<h1>保住验收成果，按新目标交付</h1>
<p>整理虚构的《回声实验室》课程包。工位掉线、旧文件回执不明、目标又改了。下面的结果来自实际本地命令，不是进度动画。</p>
<section class="hero"><h2>学生版已复核，在本地另存</h2>
<p>只含名册、导学和练习目录，不含教师答案。旧文件保存，名册未重做。</p>
<p><a href="workspace/export-v2/course-package.json">打开学生版交付件</a> · <a href="final-status.json">查看最终任务状态</a></p></section>
<section class="events"><h2>每次停住，下一步是什么</h2><ol>
<li><b>目录工位掉线</b><p>先声明离线，已领的单位不退。恢复后由 {escape(d["takeover_worker"])} 接手；{escape(d["failed_worker"])} 的迟到提交被拒。暂停时可完成已领名册，但不能领新任务。</p></li>
<li><b class="hold">旧版回执未知</b><p>文件已写入，但回执中断。重发和试图切换目标均被拦住；以原指纹核对已存在文件后才确认旧版完成，没有重发。</p></li>
<li><b>目标明确改成学生版</b><p>演练中明确提出“答案不随包，名册规则不变”。保留已验收的名册；新目录、汇总和复核重新生成。</p></li>
<li><b>新版仍要单独批准</b><p>完成复核也不能直接写出文件。演练中的新版批准绑定本次复核；之后写到与旧版不同的目录。</p></li>
</ol></section>
<section class="table"><h2>交付了什么</h2>
<table><caption>当前目标第 {dstatus["revision"]} 版，剩余 {dstatus["budget_remaining"]} / {d["budget"]} 个演练单位。此时没有工位在执行任务。</caption>
<thead><tr><th scope="col">产物</th><th scope="col">状态</th><th scope="col">SHA-256 前 12 位</th></tr></thead>
<tbody>{"".join(rows)}</tbody></table></section>
<details><summary>核验两版文件、预算和事件记录</summary><div>
<p>核验命令确认 {d["audit"]["revisions"]} 个版本与 {d["audit"]["events"]} 条事件的完整性；这是本地一致性检查，不是外部签名。已记账 {dstatus["attempts"]} 个单位，包括掉线的那次领取。两份各自批准的导出不扣该预算。单位不是时间、模型额度或实际费用。</p>
<p><a href="checkpoints.json">各断点状态</a> · <a href="verification.json">核验结果</a> · <a href="workspace/export-v1/course-package.json">历史旧版（不要给学生）</a>。</p>
<p>演练批准没有现实效力。控制命令不会上传或调用模型。真实说明与其他材料见交付包文档。</p>
</div></details>
<footer><span>记录的是合成工位与故障，不是真人、外部代理或网络。</span><span>仅虚构输入 · 没有公开发布</span></footer>
</main></body></html>"""


def main():
    ap=ArgumentParser(description=__doc__)
    ap.add_argument("directory",type=Path,help="new local directory")
    a=ap.parse_args()
    try:
        check((ROOT/"prometheus_course"/"__main__.py").is_file(),"run from the matching source checkout")
        check(not a.directory.is_symlink(),"use a new ordinary output directory")
        root=a.directory.resolve()
        root.mkdir(mode=0o700)
        d=observe(root)
        json_doc(root/"demo-summary.json",d)
        file=root/"00-start.html"
        write(file,page(d).encode("utf-8"))
        print("Demo complete. Open 00-start.html in the new directory.")
        print(json.dumps({"html":hx(file.read_bytes()),"student":d["student_package_sha256"],
                          "verification":hx((root/"verification.json").read_bytes())},sort_keys=True))
    except (OSError,ValueError,KeyError,ArithmeticError,subprocess.TimeoutExpired) as e:
        msg=str(e) if type(e) is ValueError else type(e).__name__
        ap.exit(2,"Demo stopped without replacing prior output: "+msg+"\n")


if __name__=="__main__":
    main()
