import sqlite3

c = sqlite3.connect("data/shop.db")
for (name, sql) in c.execute("select name, sql from sqlite_master where type='table'"):
    print(f"--- {name} ---")
    print(sql)
for t in ("users", "categories", "products", "purchases", "tickets", "payments"):
    try:
        print(t, "rows:", c.execute(f"select count(*) from {t}").fetchone()[0])
    except Exception as exc:
        print(t, "ERR", exc)
