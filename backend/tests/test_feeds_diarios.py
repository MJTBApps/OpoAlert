import json,re,sys,tempfile,unittest
from datetime import date,datetime,timedelta,timezone
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import feeds_diarios as fd

KOTLIN=fd.ROOT/"app/src/main/java/es/opoalert/app"
# Fuentes que ya tenían su propio workflow revisar-*.yml antes del registro común.
LEGACY={"VA","AL","CS","ES","CB","CG","CL","CT","TB","BB","BG","HU","TE","ZA","AM","CO","GR","SV","CA"}

def enum_codes():
    text=(KOTLIN/"Province.kt").read_text(encoding="utf-8")
    return dict(re.findall(r'\n\s{4}([A-Z_]+)\(\s*"([A-Z]{2})"',text))

def pending_codes():
    text=(KOTLIN/"SourceCatalog.kt").read_text(encoding="utf-8")
    block=re.search(r"pendingDailyFeed: Set<Province> = setOf\((.*?)\)",text,re.S)[1]
    names=re.findall(r"Province\.([A-Z_]+)",block)
    codes=enum_codes()
    return {codes[n] for n in names}

def feed(today,**changes):
    days=[today-timedelta(days=i) for i in range(29,-1,-1) if (today-timedelta(days=i)).weekday()<5]
    data={"schemaVersion":1,"province":"Madrid","source":"https://www.bocm.es/listado-de-boletines",
        "lastCheckedUTC":datetime.now(timezone.utc).isoformat(),
        "coverage":{"complete":True,"status":"complete","bulletin":str(len(days)),
            "pagesVisited":len(days),"announcementsRead":len(days)*10,"opportunities":1},
        "historyCoverage":{"complete":True,"rangeStart":(today-timedelta(days=29)).isoformat(),
            "rangeEnd":today.isoformat(),"bulletins":[str(i+1) for i in range(len(days))],
            "publicationDates":[d.isoformat() for d in days],"nonPublicationDates":[],
            "issuesRead":len(days),"announcementsRead":len(days)*10,"opportunities":1},
        "notices":[{"id":"MD-20261030-123","province":"Madrid","title":"Convocatoria de una plaza",
            "entity":"Ayuntamiento","date":days[-1].strftime("%d/%m/%Y"),"bulletin":str(len(days)),
            "type":"Plaza / oposición","url":"https://www.bocm.es/boletin/CM_Orden_BOCM/2026/10/30/x.PDF"}]}
    for key,value in changes.items():data[key]=value
    return data

class FeedsDiariosTest(unittest.TestCase):
    def test_registry_matches_app(self):
        codes=set(enum_codes().values());pending=pending_codes()
        # Solo las que aún acumulan sus 30 días (Málaga) están registradas y ocultas a la vez.
        self.assertEqual(set(fd.SOURCES)&pending,fd.ACCUMULATING,"Una fuente con feed diario no debe estar oculta")
        self.assertLessEqual(fd.ACCUMULATING,fd.HOME_ONLY)
        self.assertEqual(codes-pending-LEGACY,set(fd.SOURCES)-fd.ACCUMULATING,
            "Toda fuente visible en la app necesita feed diario, y viceversa")
        rules=fd.app_rules()
        for code,(script,_,name) in fd.SOURCES.items():
            self.assertTrue((fd.ROOT/"backend"/script).exists(),script)
            self.assertEqual(Path(rules[code]["feed"]).name,name)

    def write(self,folder,data,name="f.json"):
        p=Path(folder)/name;p.write_text(json.dumps(data,ensure_ascii=False),encoding="utf-8");return p

    def test_valid_feed_passes_and_bad_ones_fail(self):
        today=date.today()
        with tempfile.TemporaryDirectory() as tmp:
            ok=self.write(tmp,feed(today))
            self.assertEqual(fd.validate("MD",ok,today=today)["notices"],1)
            bad=feed(today);bad["notices"][0]["url"]="https://example.com/boletin/CM_Orden_BOCM/x.pdf"
            with self.assertRaises(fd.FeedError):fd.validate("MD",self.write(tmp,bad),today=today)
            with self.assertRaises(fd.FeedError):
                fd.validate("MD",self.write(tmp,feed(today-timedelta(days=5))),today=today)
            # Periodo corto: solo si empieza el 1 de enero del mismo año.
            short=feed(today);short["historyCoverage"]["rangeStart"]=(today-timedelta(days=10)).isoformat()
            if today-timedelta(days=10)!=date(today.year,1,1):
                with self.assertRaises(fd.FeedError):fd.validate("MD",self.write(tmp,short),today=today)
            old=feed(today);old["coverage"]["announcementsRead"]*=3
            prev=self.write(tmp,old,"prev.json")
            with self.assertRaises(fd.FeedError):fd.validate("MD",ok,previous=prev,today=today)

    def test_feed_vacio_solo_en_fuentes_pequenas(self):
        empty=feed(date.today(),notices=[])
        empty["coverage"]["opportunities"]=empty["historyCoverage"]["opportunities"]=0
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(fd.FeedError):fd.validate("MD",self.write(tmp,empty),today=date.today())
        self.assertEqual(fd.ALLOW_NO_NOTICES,{"CE","SR"})
        from clm_common import publish_audit
        from provincial_common import ProvincialCoverageError
        today=date.today()
        issues=[{"day":today-timedelta(days=i),"number":100-i,"read":3,"notices":[]} for i in range(0,30,2)]
        self.assertEqual(publish_audit("s","p",issues,today=today,allow_empty=True)["notices"],[])
        with self.assertRaises(ProvincialCoverageError):publish_audit("s","p",issues,today=today)

class HomeBackupTest(unittest.TestCase):
    def test_respaldo_desde_casa(self):
        # Fuentes cuyos portales cortan a GitHub: también se leen desde casa.
        for code in ("RI","CC","MD","PO","PL","BD","LN"):
            self.assertIn(code,fd.HOME_BACKUP)
            self.assertIn(code,fd.SOURCES)
            self.assertNotIn(code,fd.HOME_ONLY)

class AccumulatingTest(unittest.TestCase):
    def test_still_accumulating_is_not_an_error(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            script=Path(tmp)/"acumula.py"
            script.write_text(f"import sys;print('ACUMULANDO');sys.exit({fd.STILL_ACCUMULATING})\n",encoding="utf-8")
            sources={**fd.SOURCES,"MA":(str(script),[],"malaga_bop.json"),"CU":(str(script),[],"cuenca_bop.json")}
            with mock.patch.object(fd,"SOURCES",sources):
                self.assertIsNone(fd.run("MA",Path(tmp)/"out",docs=tmp))
                with self.assertRaises(fd.FeedError):fd.run("CU",Path(tmp)/"out",docs=tmp)

    def test_manifest_leaves_out_hidden_sources_even_with_feed(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("malaga_bop.json","cuenca_bop.json"):(Path(tmp)/name).write_text("{}",encoding="utf-8")
            fd.manifest(tmp)
            active=json.loads((Path(tmp)/"fuentes_activas.json").read_text(encoding="utf-8"))["active"]
        self.assertEqual(active,["CU"])

    def test_health_check_ignores_missing_feed_while_accumulating(self):
        import salud_feeds
        with tempfile.TemporaryDirectory() as tmp:
            stale=salud_feeds.check(tmp,datetime.now(timezone.utc))
        self.assertFalse(any(s.startswith("malaga_bop.json") for s in stale))
        self.assertTrue(any(s.startswith("cuenca_bop.json") for s in stale))

def numbering_ok_main(main):
    from clm_common import numbering_ok
    return numbering_ok(main)

class NumberingTest(unittest.TestCase):
    def test_new_year_restarts_numbering(self):
        from clm_common import numbering_ok
        d=date
        self.assertTrue(numbering_ok([(d(2026,12,30),248),(d(2026,12,31),249),(d(2027,1,4),1),(d(2027,1,5),2)]))
        self.assertTrue(numbering_ok([(d(2026,12,31),10560),(d(2027,1,4),10561)]))
        self.assertFalse(numbering_ok([(d(2026,12,30),248),(d(2026,12,31),250)]))
        self.assertFalse(numbering_ok([(d(2026,12,31),249),(d(2027,1,4),2)]))
        self.assertFalse(numbering_ok([(d(2027,1,4),1),(d(2027,1,5),1)]))

    def test_murcia_extraordinary_split_across_years(self):
        from murcia_borm import split_extraordinary
        d=date
        seq=[(d(2026,12,30),299),(d(2026,12,31),300),(d(2027,1,2),1),(d(2027,1,4),2),(d(2027,1,5),3)]
        main,extra=split_extraordinary(seq)
        self.assertEqual(extra,[])
        self.assertTrue(numbering_ok_main(main))
        seq=[(d(2026,10,9),235),(d(2026,10,12),2),(d(2026,10,13),236)]
        main,extra=split_extraordinary(seq)
        self.assertEqual(extra,[(d(2026,10,12),2)])
        self.assertEqual([n for _,n in main],[235,236])

if __name__=="__main__":
    unittest.main()
