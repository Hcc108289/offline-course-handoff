"""Installed-path test with fictional course inputs, no external calls."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]


class LocalInstallTest(unittest.TestCase):
    def cli(self, *args, rc=0):
        r = subprocess.run([sys.executable, "-B", *map(str, args)], cwd=ROOT,
                           capture_output=True, timeout=30, check=False)
        self.assertEqual(r.returncode, rc, r.stderr.decode(errors="replace"))
        return r.stdout

    def test_exact_install_and_zero_balance_export(self):
        setup = ROOT / "tools/portable.py"
        with TemporaryDirectory(prefix="course 工程验收 ") as d:
            d = Path(d)
            first, second, installed = d/"a.pyz", d/"b.pyz", d/"installed"
            fingerprint = self.cli(setup, "build", ROOT, first).decode().strip()
            self.assertEqual(fingerprint, self.cli(setup, "build", ROOT, second).decode().strip())
            self.assertEqual(first.read_bytes(), second.read_bytes())
            self.cli(setup, "install", first, "0"*64, installed, rc=2)
            self.assertFalse(installed.exists())
            self.cli(setup, "install", first, fingerprint, installed)
            binary = installed / "Prometheus.pyz"
            self.assertEqual(hashlib.sha256(binary.read_bytes()).hexdigest(), fingerprint)
            self.cli(setup, "install", first, fingerprint, installed, rc=2)
            data = {"schema":"prometheus.course-input.v1",
                    "roster":[{"id":"0007","name":"Fictional"}],
                    "lessons":[{"id":"L01","title":"Public example"}]}
            path, ws = d/"input.json", d/"workspace"
            raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
            path.write_bytes(raw)
            self.cli(binary, "init", path, ws, "--budget", "4")
            for task in ("roster", "inventory", "report", "review"):
                rec = json.loads(self.cli(binary, "claim", ws, "local-doc-test", task))
                self.cli(binary, "finish", ws, "local-doc-test", task, rec["token"])
            status = json.loads(self.cli(binary, "status", ws))
            self.assertEqual(status["budget_remaining"], 0)
            self.assertEqual(next(t for t in status["tasks"] if t["id"] == "export")["cost"], 0)
            self.cli(binary, "approve", ws)
            export = json.loads(self.cli(binary, "export", ws))
            self.assertEqual(export["status"], "COMPLETED")
            saved = ws/"export-v1"/"course-package.json"
            package = json.loads(saved.read_bytes())
            self.assertEqual(package["roster"], data["roster"])
            self.assertEqual(package["lessons"], data["lessons"])
            self.assertEqual(hashlib.sha256(saved.read_bytes()).hexdigest(), export["digest"])
            self.cli(binary, "export", ws, rc=2)
            self.cli(binary, "verify", ws)
            self.assertEqual(path.read_bytes(), raw)


if __name__ == "__main__":
    unittest.main()
