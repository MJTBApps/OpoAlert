#!/usr/bin/env python3
"""Strict 30-day BOP Cadiz reader using official edition indexes and PDF files."""
from __future__ import annotations
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date,datetime,timedelta,timezone
import json
import time
from pathlib import Path
import re
from urllib.parse import urljoin,urlsplit,parse_qs
import requests
from bs4 import BeautifulSoup
from huecos import tail_gap
from provincial_common import ProvincialCoverageError,classify

HOME="https://www.bopcadiz.es/"
PROVINCE="Cádiz"
ISSUE_RE=re.compile(r"/boletin/Boletin-numero-(\d{1,4})-del-ano-(\d{4})/?")
TITLE_RE=re.compile(r"Bolet[ií]n n[uú]mero\s+(\d{1,4}) del a[nñ]o\s+(\d{4})",re.I)
SUM_RE=re.compile(r"^SU-(\d{1,4})_(\d{2})-(\d{2})-(\d{2})\.pdf$",re.I)
PDF_RE=re.compile(r"^BOP(\d{1,4})_(\d{2})-(\d{2})-(\d{2})\.pdf$",re.I)
# Algunos anuncios de registros anteriores llevan el año: «108.730/23.-».
ID_RE=re.compile(r"^\s*(\d{1,3})\s*\.\s*(\d{3})(?:/\d{2})?\s*\.\s*-\s*")
PAGE_RE=re.compile(r"page=(\d{1,5})")
# Fe de anulación de un anuncio anterior (BOP 229/2026): no lleva número de registro
# propio ni organismo en negrita. No es un anuncio nuevo y no se cuenta como tal.
ANNUL_RE=re.compile(r"^\s*Anulaci[oó]n\s*\.\s*-\s*Anuncio\s+n[ºo°.]*\s*\d{1,3}\s*\.\s*\d{3}\b",re.I)
DATE_STAMP_RE=re.compile(r"\b(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\s+([A-Za-z]{3})\s+(\d{1,2})\s+\d{2}:\d{2}:\d{2}\s+(?:CET|CEST)\s+(\d{4})")
SPANISH_DATE_RE=re.compile(r"\b(\d{1,2})\s+de\s+(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)\s+de\s+(\d{4})\b",re.I)
SPANISH_MONTHS={name:i for i,name in enumerate(("enero","febrero","marzo","abril","mayo","junio","julio","agosto","septiembre","octubre","noviembre","diciembre"),1)}
PATH_PREFIX="/export/sites/default/.boletines_pdf/"
OFFICIAL_HOST="www.bopcadiz.es"
HTTP_TIMEOUT=(10,26)

def parse_web_date(raw:str)->date:
    english=DATE_STAMP_RE.search(raw)
    spanish=SPANISH_DATE_RE.search(raw)
    numeric=re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b",raw)
    if numeric:
        try:return date(int(numeric.group(3)),int(numeric.group(2)),int(numeric.group(1)))
        except ValueError as ex:raise ProvincialCoverageError("Cadiz: fecha numerica invalida") from ex
    if english:
        try:
            return datetime.strptime(f"{english.group(1)} {english.group(2)} {english.group(3)}","%b %d %Y").date()
        except ValueError as ex:
            raise ProvincialCoverageError("Cadiz: fecha inglesa de cabecera invalida") from ex
    if spanish:
        return date(int(spanish.group(3)),SPANISH_MONTHS[spanish.group(2).lower()],int(spanish.group(1)))
    raise ProvincialCoverageError(f"Cadiz: fecha HTML no reconocida {raw[:100]!r}")

def calendar_dates(html:str)->dict[int,date]:
    soup=BeautifulSoup(html,"html.parser")
    by_number={}
    for event in soup.select(".resumenEventos"):
        a=event.select_one('a[href*="/boletin/Boletin-numero-"]')
        raw_date=event.select_one(".fechaEvento")
        if a is None and raw_date is None:
            continue
        if a is None or raw_date is None:
            raise ProvincialCoverageError("Cadiz: evento de calendario sin fecha o numero")
        m=ISSUE_RE.fullmatch(a.get("href",""))
        if m is None:raise ProvincialCoverageError("Cadiz: URL en calendario incorrecta")
        number,year=int(m.group(1)),int(m.group(2))
        published=parse_web_date(raw_date.get_text(" ",strip=True))
        if published.year!=year or number in by_number:
            raise ProvincialCoverageError("Cadiz: calendario tiene fechas o numeros incoherentes")
        by_number[number]=published
    if not by_number:
        raise ProvincialCoverageError("Cadiz: fechas de calendario no disponibles")
    sorted_dates=[by_number[n] for n in sorted(by_number)]
    if sorted_dates!=sorted(set(sorted_dates)):
        raise ProvincialCoverageError("Cadiz: fechas no estan en orden o se repiten")
    return by_number

def official_session()->requests.Session:
    s=requests.Session()
    s.headers.update({"User-Agent":"Mozilla/5.0 (compatible; OpoAlert Cadiz official archive audit/1.11)",
                      "Accept-Language":"es"})
    return s

def validate_doc(url:str)->bool:
    try:
        p=urlsplit(url)
        m=PAGE_RE.fullmatch(p.fragment) if p.fragment else None
        return (p.scheme=="https" and p.hostname==OFFICIAL_HOST and p.port is None
            and p.username is None and p.password is None and not p.query
            and p.path.startswith(PATH_PREFIX) and PDF_RE.fullmatch(p.path.rsplit("/",1)[-1]) is not None
            and (not p.fragment or (m is not None and int(m.group(1))<=1500)))
    except (TypeError,ValueError):return False

def validate_full_pdf(url:str)->bool:
    p=urlsplit(url)
    return (p.scheme=="https" and p.hostname==OFFICIAL_HOST and p.port is None
        and p.username is None and p.password is None and not p.query and not p.fragment
        and p.path.startswith("/.boletines_pdf/")
        and PDF_RE.fullmatch(p.path.rsplit("/",1)[-1]) is not None)

def get(session:requests.Session,url:str)->requests.Response:
    if not url.startswith(HOME) or urlsplit(url).hostname!=OFFICIAL_HOST:
        raise ProvincialCoverageError("Cadiz: fuente HTTP no oficial")
    for attempt in range(3):
        try:
            r=session.get(url,timeout=HTTP_TIMEOUT)
            if r.status_code!=200 or r.url!=url or not r.content or len(r.content)>2_000_000:
                raise ProvincialCoverageError(f"Cadiz: error HTTP/index oficial {r.status_code}")
            if "html" not in r.headers.get("Content-Type","").lower():
                raise ProvincialCoverageError("Cadiz: no se recibio HTML oficial")
            return r
        except requests.RequestException as ex:
            if attempt==2:raise ProvincialCoverageError(f"Cadiz: boletin inaccesible {url}: {ex}") from ex
    raise ProvincialCoverageError("Cadiz: consulta oficial no disponible")

def check_pdf(session:requests.Session,url:str)->None:
    if not validate_full_pdf(url):
        raise ProvincialCoverageError("Cadiz: URL PDF ajena a sede oficial")
    # El servidor tarda a veces más de lo normal en responder (02/11/2026): tres intentos.
    for attempt in range(3):
        try:
            r=session.get(url,headers={"Range":"bytes=0-160"},stream=True,timeout=HTTP_TIMEOUT)
            break
        except requests.RequestException as ex:
            if attempt==2:raise ProvincialCoverageError(f"Cadiz: fallo PDF original {url}: {ex}") from ex
            time.sleep(5*(attempt+1))
    try:
        try:
            expected=urlsplit(url).path.replace("/.boletines_pdf/","/export/sites/default/.boletines_pdf/",1)
            final=urlsplit(r.url)
            if (r.status_code not in (200,206) or final.scheme!="https"
                or final.hostname!=OFFICIAL_HOST or final.path!=expected
                or final.query or final.fragment
                or "pdf" not in r.headers.get("Content-Type","").lower()
                or not next(r.iter_content(chunk_size=160),b"").startswith(b"%PDF-")):
                raise ProvincialCoverageError(f"Cadiz: PDF original no disponible {url}")
        finally:r.close()
    except requests.RequestException as ex:
        raise ProvincialCoverageError(f"Cadiz: fallo PDF original {url}: {ex}") from ex

def available_issues(html:str,today:date|None=None)->tuple[int,dict[int,str]]:
    today=today or date.today()
    soup=BeautifulSoup(html,"html.parser")
    heading=soup.find("h2",string=TITLE_RE)
    if not heading:
        raise ProvincialCoverageError("Cadiz: pagina inicial sin boletin vigente")
    m=TITLE_RE.fullmatch(heading.get_text(" ",strip=True))
    if m is None:raise ProvincialCoverageError("Cadiz: boletin de portada invalido")
    year=int(m.group(2))
    # Hasta que sale el primer BOP del año, la portada sigue en el último del anterior
    # (1/1/2027: BOP 250 de 2026). audit comprueba que no falte ninguno reciente.
    if year!=today.year and not (today.month==1 and year==today.year-1):
        raise ProvincialCoverageError("Cadiz: portada no corresponde al ejercicio vigente")
    active=int(m.group(1))
    found={}
    for a in soup.select("a[href]"):
        href=a.get("href","")
        hit=ISSUE_RE.fullmatch(href)
        if hit and int(hit.group(2))==year:
            number=int(hit.group(1))
            found[number]=urljoin(HOME,href)
    if not found or active not in found or max(found)!=active:
        raise ProvincialCoverageError("Cadiz: calendario de boletines incompleto en portada")
    indices=list(range(min(found),active+1))
    if set(indices)!=set(found):
        raise ProvincialCoverageError("Cadiz: hay saltos en el calendario de boletines")
    return active,found

def parse_issue(html:str,year:int,number:int)->dict:
    soup=BeautifulSoup(html,"html.parser")
    heading=soup.find("h2",string=TITLE_RE)
    if not heading:
        raise ProvincialCoverageError(f"Cadiz BOP {number}: falta titulo de edicion")
    match=TITLE_RE.fullmatch(heading.get_text(" ",strip=True))
    if match is None or (int(match.group(1)),int(match.group(2)))!=(number,year):
        raise ProvincialCoverageError(f"Cadiz BOP {number}: numero/año no verificados")
    # Full edition PDF and independent issue date encoded by the Diputacion.
    issue_pdf=[]
    sum_pdf=[]
    for a in soup.select("a[href]"):
        raw=a.get("href","")
        url=urljoin(HOME,raw)
        label=a.get_text(" ",strip=True)
        if label=="Boletín PDF" and validate_full_pdf(url):
            issue_pdf.append(url)
        elif label=="Sumario PDF":
            sum_pdf.append(url)
    if len(issue_pdf)!=1 or len(sum_pdf)!=1:
        raise ProvincialCoverageError(f"Cadiz BOP {number}: PDFs del indice/boletin no identificados")
    pdf=issue_pdf[0]
    pm=PDF_RE.fullmatch(urlsplit(pdf).path.rsplit("/",1)[-1])
    sm=SUM_RE.fullmatch(urlsplit(sum_pdf[0]).path.rsplit("/",1)[-1])
    if not pm or not sm or (pm.group(1),pm.group(2),pm.group(3),pm.group(4))!=(
        sm.group(1),sm.group(2),sm.group(3),sm.group(4)):
        raise ProvincialCoverageError(f"Cadiz BOP {number}: indice y boletin no corresponden")
    if int(pm.group(1))!=number:
        raise ProvincialCoverageError(f"Cadiz BOP {number}: nombre PDF de otra edicion")
    day=date(2000+int(pm.group(4)),int(pm.group(3)),int(pm.group(2)))
    if day.year!=year:
        raise ProvincialCoverageError(f"Cadiz BOP {number}: año fecha incorrecto")
    stamp=soup.select_one("p.fecha")
    if stamp is None:
        raise ProvincialCoverageError(f"Cadiz BOP {number}: cabecera sin fecha")
    official_day=parse_web_date(stamp.get_text(" ",strip=True))
    if official_day!=day:
        raise ProvincialCoverageError(f"Cadiz BOP {number}: fecha HTML difiere del PDF oficial")
    # Only read the article body between edition h2 and calendar h2.
    records=[]
    category=None
    finished=False
    for el in heading.find_all_next(["h2","h3","p"]):
        if el.name=="h2":
            finished=True
            if "Calendario de boletines" not in el.get_text(" ",strip=True):
                raise ProvincialCoverageError(f"Cadiz BOP {number}: contenido no reconocido")
            break
        if el.name=="h3":
            category=el.get_text(" ",strip=True)
            continue
        a=el.select_one('a[href*="/export/sites/default/.boletines_pdf/"]')
        if a is None:continue
        if not category:
            raise ProvincialCoverageError(f"Cadiz BOP {number}: anuncio sin seccion")
        full=a.get_text(" ",strip=True)
        code=ID_RE.match(full)
        agency_cell=a.select_one("strong, b")
        agency=agency_cell.get_text(" ",strip=True) if agency_cell else ""
        # Keep the primary sender separately, while preserving the complete
        # official bulletin summary as title for reliable candidate screening.
        agency=ID_RE.sub("",agency).strip(" .-\t")
        original=urljoin(HOME,a.get("href",""))
        if not code and ANNUL_RE.match(full) and validate_doc(original) and urlsplit(original).path==urlsplit(pdf).path.replace("/.boletines_pdf/","/export/sites/default/.boletines_pdf/",1):
            continue
        if not code or not agency or not validate_doc(original):
            raise ProvincialCoverageError(f"Cadiz BOP {number}: anuncio sin ID, organismo o PDF: {full[:90]!r} {a.get('href','')[-70:]}")
        if urlsplit(original).path!=urlsplit(pdf).path.replace("/.boletines_pdf/","/export/sites/default/.boletines_pdf/",1):
            raise ProvincialCoverageError(f"Cadiz BOP {number}: enlace a PDF de otro boletin")
        ident=f"CA-{year}-{code.group(1)}{code.group(2)}".replace("CA-"+str(year)+"-0","CA-"+str(year)+"-0")
        if not re.fullmatch(r"CA-\d{4}-\d{4,7}",ident):
            raise ProvincialCoverageError(f"Cadiz BOP {number}: referencia irregular {ident}")
        title=full[code.end():].strip(" .-\t")
        if not title or agency.casefold() not in title.casefold():
            # Some sources trim the first emitter from the header.
            title=full
        records.append({
            "id":ident,"title":title,"entity":agency,
            "url":original,"section":category,
        })
    if not finished or not records:
        raise ProvincialCoverageError(f"Cadiz BOP {number}: falta indice oficial de anuncios")
    if len({x["id"] for x in records})!=len(records):
        raise ProvincialCoverageError(f"Cadiz BOP {number}: anuncio duplicado")
    candidates=[]
    for rec in records:
        kind=classify(rec["title"])
        if kind is None:continue
        candidates.append({
           "id":rec["id"],"province":PROVINCE,"title":rec["title"],
           "entity":rec["entity"],"date":day.strftime("%d/%m/%Y"),
           "bulletin":str(number),"type":kind,"url":rec["url"],
        })
    return {"number":number,"date":day,"count":len(records),"candidates":candidates,
            "sections":list(dict.fromkeys(x["section"] for x in records)),
            "pdf":pdf}

def scan_issue(number:int,year:int,session_factory=official_session)->dict:
    session=session_factory()
    try:
        url=f"{HOME}boletin/Boletin-numero-{number}-del-ano-{year}/"
        data=parse_issue(get(session,url).text,year,number)
        check_pdf(session,data["pdf"])
        return data
    finally:session.close()

def audit(days:int=30,today:date|None=None,scanner=scan_issue,session_factory=official_session)->dict:
    if days!=30:raise ProvincialCoverageError("Cadiz: se exige historial de 30 dias")
    end=today or date.today()
    start=end-timedelta(days=29)
    s=session_factory()
    try:
        homepage=get(s,HOME).text
        latest,all_issues=available_issues(homepage,end)
        published=calendar_dates(homepage)
    finally:s.close()
    if set(published)!=set(all_issues):
        raise ProvincialCoverageError("Cadiz: calendario y enlaces de ediciones no corresponden")
    year=published[latest].year
    if year!=end.year and tail_gap(published[latest],end)>4:
        raise ProvincialCoverageError(f"Cadiz: portada sin boletines desde {published[latest]}")
    # La portada solo muestra el año en curso: en enero la ventana empieza el
    # 1 de enero y el límite inferior lo prueba el BOP número 1.
    year_start=start.year<end.year and not any(d.year<end.year for d in published.values())
    if year_start:start=date(end.year,1,1)
    minimum=max(1,15*((end-start).days+1)//30)
    # Derive the entire 30-day interval from the Diputacion's dated calendar.
    # Include its last preceding edition to verify the exact lower boundary.
    within=sorted(n for n,d in published.items() if start<=d<=end)
    previous=sorted(n for n,d in published.items() if d<start)
    if ((not previous and not (year_start and within and within[0]==1))
        or len(within)<minimum or within[-1]!=latest):
        raise ProvincialCoverageError("Cadiz: calendario no cubre los 30 dias")
    to_check=previous[-1:]+within
    if to_check!=list(range(to_check[0],latest+1)):
        raise ProvincialCoverageError("Cadiz: el calendario omite ediciones intermedias")
    def checked(number):
        try:return scanner(number,year),None
        except (ProvincialCoverageError,requests.RequestException,ValueError) as ex:
            return None,str(ex)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(checked,to_check))
    errors=[]
    all_rows=[]
    for number,(issue,error) in zip(to_check,results):
        if error:
            errors.append(f"{number}: {error}")
            print(f"Cadiz BOP {number}: ERROR {error}",flush=True)
            continue
        if (issue is None or issue["number"]!=number
            or issue["date"]!=published[number]
            or issue["count"]<len(issue["candidates"])):
            raise ProvincialCoverageError(f"Cadiz: BOP {number} incoherente")
        all_rows.append(issue)
        print(f"Cadiz BOP {number} {issue['date']}: {issue['count']} anuncios, "
              f"{len(issue['candidates'])} candidatas",flush=True)
    if errors:
        raise ProvincialCoverageError("Cadiz: BOPs sin verificar: "+" | ".join(errors))
    if not all_rows or all_rows[-1]["number"]!=latest:
        raise ProvincialCoverageError("Cadiz: no coincide con ultima edicion")
    if not year_start and not any(x["date"]<start for x in all_rows):
        raise ProvincialCoverageError("Cadiz: no se ha probado el limite anterior de 30 dias")
    chosen=[x for x in all_rows if start<=x["date"]<=end]
    if len(chosen)<minimum or chosen[-1]["number"]!=latest:
        raise ProvincialCoverageError("Cadiz: faltan boletines en los ultimos 30 dias")
    if any(a["date"]>=b["date"] for a,b in zip(chosen,chosen[1:])):
        raise ProvincialCoverageError("Cadiz: boletines en fecha incorrecta o duplicada")
    if any(b["number"]!=a["number"]+1 for a,b in zip(chosen,chosen[1:])):
        raise ProvincialCoverageError("Cadiz: numeracion BOP incompleta")
    nums={x["number"] for x in chosen}
    if nums!={n for n in all_issues if min(nums)<=n<=latest}:
        raise ProvincialCoverageError("Cadiz: no coinciden boletines con calendario")
    found=[n for x in chosen for n in x["candidates"]]
    if not found or len({n["id"] for n in found})!=len(found):
        raise ProvincialCoverageError("Cadiz: convocatorias vacias o repetidas")
    found.sort(key=lambda r:(datetime.strptime(r["date"],"%d/%m/%Y"),r["id"]),reverse=True)
    total=sum(x["count"] for x in chosen)
    pubdays={x["date"].isoformat() for x in chosen}
    absent=[(start+timedelta(days=i)).isoformat() for i in range((end-start).days+1)
            if (start+timedelta(days=i)).isoformat() not in pubdays]
    return {"schemaVersion":1,"source":HOME,"province":PROVINCE,
      "lastCheckedUTC":datetime.now(timezone.utc).isoformat(),
      "coverage":{"complete":True,"status":"complete",
        "bulletin":str(latest),"announcementsRead":total,
        "opportunities":len(found),"pagesVisited":len(chosen)},
      "historyCoverage":{"complete":True,"rangeStart":start.isoformat(),
         "rangeEnd":end.isoformat(),"issuesRead":len(chosen),
         "announcementsRead":total,"opportunities":len(found),
         "pagesVisited":len(chosen),
         "bulletins":[str(x["number"]) for x in chosen],
         "publicationDates":[x["date"].isoformat() for x in chosen],
         "nonPublicationDates":absent,
         "sectionsRead":sorted({s for x in chosen for s in x["sections"]})},
      "notices":found}

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--days",type=int,default=30)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    feed=audit(args.days)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(feed,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"CADIZ OK {feed['historyCoverage']['issuesRead']} boletines "
          f"{feed['coverage']['announcementsRead']} anuncios "
          f"{len(feed['notices'])} candidatas",flush=True)
