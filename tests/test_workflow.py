"""Fictional author-side lifecycle tests through the CLI."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT=Path(__file__).resolve().parents[1]


class CourseTest(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory(prefix="course case ")
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.ws=self.root/"offline workspace"
        self.input=self.root/"input.json"
        self.new=self.root/"revised.json"
        self.data={"schema":"prometheus.course-input.v1",
                   "roster":[{"id":"0017","name":"杜鹃"}],
                   "lessons":[{"id":"03/04","title":"Waves"}]}
        self.goal={**self.data,"lessons":[{"id":"03/04","title":"Waves revised"}]}
        for path,data in ((self.input,self.data),(self.new,self.goal)):
            path.write_text(json.dumps(data,ensure_ascii=False),encoding="utf-8")

    def command(self,*args,rc=0):
        p=subprocess.run([sys.executable,"-B","-S","-m","prometheus_course",*map(str,args)],
                         cwd=ROOT,capture_output=True)
        self.assertEqual(p.returncode,rc,(p.stdout,p.stderr))
        return json.loads(p.stdout) if rc==0 else None

    def call(self,which,*args,**kw):
        return self.command(which,self.ws,*args,**kw)

    def work(self,t,w="worker"):
        token=self.call("claim",w,t)["token"]
        self.call("finish",w,t,token)
        return token

    def complete(self):
        s=self.call("status")
        for t in ("roster","inventory","report","review"):
            if next(r for r in s["tasks"] if r["id"]==t)["status"]!="ACCEPTED":
                self.work(t)

    def test_budget_concurrency_and_unknown_export(self):
        self.command("init",self.input,self.ws,"--budget",12,"--workers",2)
        self.call("claim","a","report",rc=2)
        self.call("export",rc=2)
        t=self.call("claim","a","roster")["token"]
        u=self.call("claim","b","inventory")["token"]
        self.call("claim","c","inventory",rc=2)
        self.call("offline","b")
        self.call("finish","b","inventory",u,rc=2)
        self.call("pause")
        self.call("claim","c","inventory",rc=2)
        self.call("finish","a","roster",t)
        self.call("resume")
        self.work("inventory","c")
        self.complete()
        self.call("approve")
        ambiguous=self.call("export","--interrupt","after")
        self.assertEqual(ambiguous["status"],"UNKNOWN")
        effect=self.ws/"export-v1"/"course-package.json"
        original=effect.read_bytes()
        self.call("export",rc=2)
        self.call("revise",self.new,rc=2)
        self.call("cancel-export",rc=2)
        self.assertEqual(self.call("reconcile")["export"],"COMPLETED")
        self.assertEqual(self.call("verify")["revisions"],1)
        self.assertEqual(hashlib.sha256(original).hexdigest(),
                         next(x["digest"] for x in self.call("status")["tasks"] if x["id"]=="export"))
        r=self.call("revise",self.new)
        self.assertEqual(r["detail"]["reused"],["roster"])
        self.assertEqual(r["budget_remaining"],7)
        self.call("finish","a","roster",t,rc=2)
        self.call("export",rc=2)
        self.complete()
        self.call("approve")
        self.call("export")
        self.assertEqual(effect.read_bytes(),original)
        after=(self.ws/"export-v2"/"course-package.json").read_bytes()
        self.assertEqual(json.loads(after),{**self.goal,"schema":"prometheus.course-package.v1"})
        self.assertTrue(self.call("verify")["verified"])
        effect.write_bytes(b"changed")
        self.call("verify",rc=2)

    def test_missing_effect_stays_unknown(self):
        self.command("init",self.input,self.ws,"--budget",4)
        self.complete()
        self.call("approve")
        self.call("export","--interrupt","before")
        self.assertEqual(self.call("reconcile")["detail"],{"observed":"MISSING"})
        self.call("export",rc=2)
        self.assertFalse((self.ws/"export-v1").exists())
        self.call("cancel-export")
        self.call("revise",self.new)
        self.call("claim","new","inventory",rc=2)
        self.assertEqual(self.call("status")["budget_remaining"],0)

    def test_exact_claim_budget_can_export(self):
        self.command("init",self.input,self.ws,"--budget",4)
        self.complete()
        self.assertEqual(self.call("status")["budget_remaining"],0)
        self.call("approve")
        result=self.call("export")
        self.assertEqual(result["status"],"COMPLETED")
        self.assertEqual(self.call("status")["attempts"],4)
        task_costs={t["id"]: t["cost"] for t in self.call("status")["tasks"]}
        self.assertEqual(task_costs,{"roster":1,"inventory":1,"report":1,"review":1,"export":0})
        self.assertEqual(self.call("status")["budget_remaining"],0)
        self.assertTrue(self.call("verify")["verified"])

    def test_conflict_does_not_overwrite(self):
        self.command("init",self.input,self.ws,"--budget",8)
        self.complete()
        self.call("approve")
        self.call("export","--interrupt","before")
        path=self.ws/"export-v1"
        path.mkdir()
        f=path/"course-package.json"
        f.write_bytes(b"foreign")
        self.assertEqual(self.call("reconcile")["detail"],{"observed":"CONFLICT"})
        self.call("cancel-export",rc=2)
        self.call("export",rc=2)
        self.assertEqual(f.read_bytes(),b"foreign")


if __name__=="__main__":
    unittest.main()
