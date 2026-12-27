import os,sqlite3,tempfile
from pathlib import Path
from investment_analyst.persistence import storage
with tempfile.TemporaryDirectory() as folder:
 os.chdir(folder);Path('.local').mkdir()
 for group,ddl in storage.SCHEMA.items():
  with sqlite3.connect('.local/'+group+'.sqlite3') as db:db.executescript(ddl)
 with sqlite3.connect('.local/events.sqlite3') as db:
  db.execute("INSERT INTO settings VALUES ('fixture','1')")
  db.execute("INSERT INTO articles(id,symbol,title,url,normalized) VALUES(12,'SBER','seed','seed','seed')")
 storage.initialize()
 storage.initialize()
 from investment_analyst.services import feed,manual,diagnostics,paper
 from investment_analyst.analysis import anomalies
 from investment_analyst.persistence.memory import ForecastMemory
 assert feed.get('fixture')==1
 feed.put('fixture',2);assert feed.get('fixture')==2
 with feed.database() as db:
  assert db.execute("INSERT INTO articles(symbol,title) VALUES(?,?) RETURNING id",('SBER','next')).fetchone()[0]==13
  anomalies.daily(db,'SBER',feed.now().isoformat())
 from investment_analyst.persistence import issuers
 snapshot = {"report": {"checked": feed.now().isoformat()}}
 for profit in (100, 100, 110):
  issuers.save("TEST", "Test", "fixture", snapshot, {2025: {"net_income": profit, "currency":"RUB"}})
 assert issuers.cached("TEST") == snapshot
 assert [r["revision"] for r in issuers.history("TEST")["reports"]] == [2, 1]
 from investment_analyst.persistence import evidence
 evidence.edit("TEST", 2025, "https://example.org/report", 12, "Изменения долгосрочного долга")
 assert evidence.search("TEST", "долг 2025")[0]["page"] == 12
 assert "110 млрд RUB" in evidence.search("TEST", "прибыль")[0]["body"]
 assert len(evidence.retrieve("TEST", "Как изменился долг в 2025 году?")) == 1
 assert not evidence.search("TEST", "долг 2024")
 assert not evidence.search("TEST", "долг прибыль")
 assert len(evidence.search("TEST", "2024 2025")) == 2
 assert evidence.search("TEST", "2025")[0]["page"] == 0
 diagnostics.maintain()
 assert any(t['name']=='articles' and t['size']>0 for t in diagnostics.summary()['tables'])
 manual.setup();assert manual.runs()==[]
 paper.configure(True)
 with ForecastMemory() as m:
  m.track_record();m.pending();m.summary()
 from investment_analyst.services import accounts
 with accounts.database() as db:
  db.execute("INSERT INTO accounts(login,salt,digest) VALUES(?,?,?)", ("fixture","test","test"))
  db.execute("INSERT INTO sessions(token,login,expires) VALUES(?,?,?)", ("fixture","fixture",2000000000))
 accounts.consume("fixture",accounts.quota_day().isoformat())
 accounts.consume("fixture",accounts.quota_day().isoformat())
 assert accounts.quota("fixture")["remaining"] == 1
 accounts.subscribe(accounts.Subscription(login="fixture",plan="pro"))
 print("PostgreSQL migration and queries OK")
