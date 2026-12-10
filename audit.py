"""Audit linked files recorded in an offline Zotero database."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path, PureWindowsPath
import sqlite3
import stat


QUERY = """
SELECT i.libraryID, i.key, parent.key, a.path
FROM itemAttachments a JOIN items i USING (itemID)
LEFT JOIN items parent ON parent.itemID = a.parentItemID
WHERE a.linkMode = 2 AND NOT EXISTS (
    SELECT 1 FROM deletedItems d WHERE d.itemID IN (a.itemID, a.parentItemID)
)
ORDER BY i.libraryID, i.key
"""


def status(raw, base):
    if not raw:
        return "invalid-path"
    if raw.startswith("attachments:"):
        relative = raw.removeprefix("attachments:").replace("\\", "/")
        if not relative or PureWindowsPath(relative).anchor or ".." in Path(relative).parts:
            return "invalid-path"
        if base is None:
            return "base-required"
        path = base / relative
    else:
        if raw.startswith(("//", "\\\\")):
            return "network-path"
        if os.name == "nt" and raw.startswith("/") or os.name != "nt" and PureWindowsPath(raw).drive:
            return "other-platform"
        path = Path(raw)
        if not path.is_absolute():
            return "invalid-path"
    try:
        return "present" if stat.S_ISREG(path.stat().st_mode) else "not-a-file"
    except (FileNotFoundError, NotADirectoryError):
        return "missing"
    except OSError:
        return "unreadable"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("--base", type=Path, help="Linked Attachment Base Directory")
    args = parser.parse_args()
    present, issues = 0, []
    try:
        if args.base and not args.base.is_dir():
            raise ValueError("Base directory does not exist.")
        uri = args.database.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            for library, key, parent, raw in db.execute(QUERY):
                result = status(raw, args.base)
                if result == "present":
                    present += 1
                else:
                    issues.append(dict(library=library, key=key, parent=parent, path=raw, issue=result))
    except (sqlite3.Error, OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")
    print(json.dumps({"present": present, "issues": issues}, indent=2))
    return int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())
