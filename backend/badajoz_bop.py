#!/usr/bin/env python3
"""BOP Badajoz: official 30-day archive, every notice and original PDF for candidates."""
from __future__ import annotations
import argparse,json,re,requests,threading
from pathlib import Path
from datetime import date,datetime,timedelta
from concurrent.futures import ThreadPoolExecutor
from huecos import closed,tail_gap
from urllib.parse import urlsplit,urljoin,parse_qs
from bs4 import BeautifulSoup
from clm_common import employment,publish_audit,invalid,numbering_ok

SOURCE="https://www.dip-badajoz.es/bop/"
HOST="www.dip-badajoz.es"
PDF_RE=re.compile(r"^/ficheros/bop/bopedictos/(\d{4})-(\d{2})-(\d{2})((?:[01]\d|2[0-3])[0-5]\d[0-5]\d)_([Rr]?\d{1,8})\.pdf$",re.I)
TLS=threading.local()
MONTHS={1:"enero",2:"febrero",3:"marzo",4:"abril",5:"mayo",6:"junio",
    7:"julio",8:"agosto",9:"septiembre",10:"octubre",11:"noviembre",12:"diciembre"}
# 24/12/2026: el portal renovó su certificado (emisor «GEANT TLS ECC 1») pero sigue
# enviando el intermedio antiguo «GEANT TLS RSA 1», así que Python no puede completar
# la cadena. Se añade el intermedio público oficial de HARICA
# (http://crt.harica.gr/HARICA-GEANT-TLS-E1.cer, SHA-256 6C:DF:0B:A1:…:7E:C5:3C), firmado
# por «HARICA TLS ECC Root CA 2021», que ya está en certifi. La verificación del
# certificado y del nombre sigue activada: solo se completa la cadena.
INTERMEDIATE=Path(__file__).with_name("certs")/"harica_geant_tls_ecc_1.pem"
INTERMEDIATE_SHA256="6cdf0ba1711e856d228ba00ca04c5c1c3d79944c037b713b155a4ee4b47ec53c"
_BUNDLE=None
def ca_bundle():
    """certifi + el intermedio GEANT TLS ECC 1 (comprobada su huella)."""
    global _BUNDLE
    if _BUNDLE is None:
        import certifi,hashlib,ssl,tempfile
        pem=INTERMEDIATE.read_text()
        if hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest()!=INTERMEDIATE_SHA256:
            invalid("Badajoz: certificado intermedio alterado")
        f=tempfile.NamedTemporaryFile("w",suffix=".pem",delete=False)
        f.write(Path(certifi.where()).read_text()+"\n"+pem)
        f.close()
        _BUNDLE=f.name
    return _BUNDLE
def session():
    if not hasattr(TLS,"s"):
        s=requests.Session()
        s.verify=ca_bundle()
        s.headers.update({"User-Agent":"Mozilla/5.0","Accept-Language":"es-ES,es;q=0.9"})
        TLS.s=s
    return TLS.s
def get(url,pdf=False):
    u=urlsplit(url)
    if (u.scheme!="https" or u.hostname!=HOST or u.username or u.password or u.fragment
        or u.port not in (None,443) or (pdf and not PDF_RE.fullmatch(u.path))):
        invalid("Badajoz: URL ajena al boletín")
    try:
        r=session().get(url,timeout=(12,30),stream=pdf,headers={"Range":"bytes=0-95"} if pdf else {})
        if r.status_code not in ((200,206) if pdf else (200,)) or urlsplit(r.url).hostname!=HOST:
            invalid(f"Badajoz: HTTP {r.status_code} en {url}")
        if pdf:
            prefix=b""
            for part in r.iter_content(120):
                prefix+=part
                if len(prefix)>=5:break
            if not prefix.startswith(b"%PDF-"):invalid("Badajoz: documento PDF no autenticado")
            r.close()
            return ""
        if not r.content or len(r.content)>2_000_000:invalid("Badajoz: HTML vacío o desmedido")
        return r.text
    except requests.RequestException as e:invalid("Badajoz: fallo de lectura oficial "+str(e)[:150])
# 29/12/2026: tras el ciberataque del 21/12 a la Diputación (anuncios 5091 y 5092 del
# suplemento del BOP 244) no hubo boletín el lunes 28, y del 23 al 29 van 6 días.
# Un hueco de más de 4 días solo se admite si el portal dice, día a día, que no
# publicó boletín en cada día laborable que falta, y nunca más de MAX_GAP.
NO_ISSUE="No se publicó boletín en la fecha solicitada"
MAX_GAP=8
def no_issue(day):
    soup=BeautifulSoup(get(SOURCE+"index.php?FechaSolicitada="+day.strftime("%Y%m%d")),"html.parser")
    return (soup.select_one("#sumario_dinamico") is None and not soup.select("article")
        and any(NO_ISSUE in " ".join(x.get_text(" ",strip=True).split()) for x in soup.select("div.informacion p")))
def gap_ok(gap,missing):
    """gap: días de hueco; missing: días sin boletín en el calendario oficial."""
    if gap<=4:return True
    if gap>MAX_GAP:return False
    working=[d for d in missing if not closed(d)]
    if not all(no_issue(d) for d in working):return False
    print("BADAJOZ SIN BOLETÍN según el portal:",", ".join(map(str,working)),flush=True)
    return True
def archive(start,end):
    results=set()
    for year,month in sorted({(start.year,start.month),(end.year,end.month)}):
        base=SOURCE+f"index.php?FechaSolicitada={year}{month:02}"
        soup=BeautifulSoup(get(base),"html.parser")
        label=next((h for h in soup.select("h4") if f"{MONTHS[month]} {year}" in h.get_text(" ",strip=True).lower()),None)
        if label is None:invalid(f"Badajoz: calendario oficial {year}-{month:02} ausente")
        for a in soup.select("a[href]"):
            u=urlsplit(urljoin(base,a["href"]))
            if u.hostname!=HOST or u.path!="/bop/index.php":continue
            d=parse_qs(u.query).get("FechaSolicitada",[])
            if len(d)!=1 or not re.fullmatch(r"\d{8}",d[0]):continue
            try: day=datetime.strptime(d[0],"%Y%m%d").date()
            except ValueError:continue
            if (day.year,day.month)==(year,month) and start<=day<=end:
                if a.get_text(" ",strip=True)!=str(day.day):invalid("Badajoz: enlace calendario inconsistente")
                results.add(day)
    # 29/12/2026: el calendario ya enlazaba el día de hoy, pero su página decía que no
    # había boletín. Solo el de hoy puede faltar así; se lee hasta el anterior.
    if end in results and no_issue(end):
        results.discard(end)
        print("BADAJOZ: el calendario enlaza el",end,"pero su boletín aún no está publicado",flush=True)
    result=sorted(results)
    if (len(result)<15
        or not gap_ok((result[0]-start).days,[start+timedelta(days=i) for i in range((result[0]-start).days)])
        or not gap_ok(tail_gap(result[-1],end),
            [result[-1]+timedelta(days=i) for i in range(1,(end-result[-1]).days)])):
        invalid(f"Badajoz: falta histórico de 30 días: {len(result)} días")
    return result
def normalize_code(code):
    c=code.upper()
    return ("R" if c.startswith("R") else "")+str(int(c.lstrip("R")))
def parse_day(html,day):
    h=BeautifulSoup(html,"html.parser")
    exact=f"Día {day.day} de {MONTHS[day.month]} de {day.year}"
    if not any(exact in " ".join(x.get_text(" ",strip=True).split()) for x in h.select("h1")):
        invalid(f"Badajoz: sumario no corresponde a {day}")
    numbers=[re.search(r"Boletín\s+(ordinario|extraordinario)\s+n[.º°\s]*([0-9]{1,3})",x.get_text(" ",strip=True),re.I)
        for x in h.select("h3")]
    issues=[m for m in numbers if m]
    if not issues or len({int(m[2]) for m in issues})!=1:
        invalid(f"Badajoz {day}: boletín ordinario y suplemento no coinciden: {[(x.get_text(chr(32),strip=True)) for x in h.select(chr(104)+chr(51))]}")
    number=issues[0][2]
    # Cada suplemento del día lleva su propio bloque con el mismo id (23/12/2026).
    roots=h.select("#sumario_dinamico")
    if not roots:invalid("Badajoz: falta sumario oficial")
    if any(not r.select("article") for r in roots):invalid(f"Badajoz {day}: bloque del sumario sin anuncios")
    docs=[x for r in roots for x in r.select("article")]
    if not docs:invalid("Badajoz: índice sin anuncios")
    seen=set();rows=[]
    for article in docs:
        dt=article.select_one("dl dt")
        pdf=article.select_one('a[href*="/ficheros/bop/bopedictos/"]')
        link=article.select_one('a[href*="ventana_anuncio.php?id_anuncio="]')
        if not dt or not pdf or not link:invalid("Badajoz: artículo incompleto")
        code=re.fullmatch(r"\[\s*([Rr]?\d{1,8})\s*\]",dt.get_text(" ",strip=True))
        url=urljoin(SOURCE,pdf["href"]);p=urlsplit(url);m=PDF_RE.fullmatch(p.path)
        ann=urlsplit(urljoin(SOURCE,link["href"]))
        id_values=parse_qs(ann.query).get("id_anuncio",[])
        requested=parse_qs(ann.query).get("FechaSolicitada",[])
        title=" ".join(link.get_text(" ",strip=True).split())
        agency_tag=article.find_previous("p",class_="nivel3")
        agency=" ".join(agency_tag.get_text(" ",strip=True).split()) if agency_tag else ""
        if not (code and m and int(m[1])==day.year and int(m[2])==day.month and int(m[3])==day.day
            and normalize_code(m[5])==normalize_code(code[1]) and ann.hostname==HOST and ann.path=="/bop/ventana_anuncio.php"
            and len(id_values)==1 and re.fullmatch(r"\d{5,9}",id_values[0])
            and requested==[day.strftime("%Y%m%d")+m[4]] and title and agency):
            invalid(f"Badajoz {day}: anuncio/PDF incoherente: código={code[1] if code else None}, PDF={url}, urlAnuncio={ann.geturl()}, id={id_values}, fecha={requested}, título={title[:100]}, entidad={agency[:100]}")
        ident=f"BD-{day.year}-{id_values[0]}"
        if ident in seen:invalid("Badajoz: duplicado")
        seen.add(ident)
        role=employment(title)
        if role:rows.append({"id":ident,"province":"Badajoz","title":title,"entity":agency,
            "date":day.strftime("%d/%m/%Y"),"bulletin":number,
            "type":role,"url":url})
    return {"day":day,"number":number,"read":len(seen),"notices":rows}
def scan(day):
    data=parse_day(get(SOURCE+"index.php?FechaSolicitada="+day.strftime("%Y%m%d")),day)
    for notice in data["notices"]:get(notice["url"],pdf=True)
    print("BADAJOZ",day,"BOP",data["number"],"anuncios",data["read"],"candidatas",len(data["notices"]),flush=True)
    return data
def audit(today=None):
    end=today or date.today();start=end-timedelta(days=29)
    days=archive(start,end)
    with ThreadPoolExecutor(max_workers=5) as pool:
        issues=list(pool.map(scan,days))
    if not numbering_ok([(x["day"],int(x["number"])) for x in issues]):
        invalid("Badajoz: números de boletín discontinuos o extraordinarios omitidos")
    return publish_audit(SOURCE,"Badajoz",issues,today=end,max_gap=MAX_GAP)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();v=audit();a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(v,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"BADAJOZ AUDITADO: {v['historyCoverage']['issuesRead']} boletines, "
          f"{v['coverage']['announcementsRead']} anuncios y {len(v['notices'])} candidatas",flush=True)
