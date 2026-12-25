#!/usr/bin/env python3
"""Собирает и подписывает список библиотеки.

  LIST_KEY=<закрытый ключ PEM> python3 tools/make_index.py

Читает maps/index.json и apk/app.json, сверяет файлы, пересчитывает размеры и суммы,
увеличивает serial и пишет maps/index.json и maps/index.signed. Если ничего не изменилось, файлы не трогает.
"""
import base64, datetime, hashlib, json, os, pathlib, re, subprocess, sys, tempfile

root = pathlib.Path(__file__).resolve().parent.parent
index = root / "maps/index.json"
signed = root / "maps/index.signed"
old = json.loads(index.read_text("utf-8"))
today = datetime.date.today().isoformat()


def facts(path):
    data = path.read_bytes()
    return {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


known = {m["file"]: m for m in old["maps"]}
maps = []
for path in sorted((root / "maps").glob("*.gcm"), key=lambda p: p.name.lower()):
    text = path.read_text("utf-8-sig")
    entry = dict(known.get(path.name) or {
        "file": path.name, "name": path.stem, "version": 0, "date": today, "minApp": "0.8.9", "language": "ru",
        "group": "Другие", "params": len(re.findall(r"<Register[\s>]", text)), "writable": 0, "notes": ""})
    now = facts(path)
    if entry.get("sha256") != now["sha256"]:
        entry.update(now, version=entry["version"] + 1, date=today)
    maps.append(entry)
gone = set(known) - {m["file"] for m in maps}
if gone:
    print("Убраны из списка:", ", ".join(sorted(gone)))
order = list(known)
maps.sort(key=lambda m: order.index(m["file"]) if m["file"] in known else len(order))

release = root / "apk/app.json"
app = json.loads(release.read_text("utf-8")) if release.exists() else {}
if app:
    app.update(facts(root / "apk" / app["file"]))

firmware = []
for f in old.get("firmware", []):
    path = root / "firmware" / f["file"]
    if not path.is_file():
        sys.exit("Нет файла прошивки " + f["file"])
    firmware.append({**f, **facts(path)})

new = {"schema": 1, "serial": old.get("serial", 0), "updated": old["updated"], "app": app, "devices": old.get("devices", []), "firmware": firmware, "maps": maps}
same = {k: v for k, v in old.items() if k != "signed"} == new
if same and signed.exists() and signed.read_bytes().split(b"\n", 1)[1] == index.read_bytes():
    print("Список не изменился")
    sys.exit()
new.update(serial=new["serial"] + 1, updated=today)
body = (json.dumps(new, ensure_ascii=False, indent=1) + "\n").encode()

with tempfile.TemporaryDirectory() as folder:
    key = pathlib.Path(folder, "key.pem")
    key.touch(0o600)
    key.write_text(os.environ["LIST_KEY"].strip() + "\n")
    signature = subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(key)], input=body, stdout=subprocess.PIPE, check=True).stdout
index.write_bytes(body)
signed.write_bytes(base64.b64encode(signature) + b"\n" + body)
print(f"Список {new['serial']}: карт {len(maps)}, приложение {app.get('version', 'нет')}")
