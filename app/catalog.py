"""Non-destructive local projects. Only the catalogue is changed by remove/trash operations."""
from contextlib import closing
from pathlib import Path
import json
import os
import sqlite3
import time
import uuid

def timestamp():
    return int(time.time() * 1000)


def dump(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def status(row):
    try:
        info = Path(row["path"]).stat()
        return "" if str(info.st_mtime_ns) == row["modified"] else "changed"
    except OSError:
        return "missing"


class Catalog:
    def __init__(self, profile):
        self.profile = Path(profile)
        self.profile.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.profile / "projects.sqlite", timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            PRAGMA foreign_keys = ON;
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, created INTEGER, updated INTEGER,
                opened INTEGER, active TEXT, removed INTEGER DEFAULT 0, demo INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS photos (
                project TEXT REFERENCES projects(id) ON DELETE CASCADE, id TEXT,
                position INTEGER, thumb TEXT, data TEXT NOT NULL, edited INTEGER,
                PRIMARY KEY(project,id));
            CREATE INDEX IF NOT EXISTS photo_order ON photos(project,position);
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY, created INTEGER, name TEXT, folder TEXT, payload TEXT);
            CREATE TABLE IF NOT EXISTS prefs (name TEXT PRIMARY KEY, value TEXT);
        """)

    def close(self):
        self.db.close()

    def projects(self):
        result = []
        for row in self.db.execute("""
            SELECT p.*, COUNT(f.id) AS count, COALESCE(SUM(f.edited),0) AS adjusted
            FROM projects p LEFT JOIN photos f ON f.project=p.id GROUP BY p.id
            ORDER BY p.opened DESC, p.created DESC
        """):
            covers = self.db.execute("SELECT thumb FROM photos WHERE project=? AND thumb IS NOT NULL ORDER BY position LIMIT 3", (row["id"],))
            result.append(dict(row, covers=[c[0] for c in covers]))
        return result

    def create(self, name, demo=False, rows=()):
        now = timestamp()
        uid = uuid.uuid4().hex
        name = name.strip()[:40]
        if not name:
            raise ValueError("请输入项目名称")
        with self.db:
            self.db.execute("INSERT INTO projects(id,name,created,updated,opened,demo) VALUES (?,?,?,?,?,?)",
                            (uid, name, now, now, now, int(demo)))
            if rows:
                self._save(uid, rows, [], rows[0]["id"])
        return uid

    def change(self, ids, action, name=None):
        for_project = {
            "trash": "UPDATE projects SET removed=? WHERE id=? AND removed=0",
            "restore": "UPDATE projects SET removed=0, opened=? WHERE id=?",
            "purge": "DELETE FROM projects WHERE id=? AND removed>0",
            "rename": "UPDATE projects SET name=?, updated=? WHERE id=?",
        }
        if action not in for_project:
            raise ValueError("不支持的项目操作")
        args = (timestamp(),)
        if action == "purge":
            args = ()
        if action == "rename":
            if not name or not name.strip():
                raise ValueError("请输入项目名称")
            args = (name.strip()[:40], timestamp())
        with self.db:
            self.db.executemany(for_project[action], ((*args, uid) for uid in ids))
        return self.projects()

    def load(self, uid):
        info = self.db.execute("SELECT * FROM projects WHERE id=? AND removed=0", (uid,)).fetchone()
        if not info:
            raise ValueError("项目已移除，请刷新列表")
        items = []
        for row in self.db.execute("SELECT data,thumb FROM photos WHERE project=? ORDER BY position", (uid,)):
            item = json.loads(row["data"])
            items.append(dict(item, thumb=row["thumb"], offline=status(item)))
        active = info["active"]
        if items and not any(p["id"] == active for p in items):
            active = items[0]["id"]
        with self.db:
            self.db.execute("UPDATE projects SET opened=? WHERE id=?", (timestamp(),uid))
        return {"id":uid,"name":info["name"],"demo":bool(info["demo"]),
                "items":items,"active":active,"ids":[active] if active else []}

    def _save(self, uid, changes, removed, active):
        self.db.executemany("DELETE FROM photos WHERE project=? AND id=?", ((uid, i) for i in removed))
        values = []
        for row in changes:
            data = {k:v for k,v in row.items() if k not in ("thumb", "offline", "proof")}
            values.append((uid, row["id"], row["position"], row.get("thumb"), dump(data), int(bool(row.get("edited")))))
        self.db.executemany("""
            INSERT INTO photos(project,id,position,thumb,data,edited) VALUES (?,?,?,?,?,?)
            ON CONFLICT(project,id) DO UPDATE SET position=excluded.position,
              thumb=COALESCE(excluded.thumb,photos.thumb),data=excluded.data,edited=excluded.edited
        """,values)
        if changes or removed:
            self.db.execute("UPDATE projects SET active=?,updated=? WHERE id=?", (active,timestamp(),uid))
        else:
            self.db.execute("UPDATE projects SET active=? WHERE id=?", (active,uid))

    def save(self, uid, changes, removed, active):
        with self.db:
            self._save(uid, changes, removed, active)
        return True

    def initialize(self, demo, previous, defaults, thumbnail):
        if self.db.execute("SELECT 1 FROM prefs WHERE name='init'").fetchone():
            return
        def rows(inputs, is_demo):
            results = []
            for i, src in enumerate(inputs):
                path = Path(src["path"])
                try:
                    picture = thumbnail(path)
                except (ValueError, OSError):
                    if is_demo:
                        continue
                    picture = {"path":str(path), "name":path.name,"modified":src.get("modified",""),
                               "width":0,"height":0,"thumb":None}
                if not is_demo and src.get("modified"):
                    picture["modified"] = src["modified"]
                p = defaults if is_demo else src.get("params", {})
                results.append(dict(picture,id=uuid.uuid4().hex,position=i,params=p,edited=bool(p)))
            return results
        if not self.db.execute("SELECT 1 FROM projects WHERE demo=1").fetchone():
            samples = rows([{"path":str(path)} for path in demo], True)
            if samples:
                self.create("示例照片", True, samples)
        if previous and previous.get("items") and not self.db.execute("SELECT 1 FROM projects WHERE demo=0").fetchone():
            original = rows(previous["items"],False)
            if original:
                uid = self.create("上次编辑",False,original)
                active = next((v["id"] for v in original if v["path"] == previous.get("active")), original[0]["id"])
                self.save(uid, [], [], active)
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO prefs VALUES('init','1')")

    def record_task(self, name, folder, payload):
        with self.db:
            self.db.execute("INSERT INTO tasks(created,name,folder,payload) VALUES(?,?,?,?)",
                            (timestamp(), name, folder, dump(payload)))
        return True

    def tasks(self):
        return [dict(r, payload=json.loads(r["payload"])) for r in
                self.db.execute("SELECT * FROM tasks ORDER BY id DESC LIMIT 100")]

    def handle(self, msg):
        op = msg["op"]
        uid = msg.get("project")
        if op == "projects":
            return self.projects()
        if op == "createProject":
            return self.create(msg["name"], False, msg.get("rows", ()))
        if op == "changeProjects":
            return self.change(msg["ids"],msg["action"],msg.get("name"))
        if op == "loadProject":
            return self.load(uid)
        if op == "saveProject":
            return self.save(uid,msg["changes"],msg["removed"],msg.get("active"))
        if op == "recordTask":
            return self.record_task(msg["name"],msg["folder"],msg["payload"])
        if op == "tasks":
            return self.tasks()
        raise ValueError("未知项目操作")

