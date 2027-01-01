from datetime import date, datetime, timezone, timedelta
from dataclasses import asdict
from pathlib import Path
import csv
import json
import tempfile
import unittest
from wattwatch.tariffs import bundled, decode, dump, imported
from wattwatch.storage import History, InstanceLock, atomic_text
from wattwatch.energy import Interval


class TariffTests(unittest.TestCase):
    def test_known_city_rates_and_expiry(self):
        rows=bundled()
        self.assertIn("Saratov",{r.city for r in rows})
        s=next(r for r in rows if r.city=="Saratov" and r.start=="2026-10-01" and r.price==6.03)
        self.assertEqual(s.status(date(2026,12,28)),"ACTIVE")
        self.assertEqual(s.status(date(2027,1,1)),"EXPIRED")
        m=next(r for r in rows if r.city=="Moscow" and r.start=="2027-01-01")
        self.assertEqual(m.status(date(2026,12,28)),"FUTURE")
        self.assertEqual(m.status(date(2027,1,1)),"ACTIVE")
        fresh=[r for r in rows if r.city=="Saratov" and r.status(date(2027,1,1))=="ACTIVE"]
        self.assertEqual(len(fresh),6)
        self.assertIn(6.03,{r.price for r in fresh})
        self.assertTrue(all(r.zone=="Single-rate" for r in fresh))
        self.assertEqual(decode(dump(rows)),rows)

    def test_invalid_catalog(self):
        record=asdict(bundled()[0])
        for field,value in (("price",float("nan")),("price",-1),("url","file:///etc/passwd"),("url","https://user:pw@example.com"),("end","2020-01-01"),("category","")):
            with self.subTest(field=field,value=value):
                with self.assertRaises(ValueError):
                    decode(json.dumps({"schema_version":1,"records":[record|{field:value}]}))
        with self.assertRaises(ValueError):
            decode(json.dumps({"schema_version":1,"records":[record,record]}))


class HistoryTests(unittest.TestCase):
    def test_legacy_gpu_identifier_scrub(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"history.db"
            h=History(path)
            h.record([Interval("nv:GPU-unique-a","GPU 1","sensor",2,20),
                      Interval("nv:GPU-unique-b","GPU 2","sensor",2,30)])
            h.close()
            h=History(path)
            rows=h.totals()
            self.assertEqual({row[0] for row in rows},{"nv:legacy-1","nv:legacy-2"})
            self.assertAlmostEqual(sum(row[-1] for row in rows),50/3600000)
            h.close()

    def test_history_persistence_repricing_and_export(self):
        with tempfile.TemporaryDirectory() as temp:
            db=Path(temp)/"data"/"test.db"
            h=History(db)
            h.record([Interval("wall","Wall estimate","estimate",3600,720000),
                      Interval("sensor","=danger","sensor",3600,360000)])
            h.record([Interval("old","Old","sensor",3600,360000)],datetime.now(timezone.utc)-timedelta(days=100))
            h.prune();h.close()
            h=History(db)
            rows=h.totals()
            self.assertEqual(len(rows),2)
            self.assertAlmostEqual(rows[0][-1],.2)
            path=Path(temp)/"out.csv";h.export(path,5)
            with path.open() as f: output=list(csv.DictReader(f))
            self.assertAlmostEqual(float(output[0]["scenario_RUB"]),1)
            self.assertEqual(output[1]["label"],"'=danger")
            h.export(path,10)
            with path.open() as f: output=list(csv.DictReader(f))
            self.assertAlmostEqual(float(output[0]["scenario_RUB"]),2)
            h.clear();self.assertFalse(h.totals());h.close()
            p=Path(temp)/"new"/"settings.json";atomic_text(p,"{}")
            self.assertEqual(p.read_text(),"{}")


class LockTests(unittest.TestCase):
    def test_advisory_instance_lock(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"run.lock"
            lock=InstanceLock(path)
            try:
                with self.assertRaises(RuntimeError):
                    InstanceLock(path)
            finally:
                lock.close()
            again=InstanceLock(path)
            again.close()
