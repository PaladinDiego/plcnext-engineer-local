"""Synthetic fixtures only. These are not PLCnext Engineer projects for compilation."""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "plugin/scripts/plcnext.py"
spec = importlib.util.spec_from_file_location("plcnext", SCRIPT)
plcnext = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plcnext)
SHEET = "PROJECT/Logical%20Elements/Main.pou/Code.nold"
VARS = SHEET.rsplit("/", 1)[0] + "/Variables.var"
TASK = "PROJECT/Hardware/Test/EsmConfiguration.esmc"


def make_fixture(path):
    # Minimal independently authored XML exercising the supported structure.
    ladder = """<project><LD>
      <leftPowerRail localId="1" executionOrderId="1">
        <position x="0" y="10"/><connectionPointOut formalParameter="5"/>
        <addData><data><objectInformation networkId="1"/></data></addData>
      </leftPowerRail>
      <contact localId="2" executionOrderId="2"><position x="10" y="10"/>
        <connectionPointIn><connection refLocalId="1" formalParameter="5"/></connectionPointIn>
        <variable>Start</variable><addData><data><objectInformation networkId="1"/></data></addData>
      </contact>
      <coil localId="3" executionOrderId="3"><position x="30" y="10"/>
        <connectionPointIn><connection refLocalId="2"/></connectionPointIn>
        <variable>Run</variable><addData><data><objectInformation networkId="1"/></data></addData>
      </coil>
      <rightPowerRail localId="4" executionOrderId="4"><position x="50" y="10"/>
        <connectionPointIn><connection refLocalId="3"/></connectionPointIn>
        <addData><data><objectInformation networkId="1"/></data></addData>
      </rightPowerRail>
    </LD></project>"""
    with zipfile.ZipFile(path, "x") as z:
        z.writestr("_properties/Extended.xml", "<Type>Project</Type>")
        z.writestr(SHEET, ladder)
        z.writestr(VARS, "VAR\nStart : BOOL;\nRun : BOOL;\nEND_VAR")
        z.writestr(TASK, '<EsmConfiguration><Tasks><Task name="Cycle" taskType="CyclicTask" intervalTime="100000000" watchdogTime="200000000"/></Tasks></EsmConfiguration>')


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.src = Path(self.temp.name) / "source.pcwex"
        self.dst = Path(self.temp.name) / "copy.pcwex"
        make_fixture(self.src)

    def test_edit_copy_and_refuse_overwrite(self):
        original = self.src.read_bytes()
        ops = [
            {"action": "declare_bool", "sheet": SHEET, "name": "Aux"},
            {"action": "set_node", "sheet": SHEET, "id": "2", "variable": "Start", "negated": True},
            {"action": "add_rung", "sheet": SHEET, "contact": "Start", "coil": "Aux"},
            {"action": "set_task_interval", "name": "Cycle", "milliseconds": 80},
        ]
        plcnext.edit(self.src, self.dst, ops)
        result = plcnext.inspect(self.dst)
        nodes = result["sheets"][0]["nodes"]
        self.assertEqual(len(nodes), 4)
        self.assertTrue(nodes[0]["negated"])
        self.assertEqual(nodes[-1]["variable"], "Aux")
        self.assertEqual(result["tasks"][0]["interval_ns"], "80000000")
        self.assertEqual(original, self.src.read_bytes())
        with self.assertRaises(FileExistsError):
            plcnext.edit(self.src, self.dst, ops)

    def test_watchdog_and_invalid_variable(self):
        with self.assertRaises(ValueError):
            plcnext.edit(self.src, self.dst, [{"action": "set_task_interval", "name": "Cycle", "milliseconds": 200}])
        with self.assertRaises(ValueError):
            plcnext.edit(self.src, self.dst, [{"action": "add_rung", "sheet": SHEET, "contact": "Start", "coil": "Missing"}])
        self.assertFalse(self.dst.exists())

    def test_mcp_stdio(self):
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "inspect_project", "arguments": {"project": str(self.src)}}},
        ]
        p = subprocess.run([sys.executable, str(SCRIPT), "serve"], input="".join(json.dumps(r) + "\n" for r in requests), text=True, capture_output=True, check=True)
        replies = [json.loads(line) for line in p.stdout.splitlines()]
        self.assertEqual(len(replies), 3)
        self.assertIn("inspect_project", [t["name"] for t in replies[1]["result"]["tools"]])
        result = json.loads(replies[2]["result"]["content"][0]["text"])
        self.assertEqual(result["sheets"][0]["sheet"], SHEET)


if __name__ == "__main__":
    unittest.main()
