import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest


class AuditTest(unittest.TestCase):
    def test_offline_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "zotero.sqlite"
            db = sqlite3.connect(path)
            db.executescript("""
                CREATE TABLE items(itemID INTEGER,libraryID INTEGER,key TEXT);
                CREATE TABLE itemAttachments(itemID INTEGER,parentItemID INTEGER,linkMode INTEGER,path TEXT);
                CREATE TABLE deletedItems(itemID INTEGER);
                INSERT INTO items VALUES(1,1,'OK'),(2,1,'LOST'),(3,1,'TRASH'),(4,1,'STORED'),(5,1,'PARENT');
                INSERT INTO itemAttachments VALUES(1,NULL,2,'attachments:paper.pdf'),
                    (2,NULL,2,'attachments:gone.pdf'),(3,5,2,'attachments:old.pdf'),(4,NULL,0,'storage:x.pdf');
                INSERT INTO deletedItems VALUES(5);
            """)
            db.close()
            (root / "paper.pdf").touch()
            original = path.read_bytes()
            cmd = [sys.executable, str(Path(__file__).with_name("audit.py")), str(path)]
            without_base = subprocess.run(cmd, capture_output=True)
            self.assertEqual({i["issue"] for i in json.loads(without_base.stdout)["issues"]}, {"base-required"})
            result = subprocess.run(cmd + ["--base", directory], capture_output=True)
            self.assertEqual(result.returncode, 1)
            report = json.loads(result.stdout)
            self.assertEqual(report["present"], 1)
            self.assertEqual([(i["key"], i["issue"]) for i in report["issues"]], [("LOST", "missing")])
            self.assertEqual(path.read_bytes(), original)
