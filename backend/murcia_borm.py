#!/usr/bin/env python3
"""BORM Murcia: 30 days of official 2026 open-data indexes, with original PDF checks.

The BORM is both the regional and provincial publication in the uniprovincial
Región de Murcia. Never publish or bundle partial or outdated official data.
"""
from __future__ import annotations
from collections import defaultdict
from datetime import date,datetime,timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit
from pathlib import Path
import argparse,json,re,requests,time,threading
from clm_common import employment,publish_audit,write_output,invalid,numbering_ok
from provincial_common import ProvincialCoverageError

SOURCE="https://transparencia.carm.es/rest-services/services/restFile/BORMIndice.json"
ORIGINAL="https://www.borm.es/"
PORTAL="https://www.borm.es/services/"   # servicios públicos que usa la propia web del BORM
PROVINCE="Región de Murcia (BORM)"
ID_RE=re.compile(r"^[0-9]{1,8}$")
NPE_RE=re.compile(r"^A-(\d{2})(\d{2})(\d{2})-(\d{1,8})$")
PDF_RE=re.compile(r"^/services/anuncio/([0-9]{5,9})/pdf$")
TLS=threading.local()
# Pausa entre consultas a www.borm.es: el 1/1/2027, tras un centenar seguidas desde
# GitHub, el portal dejó de servir y contestó con redirecciones 302.
PAUSE=1.0
def redirect_host(r):
    """Sede a la que redirige una respuesta 3xx, para el registro (nunca se sigue)."""
    return urlsplit(r.headers.get("Location","")).hostname or "la misma sede"
def session():
    if not hasattr(TLS,"client"):
        s=requests.Session()
        s.headers.update({"User-Agent":"Mozilla/5.0 (compatible; OpoAlert official open data audit)",
                           "Accept-Language":"es-ES,es;q=0.9"})
        TLS.client=s
    return TLS.client

def get_index(today=None):
    # El índice abierto solo trae el año en curso y el 1 de enero está vacío («[]»):
    # en el primer trimestre no vale el mínimo de registros de un año avanzado. La
    # cobertura de los 30 días la comprueba siempre parse_index.
    new_year=(today or date.today()).month<=3
    min_bytes,min_rows=(2,0) if new_year else (100_000,1000)
    try:
        r=session().get(SOURCE,timeout=(12,90),allow_redirects=False)
        if (r.status_code!=200 or r.url!=SOURCE or len(r.content)<min_bytes
            or len(r.content)>45_000_000 or "json" not in r.headers.get("Content-Type","").lower()):
            invalid(f"Murcia: índice BORM oficial inaccesible, HTTP {r.status_code} o contenido incorrecto")
        obj=r.json()
        if not isinstance(obj,list) or len(obj)<min_rows or any(not isinstance(x,list) or len(x)!=21 for x in obj):
            invalid("Murcia: índice oficial incompleto o columnas modificadas")
        return obj
    except (requests.RequestException,ValueError) as ex:
        invalid("Murcia: no pudo leerse el índice oficial "+str(ex)[:180])

def portal(path):
    """JSON de los servicios públicos de www.borm.es."""
    url=PORTAL+path;error=None
    time.sleep(PAUSE)
    for attempt in range(3):
        try:
            r=session().get(url,timeout=(12,60),allow_redirects=False,headers={"Accept":"application/json"})
            if r.status_code==200 and "json" in r.headers.get("Content-Type","").lower():return r.json()
            if 300<=r.status_code<400:
                invalid(f"Murcia: el portal del BORM redirige {url} a {redirect_host(r)} (HTTP {r.status_code}); no se insiste")
            error=f"HTTP {r.status_code}"
        except ProvincialCoverageError:raise
        except (requests.RequestException,ValueError) as ex:error=str(ex)[:150]
        time.sleep(2*(attempt+1))
    invalid(f"Murcia: servicio oficial del BORM no disponible {url}: {error}")

def portal_rows(summary,day,number):
    """Anuncios de un sumario del portal con las columnas del índice abierto."""
    stamp=day.strftime("%d-%m-%Y")
    items=summary.get("anunciosBoletin") if isinstance(summary,dict) else None
    if (not isinstance(items,list) or not items or summary.get("fechaPublicacion")!=stamp
        or summary.get("ano")!=day.year or summary.get("numero")!=number):
        invalid(f"Murcia {day}: sumario oficial incoherente")
    rows=[]
    for a in items:
        if a.get("ano")!=day.year or a.get("fechaPublicacion")!=stamp or a.get("numeroBoletin")!=number:
            invalid(f"Murcia {day}: anuncio de otro boletín en el sumario {a.get('numero')}")
        entity=" - ".join(x for x in (str(a.get("anunciante") or "").strip(),str(a.get("subAnunciante") or "").strip()) if x)
        row=[None]*21
        row[:10]=["BOLETIN",a.get("numero"),a.get("id"),number,day.strftime("%Y-%m-%d 00:00:00"),
                  a.get("sumario"),None,None,None,entity]
        row[16]=f"A-{day.strftime('%d%m%y')}-{a.get('numero')}"
        row[17]=f"https://www.borm.es/#/home/anuncio/{stamp}/{a.get('numero')}"
        row[18]=f"https://www.borm.es/services/anuncio/{a.get('id')}/pdf"
        rows.append(row)
    return rows

def previous_year_rows(start,end):
    """Boletines y suplementos del año anterior dentro de la ventana (solo en enero).

    El índice abierto los retira el 1 de enero; el calendario y los sumarios del
    portal oficial traen los mismos anuncios, números y PDF (comprobado el 1/1/2027
    con los 735 anuncios de diciembre de 2026).
    """
    zone=ZoneInfo("Europe/Madrid")
    stamps=portal("boletin/fechas")
    try:days=sorted({datetime.fromtimestamp(int(x)/1000,zone).date() for x in stamps})
    except (TypeError,ValueError):invalid("Murcia: calendario oficial del BORM ilegible")
    rows=[]
    for day in days:
        if not start<=day<=end or day.year!=start.year:continue
        stamp=day.strftime("%d-%m-%Y")
        summary=portal(f"boletin/fecha/{stamp}/sumario")
        rows+=portal_rows(summary,day,summary.get("numero") if isinstance(summary,dict) else None)
        extras=portal(f"suplemento/fecha/{stamp}")
        if not isinstance(extras,list):invalid(f"Murcia {day}: lista de suplementos ilegible")
        for extra in extras:
            rows+=portal_rows(portal(f"suplemento/{stamp}/{extra.get('numero')}/sumario"),day,extra.get("numero"))
    print(f"MURCIA: {len(rows)} anuncios de {start.year} leídos del portal oficial del BORM",flush=True)
    return rows

def opening_kind(title):
    """Keep new hiring opportunities; discard resolutions about past phases."""
    t=" ".join(title.casefold().split())
    rejects=(
        "se nombra", "se procede al nombramiento", "se resuelve el",
        "resolución definitiva de", "relación definitiva de", "relación provisional de",
        "se aprueba la relación", "se aprueba la inclusión", "se aprueban las listas",
        "trámite de audiencia", "se modifica la fecha", "fecha prevista para la realización",
        "fecha de examen", "designación de tribunal", "composición del tribunal",
        "se declara desierto", "se hace público el resultado", "publica el resultado",
        "convocatoria de junta general", "convocatoria asamblea",
    )
    if any(w in t for w in rejects):return None
    return employment(title)

def index_start(records,today):
    """Primer día de la ventana que el índice oficial permite auditar.

    El índice abierto solo trae el año en curso: en enero la ventana de 30
    días empieza el 1 de enero en lugar de inventar o arrastrar diciembre.
    """
    start=today-timedelta(days=29)
    if start.year<today.year and not any(isinstance(r[4],str) and r[4][:4]==str(start.year) for r in records):
        return date(today.year,1,1)
    return start

def split_extraordinary(sequence):
    """Separa ordinarios y extraordinarios: el índice los marca a todos como BOLETIN.

    Los ordinarios de un año siguen la numeración del día anterior; un número
    muy por debajo del último ordinario de ese año es un extraordinario
    (llevan su propia serie: 1, 2...).
    """
    main,extra=[],[]
    for day,number in sequence:
        last=next((n for d,n in reversed(main) if d.year==day.year),None)
        if last is not None and number<last-5:extra.append((day,number))
        else:main.append((day,number))
    # El primer día de la ventana puede ser un extraordinario: si el siguiente
    # ordinario del mismo año lleva un número muy superior, moverlo.
    if len(main)>1 and main[0][0].year==main[1][0].year and main[1][1]>main[0][1]+5:
        extra.insert(0,main.pop(0))
    return main,sorted(extra)

def parse_index(records,today):
    start=index_start(records,today)
    # En enero la ventana es más corta: los mínimos se ajustan a sus días.
    share=((today-start).days+1)/30
    by_issue=defaultdict(list)
    unique=set()
    year_all=[]
    for row in records:
        if not isinstance(row[4],str):
            invalid("Murcia: fecha de índice no válida")
        try:day=datetime.strptime(row[4],"%Y-%m-%d %H:%M:%S").date()
        except ValueError:invalid("Murcia: fecha de boletín mal formada")
        if day<=today:year_all.append(day)
        if day<start or day>today:continue
        kind,annid,digital,number,rawdate,title,administration,section,apartado,entity=row[:10]
        npe,pdf,html=row[16],row[18],row[17]
        if kind not in ("BOLETIN","SUPLEMENTO","EXTRAORDINARIO"):
            invalid(f"Murcia: clase de publicación no reconocida {kind!r}")
        m=NPE_RE.fullmatch(str(npe));p=urlsplit(str(pdf))
        agency=" ".join(str(entity or administration or "").split())
        title=" ".join(str(title or "").split())
        original=f"https://www.borm.es/services/anuncio/{digital}/pdf"
        notice_url=f"https://www.borm.es/#/home/anuncio/{day.strftime('%d-%m-%Y')}/{annid}"
        if (not ID_RE.fullmatch(str(annid)) or not ID_RE.fullmatch(str(digital))
            or not str(number).isdigit() or not (1<=int(number)<=366)
            or not title or not agency or len(title)>2800 or len(agency)>500
            or not m or m[1]+m[2]+m[3]!=day.strftime("%d%m%y")
            or int(m[4])!=int(annid)
            or p.scheme!="https" or p.hostname!="www.borm.es" or p.port is not None
            or p.username or p.query or p.fragment or not PDF_RE.fullmatch(p.path)
            or original!=str(pdf) or str(html)!=notice_url):
            invalid(f"Murcia {day}: documento oficial o NPE incoherente ({str(npe)[:70]})")
        key=f"MU-{day.year}-{annid}"
        if key in unique:invalid(f"Murcia: código de anuncio repetido {key}")
        unique.add(key)
        role=opening_kind(title)
        if role:
            by_issue[(day,int(number))].append({"id":key,"province":PROVINCE,"title":title,
                "entity":agency,"date":day.strftime("%d/%m/%Y"),"bulletin":str(int(number)),
                "type":role,"url":pdf})
        # Count every official publication, not just candidate notices.
        by_issue[(day,int(number))].append(None)
    if not year_all or (today-max(year_all)).days>3:
        invalid(f"Murcia: índice público no llega al día auditado {today}")
    if len(unique)<250*share or len(by_issue)<17*share:
        invalid(f"Murcia: histórico sin suficiente cobertura, {len(unique)} anuncios / {len(by_issue)} ediciones")
    sequence=sorted(by_issue)
    main_issues,extra_issues=split_extraordinary(sequence)
    if not numbering_ok(main_issues):
        invalid("Murcia: falta algún número consecutivo del BORM ordinario")
    # Las ediciones extraordinarias llevan numeración propia (1, 2...) y son pocas al mes.
    if len(extra_issues)>6 or len({n for _,n in extra_issues})!=len(extra_issues):
        invalid(f"Murcia: ediciones extraordinarias no identificadas {extra_issues}")
    if len(main_issues)<17*share:invalid("Murcia: falta un boletín ordinario")
    issues=[]
    for day,number in sequence:
        all_items=by_issue[(day,number)]
        notices=[x for x in all_items if x is not None]
        read=sum(x is None for x in all_items)
        if read==0 or len(notices)>read:invalid("Murcia: sumario desajustado")
        label=str(number)+("E" if (day,number) in extra_issues else "")
        for notice in notices:notice["bulletin"]=label
        issues.append({"day":day,"number":label,
            "read":read,"notices":notices})
    if issues[0]["day"]>start+timedelta(days=3) or (today-issues[-1]["day"]).days>3:
        invalid("Murcia: faltan los primeros o últimos BORM de los 30 días")
    return issues

def assert_pdf(url):
    u=urlsplit(url)
    if (u.scheme!="https" or u.hostname!="www.borm.es" or
        not PDF_RE.fullmatch(u.path) or u.query or u.fragment):
        invalid("Murcia: PDF de sede ajena")
    try:
        r=session().get(url,timeout=(10,24),stream=True,allow_redirects=False,
                        headers={"Range":"bytes=0-128"})
        if 300<=r.status_code<400:
            invalid(f"Murcia: el portal del BORM redirige {url} a {redirect_host(r)} (HTTP {r.status_code})")
        if r.status_code not in (200,206) or not r.headers.get("Content-Type","").lower().startswith("application/pdf"):
            invalid(f"Murcia: PDF original no accesible ({r.status_code}): {url}")
        prefix=b""
        for chunk in r.iter_content(180):
            prefix+=chunk
            if len(prefix)>=5:break
        r.close()
        if not prefix.startswith(b"%PDF-"):invalid(f"Murcia: documento no es PDF: {url}")
    except requests.RequestException as ex:invalid(f"Murcia: error al verificar PDF {url}: {ex}")

def audit(today=None,verify_pdf=True):
    end=today or date.today()
    records=get_index(end)
    first=end-timedelta(days=29)
    if first.year<end.year and not any(isinstance(r[4],str) and r[4][:4]==str(first.year) for r in records):
        records=previous_year_rows(first,end)+records
    issues=parse_index(records,end)
    for i,issue in enumerate(issues,1):
        for note in issue["notices"]:
            if verify_pdf:
                assert_pdf(note["url"])
                # Avoid overloading BORM public services while verifying original documents.
                time.sleep(PAUSE)
        print(f"MURCIA BORM {issue['day']} n.º {issue['number']}: "
              f"{issue['read']} anuncios, {len(issue['notices'])} candidatas (edición {i}/{len(issues)})",flush=True)
    start=index_start(records,end)
    return publish_audit(SOURCE,PROVINCE,issues,today=end,
                         start=start if start!=end-timedelta(days=29) else None)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--skip-pdf",action="store_true",help="Local diagnostics only; never publish as verified")
    args=p.parse_args()
    report=audit(verify_pdf=not args.skip_pdf)
    if args.skip_pdf:
        print("MURCIA SIN VALIDAR: prueba sin autenticar PDFs; no se publica",flush=True)
    else:
        write_output(args.output,report)
