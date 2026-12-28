"""La hemeroteca de Almería se quedó en el BOP 244 (21/12/2026) y el buscador iba por el 247."""
import json
import sys
import tempfile
import unittest
from datetime import date,timedelta
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import almeria_buscador as buscador
import pandora_bop as pandora
from provincial_common import ProvincialCoverageError
from validar_pandora_bop import validate

LAST,TODAY=date(2026,12,21),date(2026,12,28)
D22,D23=date(2026,12,22),date(2026,12,23)

def row(number,day,code,title,agency="AYUNTAMIENTO DE BERJA",year=2026):
    return ("['zul.sel.Listitem','a1',{_loaded:true},{},[\n"
        f"['zul.wgt.Label','a2',{{id:'label1',tooltiptext:'2026/{number}',value:'2026/{number}'}},{{}},[]],\n"
        f"['zul.wgt.Label','a3',{{id:'label1',value:'{day:%d/%m/%Y}'}},{{}},[]],\n"
        "['zul.wgt.Html','a4',{id:'html',content:'<span class=\\'seccion\\'>ADMINISTRACI\\xD3N LOCAL<\\/span><br/>"
        f"<span class=\\'linea1\\'>{agency}<\\/span><br/><span class=\\'resumen\\'>{title}<\\/span>'}},{{}},[]],\n"
        f"['zul.wgt.Label','a5',{{id:'label1',value:'{code}-{year}'}},{{}},[]]]],\n")

def answer(rows,total=None):
    return ('{"rs":[["outerPartial",[{$u:\'b1\'},[\n'
        "['zul.sel.Listbox','b1',{z$is:true,rows:20,emptyMessage:'No se han encontrado datos para los "
        f"par\\xE1metros indicados',_totalSize:{len(rows) if total is None else total},_offset:0}},{{}},[\n"
        +"".join(rows)+"]]]]]}")

BASES="BASES DE CONVOCATORIA PARA LA PROVISI\\xD3N DE UNA PLAZA DE ADMINISTRATIVO"

class ParserTests(unittest.TestCase):
    def test_rows(self):
        number,rows=buscador.parse_rows(answer([row(245,D22,3423,BASES),row(245,D22,3601,"PRESUPUESTO")]),D22)
        self.assertEqual(number,245)
        self.assertEqual(rows[0],{"code":3423,"agency":"AYUNTAMIENTO DE BERJA",
            "title":"BASES DE CONVOCATORIA PARA LA PROVISIÓN DE UNA PLAZA DE ADMINISTRATIVO"})
        self.assertEqual(buscador.parse_rows(answer([]),date(2026,12,24)),(None,[]))

    def test_anything_odd_fails(self):
        good=row(245,D22,3423,BASES)
        for text in (answer([good],2),answer([good,good]),answer([good,row(246,D22,3424,BASES)]),
                     answer([row(245,D23,3423,BASES)]),answer([row(245,D22,3423,BASES,year=2025)]),
                     answer([row(245,D22,3423,"")]),'{"rs":[]}'):
            with self.assertRaises(ProvincialCoverageError):
                buscador.parse_rows(text,D22)

    def test_portal_alert_is_an_error_not_an_empty_day(self):
        class Reply:
            status_code,url,content=200,buscador.BASE+"zkau",b"x"
            text='{"rs":[["alert",["JDBC begin transaction failed: [SQL: 0, null]",null,null,true]]],"rid":1}'
        class Client:
            def request(self,*a,**k):return Reply()
        with self.assertRaises(ProvincialCoverageError):
            buscador.request(Client(),"POST",buscador.BASE+"zkau")

class Dummy:
    def close(self):pass

class MissingIssuesTests(unittest.TestCase):
    PUBLISHED={D22:245,D23:246,TODAY:247}
    def reader(self,latest=(2026,247)):
        def read(day,s):
            n=self.PUBLISHED.get(day)
            return n,[{"code":1,"title":"x","agency":"y"}] if n else [],latest
        return read

    def test_every_day_until_today(self):
        found=buscador.missing_issues(LAST,TODAY,Dummy,self.reader())
        self.assertEqual([(x["date"],x["number"]) for x in found],list(self.PUBLISHED.items()))

    def test_last_published_issue_must_be_read(self):
        with self.assertRaises(ProvincialCoverageError):
            buscador.missing_issues(LAST,TODAY,Dummy,self.reader((2026,248)))
        with self.assertRaises(ProvincialCoverageError):
            buscador.missing_issues(TODAY-timedelta(days=40),TODAY,Dummy,self.reader())

    def test_transient_error_is_retried_and_a_lasting_one_fails(self):
        calls=[]
        good=self.reader()
        def flaky(day,s):
            calls.append(day)
            if len(calls)==1:raise ProvincialCoverageError("aviso de error del portal")
            return good(day,s)
        self.assertEqual(len(buscador.missing_issues(LAST,TODAY,Dummy,flaky)),3)
        def broken(day,s):raise ProvincialCoverageError("aviso de error del portal")
        with self.assertRaises(ProvincialCoverageError):
            buscador.missing_issues(LAST,TODAY,Dummy,broken)

class AuditTests(unittest.TestCase):
    def feed(self):
        today=date.today()
        days=[d for d in (today-timedelta(days=29-i) for i in range(30))]
        days=[d for i,d in enumerate(days) if i%7 not in (5,6)]
        if days[-1]!=today:days.append(today)
        year_start=[i for i,d in enumerate(days) if d.year!=days[0].year]
        def number(i):return i-year_start[0]+1 if year_start and i>=year_start[0] else 200+i
        issues=[{"date":d,"pages":20,"id":f"{393000+i:010d}",
                 "pdf":f"https://app.dipalme.org/pandora/high.raw?id={393000+i:010d}&name=00000001.original.pdf"}
                for i,d in enumerate(days)]
        for i in (-2,-1):
            issues[i]={"date":days[i],"number":number(len(days)+i),
                "rows":[{"code":3000-i,"title":"Bases de convocatoria de una plaza de administrativo",
                         "agency":"AYUNTAMIENTO DE BERJA"},
                        {"code":3100-i,"title":"Presupuesto general","agency":"AYUNTAMIENTO DE BERJA"}]}
        def scanner(g,issue):
            if "rows" in issue:return pandora.scan_searched(g,issue,Dummy)
            return {"date":issue["date"],"number":number(days.index(issue["date"])),"pages":20,
                    "read":8,"notices":[],"pdf":issue["pdf"]}
        with patch.object(pandora,"checked_pdf"):
            return pandora.audit(pandora.ALMERIA,30,today,lambda *a:(issues,48219,3),scanner)

    def check(self,data):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"almeria.json"
            path.write_text(json.dumps(data),encoding="utf-8")
            return validate(path,"almeria",date.today())

    def test_searched_issues_pass_the_validator(self):
        data=self.feed()
        self.assertEqual(len(data["notices"]),2)
        self.assertTrue(all(pandora.is_almeria_edict(x["url"]) for x in data["notices"]))
        self.assertEqual(data["historyCoverage"]["officialSearchDates"],
                         data["historyCoverage"]["publicationDates"][-2:])
        self.check(data)

    def test_missing_edition_pdf_only_at_the_end(self):
        data=self.feed()
        data["historyCoverage"]["editionPDFs"][3]=None
        with self.assertRaises(ProvincialCoverageError):
            self.check(data)
        data=self.feed()
        data["historyCoverage"]["officialSearchDates"]=[]
        with self.assertRaises(ProvincialCoverageError):
            self.check(data)

if __name__=="__main__":
    unittest.main()
