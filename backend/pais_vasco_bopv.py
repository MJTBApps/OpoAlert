#!/usr/bin/env python3
"""30-day official Euskadi BOPV REST archive with original signed PDF validation."""
from __future__ import annotations
import argparse,re,requests,threading
from datetime import date,datetime,timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
from huecos import tail_gap
from clm_common import employment,publish_audit,write_output,invalid,numbering_ok
from provincial_common import ProvincialCoverageError
SOURCE="https://api.euskadi.eus/bopv/administrative-acts"
PROVINCE="País Vasco (BOPV)"
PDF_RE=re.compile(r"^/bopv2/datos/(\d{4})/(\d{2})/(\d{7})a\.pdf$",re.I)
ID_RE=re.compile(r"^(\d{4})/(\d{1,2})/(\d{1,6})$")
LOCAL=ZoneInfo("Europe/Madrid")
S=threading.local()
def session():
 if not hasattr(S,"client"):
  q=requests.Session()
  q.headers.update({"User-Agent":"Mozilla/5.0 (compatible; OpoAlert official bulletin reader)","Accept-Language":"es-ES,es;q=0.9"})
  S.client=q
 return S.client
def month_data(year,month,current=False):
 url=f"{SOURCE}/{year}/{month}?itemsOfPage=500&currentPage=1&lang=SPANISH"
 try:
  r=session().get(url,timeout=(15,70),allow_redirects=False)
  if r.status_code!=200 or r.url!=url or (len(r.content)<180 and not current) or len(r.content)>15_000_000:
   invalid(f"BOPV: HTTP {r.status_code} o respuesta inválida para {month}")
  j=r.json()
  # Mes en curso sin boletines todavía: la API no trae «items».
  if current and isinstance(j,dict) and j.get("totalItems")==0 and j.get("totalPages")==0:
   print("BOPV MES",month,"sin boletines todavía",flush=True)
   return []
  if not isinstance(j,dict) or not isinstance(j.get("items"),list) or not isinstance(j.get("totalItems"),int):
   invalid("BOPV: estructura API distinta")
  if (j["totalItems"]!=len(j["items"]) or j.get("totalPages")!=1 or
      j.get("itemsOfPage")!=len(j["items"]) or j.get("currentPage")!=1):
   invalid(f"BOPV: índice incompleto, total {j.get('totalItems')}, recibido {len(j['items'])}")
  # Solo los meses completos; el mes en curso tiene los boletines publicados hasta hoy.
  if len(j["items"])<150 and not current:invalid("BOPV: hemeroteca mensual inesperadamente corta")
  print("BOPV MES",month,"anuncios",len(j["items"]),flush=True)
  return j["items"]
 except (requests.RequestException,ValueError) as e:invalid(f"BOPV: error de API oficial {e}")
def read_data(records,start,end):
 grouped={}
 seen=set()
 for row in records:
  if not isinstance(row,dict):invalid("BOPV: datos API no son registros")
  ident=str(row.get("id",""));match=ID_RE.fullmatch(ident)
  if not match or not isinstance(row.get("publishDate"),str):
   invalid("BOPV: código o fecha sin verificar")
  try:day=datetime.fromisoformat(row["publishDate"].replace("Z","+00:00")).astimezone(LOCAL).date()
  except Exception:invalid("BOPV: marca temporal incorrecta")
  if day<start or day>end:continue
  month=int(match[2]);num=int(match[3])
  if int(match[1])!=day.year or month!=day.month or not (1<=num<=999999):
   invalid(f"BOPV: número fuera del mes {ident} {day}")
  number=str(row.get("numBulletin",""))
  if not number.isdigit() or int(number)>366 or int(number)<1:
   invalid("BOPV: número de edición incorrecto")
  title=" ".join(str(row.get("name") or "").split())
  agency=" ".join(str(row.get("department") or row.get("issuingBody") or "").split())
  if not title or not agency or len(title)>2800 or len(agency)>500:
   invalid("BOPV: título/emisor vacío")
  files=row.get("downloadable",[])
  originals=[o["url"] for o in files if isinstance(o,dict) and str(o.get("format","")).lower()=="pdf" and "url" in o]
  if len(originals)!=1:invalid(f"BOPV: PDF no identificado {ident}")
  url=originals[0];u=urlsplit(url);pm=PDF_RE.fullmatch(u.path)
  if (u.scheme!="https" or u.hostname!="www.euskadi.eus" or u.port not in (None,443)
      or u.username or u.fragment or u.query or not pm or int(pm[1])!=day.year
      or int(pm[2])!=day.month or int(pm[3][-5:])!=num):
   invalid(f"BOPV: PDF no pertenece al anuncio {ident}: {url}")
  if ident in seen:invalid(f"BOPV: documento duplicado {ident}")
  seen.add(ident)
  key=(day,int(number))
  if key not in grouped:grouped[key]={"day":day,"number":number,"read":0,"notices":[]}
  grouped[key]["read"]+=1
  kind=employment(title)
  if kind:
   grouped[key]["notices"].append({"id":f"PV-{day.year}-{num}","province":PROVINCE,"title":title,
    "entity":agency,"date":day.strftime("%d/%m/%Y"),"bulletin":number,
    "type":kind,"url":url})
 if not grouped:invalid("BOPV: sin boletines en 30 días")
 issues=[grouped[k] for k in sorted(grouped)]
 nums=[int(x["number"]) for x in issues]
 if len(issues)<15 or not numbering_ok([(x["day"],int(x["number"])) for x in issues]):
  invalid(f"BOPV: numeración ordinaria discontinua {nums}")
 return issues
def verify_pdf(url):
 u=urlsplit(url)
 if u.scheme!="https" or u.hostname!="www.euskadi.eus" or not PDF_RE.fullmatch(u.path):
  invalid("BOPV: documento fuera de sitio oficial")
 try:
  r=session().get(url,timeout=(12,35),stream=True,headers={"Range":"bytes=0-120"},allow_redirects=False)
  if r.status_code not in (200,206):invalid(f"BOPV PDF HTTP {r.status_code}: {url}")
  data=b""
  for block in r.iter_content(140):
   data+=block
   if len(data)>=5:break
  good=data.startswith(b"%PDF-")
  r.close()
  if not good:invalid("BOPV: archivo PDF no auténtico")
 except requests.RequestException as e:invalid("BOPV: no se puede comprobar PDF "+str(e)[:200])
def summary_codes(day,number):
    """Códigos de los anuncios del sumario oficial del último boletín."""
    url="https://www.euskadi.eus/bopv2/datos/Ultimo.shtml"
    r=session().get(url,timeout=(12,34),allow_redirects=False)
    if r.status_code!=200:invalid(f"BOPV: sumario oficial HTTP {r.status_code}")
    html=r.content.decode("iso-8859-1")
    if f'"{day:%Y/%m}/s{day:%y}_{int(number):04d}.pdf"' not in html:
        invalid("BOPV: el sumario oficial no es el del boletín del RSS")
    return set(re.findall(rf'href="{day:%Y/%m}/(\d{{7}})a\.shtml"',html))
def latest_rss(day,previous_number,previous=None):
    """Use the official RSS only for today's issue if OpenData REST is a day behind."""
    rss="https://www.euskadi.eus/bopv2/datos/Ultimo.xml"
    try:
        r=session().get(rss,timeout=(12,34),allow_redirects=False)
        if r.status_code!=200 or len(r.content)<800 or len(r.content)>600000:
            invalid(f"BOPV: RSS incompleto, HTTP {r.status_code}")
        root=ET.fromstring(r.content)
        channel=root.find("channel")
        title=(channel.findtext("title") if channel is not None else "") or ""
        mm=re.fullmatch(r"Bolet[ií]n N[º°.]?\s*(\d+),\s*fecha\s*(\d{2}/\d{2}/\d{4})",title,re.I)
        # Primera hora de la mañana: el RSS aún muestra el boletín anterior. El de hoy
        # se leerá en la siguiente ronda (la ventana admite que falte el último día).
        if mm and previous is not None and mm[2]==previous.strftime("%d/%m/%Y") and int(mm[1])==previous_number:
            return None
        # En enero la numeración vuelve a empezar en 1.
        if not mm or mm[2]!=day.strftime("%d/%m/%Y") or int(mm[1]) not in (previous_number+1,1):
            invalid("BOPV: RSS más reciente no coincide con el día o número oficial")
        number=mm[1]
        items=channel.findall("item")
        if not 1<=len(items)<=250:invalid("BOPV: índice RSS sin todos los anuncios")
        seen=set();notices=[]
        for item in items:
            caption=" ".join((item.findtext("title") or "").split())
            link=(item.findtext("link") or "").strip()
            item_date=(item.findtext("pubDate") or "").strip()
            u=urlsplit(link)
            linkmatch=re.fullmatch(r"/(?:y22-bopv|web01-bopv)/es/bopv2/datos/(\d{4})/(\d{2})/(\d{7})a\.shtml",u.path)
            if (not caption or len(caption)>2800 or item_date!=day.strftime("%Y-%m-%d")
                or u.scheme!="https" or u.hostname!="www.euskadi.eus" or not linkmatch
                or int(linkmatch[1])!=day.year or int(linkmatch[2])!=day.month or u.query or u.fragment):
                invalid("BOPV: el RSS incluye una publicación incompleta o ajena al boletín")
            code=linkmatch[3]
            if code in seen:invalid("BOPV: RSS con documento duplicado")
            seen.add(code)
            kind=employment(caption)
            if kind:
                pdf=f"https://www.euskadi.eus/bopv2/datos/{day:%Y/%m}/{code}a.pdf"
                verify_pdf(pdf)
                notices.append({"id":f"PV-{day.year}-{int(code[2:])}","province":PROVINCE,
                    "title":caption,"entity":"Emisor: consultar anuncio oficial (BOPV)",
                    "date":day.strftime("%d/%m/%Y"),"bulletin":number,
                    "type":kind,"url":pdf})
        # 28/12/2026: el boletín 247 solo tenía 4 anuncios. Uno tan corto se acepta si
        # el sumario oficial lleva exactamente los mismos.
        if len(items)<5 and summary_codes(day,number)!=seen:
            invalid("BOPV: índice RSS sin todos los anuncios del sumario oficial")
        print("BOPV RSS",day,number,"anuncios",len(items),"candidatas",len(notices),flush=True)
        return {"day":day,"number":number,"read":len(items),"notices":notices}
    except (requests.RequestException,ET.ParseError) as ex:
        invalid("BOPV: no se puede validar RSS oficial: "+str(ex)[:200])

def audit(today=None):
 end=today or date.today();start=end-timedelta(days=29)
 months=sorted({(start.year,start.month),(end.year,end.month)})
 data=[]
 for y,m in months:data.extend(month_data(y,m,(y,m)==(end.year,end.month)))
 issues=read_data(data,start,end)
 # The REST export can trail the daily BOPV by one day: verify the official RSS
 # publication and all its metadata instead of silently omitting the new issue.
 if issues[-1]["day"]<end:
  gap=tail_gap(issues[-1]["day"],end)
  if gap>3:invalid("BOPV: índice oficial atrasado más de tres días")
  # Fines de semana y festivos no hay BOPV: solo se exige el RSS de hoy en día laborable.
  if end.weekday()<5:
   try:
    latest=latest_rss(end,int(issues[-1]["number"]),issues[-1]["day"])
    if latest:issues.append(latest)
   except ProvincialCoverageError:
    if gap==1:raise
 checks=[n["url"] for issue in issues for n in issue["notices"]]
 with ThreadPoolExecutor(max_workers=5) as p:list(p.map(verify_pdf,checks))
 for x in issues:print("BOPV",x["day"],x["number"],"anuncios",x["read"],"candidatas",len(x["notices"]),flush=True)
 return publish_audit(SOURCE,PROVINCE,issues,today=end)
if __name__=="__main__":
 parser=argparse.ArgumentParser();parser.add_argument("--output",type=Path,required=True)
 a=parser.parse_args();write_output(a.output,audit())
