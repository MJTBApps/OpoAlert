"""Buscador público oficial del BOP de Almería (https://app.dipalme.org/bop/publico.zul).

La hemeroteca Pandora de la Diputación a veces se queda atrás: el 28/12/2026 acababa en
el BOP 244 (21/12) mientras el buscador ya tenía el 245 (22/12), el 246 (23/12) y el 247
(28/12). Aquí se leen, día a día, los boletines que aún no están en la hemeroteca.

Es una aplicación ZK: tras abrir la página se envían los mismos sucesos que el navegador
(cargar, cambiar la fecha y pulsar «Buscar»). Cada fila trae boletín, fecha, organismo,
título y número de edicto, y la lista dice su total. Si algo no cuadra, falla la lectura.
"""
from __future__ import annotations
from datetime import date,datetime,timedelta,timezone
from html import unescape
import json
import re
from zoneinfo import ZoneInfo
import requests
from provincial_common import ProvincialCoverageError

BASE="https://app.dipalme.org/bop/"
PUBLIC=BASE+"publico.zul"
MAX_DAYS=15
MADRID=ZoneInfo("Europe/Madrid")
JS_ESCAPE=re.compile(r"\\(x[0-9A-Fa-f]{2}|u[0-9A-Fa-f]{4}|.)",re.S)
LISTBOX=re.compile(r"\['zul\.sel\.Listbox','[^']+',\{([^{}]*)\}")
EMPTY="No se han encontrado datos para los parámetros indicados"

def fail(text:str)->ProvincialCoverageError:
    return ProvincialCoverageError(f"Almería (buscador oficial): {text}")

def js_text(raw:str)->str:
    def one(m):
        x=m.group(1)
        if x[0] in "xu" and len(x)>1:return chr(int(x[1:],16))
        return {"n":"\n","t":"\t","r":"\r"}.get(x,x)
    return JS_ESCAPE.sub(one,raw)

def request(s:requests.Session,method:str,url:str,**kw)->str:
    for i in range(3):
        try:
            r=s.request(method,url,timeout=(12,40),**kw)
        except requests.RequestException as ex:
            # Un suceso ZK no se repite: el servidor puede haberlo atendido ya.
            if i==2 or method!="GET":raise fail(f"error de conexión {ex}") from ex
            continue
        if r.status_code!=200 or not r.url.startswith(BASE):
            raise fail(f"HTTP {r.status_code} o página ajena")
        if not r.content or len(r.content)>8_000_000:
            raise fail("respuesta vacía o demasiado grande")
        r.encoding="utf-8"
        # Un error de su base de datos llega como aviso, con HTTP 200 y sin anuncios:
        # no puede confundirse con un día sin boletín.
        if re.search(r'\["(?:alert|obsolete)",',r.text):
            raise fail("aviso de error del portal")
        return r.text
    raise fail("error inesperado")

def one(pattern:str,text:str,what:str)->str:
    found=set(re.findall(pattern,text))
    if len(found)!=1:raise fail(f"{what} no reconocido")
    return found.pop()

def parse_rows(text:str,day:date)->tuple[int|None,list[dict]]:
    """(número de BOP, anuncios) de la respuesta; (None, []) si ese día no hubo boletín."""
    lists=[js_text(x) for x in LISTBOX.findall(text)]
    lists=[x for x in lists if EMPTY in x]
    if len(lists)!=1:raise fail(f"{day}: lista de anuncios no reconocida")
    m=re.search(r"_totalSize:(\d+)",lists[0])
    if m is None:raise fail(f"{day}: lista sin total")
    total=int(m.group(1))
    items=text.split("['zul.sel.Listitem',")[1:]
    if len(items)!=total:
        raise fail(f"{day}: {len(items)} filas de {total} anuncios")
    if total==0:return None,[]
    numbers,rows=set(),[]
    for item in items:
        values=re.findall(r"\bvalue:'((?:[^'\\]|\\.)*)'",item)
        bulletin=[x for x in values if re.fullmatch(r"\d{4}/\d{1,3}",x)]
        dates=[x for x in values if re.fullmatch(r"\d{2}/\d{2}/\d{4}",x)]
        codes=[x for x in values if re.fullmatch(r"\d{1,5}-\d{4}",x)]
        content=re.findall(r"\bcontent:'((?:[^'\\]|\\.)*)'",item)
        if dates!=[day.strftime("%d/%m/%Y")] or len(bulletin)!=1 or len(codes)!=1 or len(content)!=1:
            raise fail(f"{day}: fila con otra fecha o incompleta")
        year,number=map(int,bulletin[0].split("/"))
        code,code_year=map(int,codes[0].split("-"))
        if year!=day.year or code_year!=day.year or not 1<=number<=366:
            raise fail(f"{day}: boletín {bulletin[0]} o edicto {codes[0]} de otro año")
        head=js_text(content[0])
        def part(css:str)->str:
            found=re.findall(rf"<span class='{css}'>(.*?)</span>",head,re.S)
            return re.sub(r"\s+"," ",unescape(re.sub(r"<[^>]+>"," ",found[0]))).strip() if len(found)==1 else ""
        title,agency=part("resumen"),part("linea1")
        if not title:raise fail(f"{day}: edicto {code} sin título")
        numbers.add(number)
        rows.append({"code":code,"title":title,"agency":agency})
    if len(numbers)!=1 or len({x["code"] for x in rows})!=len(rows):
        raise fail(f"{day}: varios boletines o edictos repetidos")
    return numbers.pop(),rows

def latest_issue(form:str)->tuple[int,int]:
    """(año, número) del último boletín, que el buscador muestra al abrirse."""
    year,number=one(r"\bvalue:'(\d{4}/\d{1,3})'",form,"último boletín").split("/")
    return int(year),int(number)

def read_day(day:date,s:requests.Session)->tuple[int|None,list[dict],tuple[int,int]]:
    request(s,"GET",PUBLIC)
    page=request(s,"GET",BASE+"publicoValidar.zul",params={"protocolo":"https","urlInicial":PUBLIC})
    desktop=one(r"\{dt:'(\w+)'",page,"escritorio")
    window=one(r"'echo2','\[\{\$u:\\'(\w+)\\'\},\"onAfterComposeNinguna\"\]'",page,"arranque")
    sid=0
    def send(uuid:str,command:str,data:dict,internal:bool=False)->str:
        nonlocal sid
        sid+=1
        body={"dtid":desktop,"cmd_0":command,"uuid_0":uuid,"data_0":json.dumps(data)}
        if internal:body["opt_0"]="i"
        return request(s,"POST",BASE+"zkau",data=body,headers={"ZK-SID":str(sid)})
    form=send(window,"echo",{"":["onAfterComposeNinguna"]},True)
    datebox=one(r"\['zul\.db\.Datebox','(\w+)',\{format:'dd/MM/yyyy',id:'componente',",form,"campo de fecha")
    button=one(r"\['zul\.wgt\.Toolbarbutton','(\w+)',\{id:'toolbarbuttonConsultaBuscar',",form,"botón Buscar")
    # El navegador envía la medianoche de Madrid expresada en UTC.
    moment=datetime(day.year,day.month,day.day,tzinfo=MADRID).astimezone(timezone.utc)
    stamp=f"$z!t#d:{moment.year}.{moment.month}.{moment.day}.{moment.hour}.0.0.0"
    send(datebox,"onChange",{"value":stamp,"start":10})
    send(button,"onClick",{"pageX":0,"pageY":0,"which":1,"x":0,"y":0})
    answer=send(button,"echo",{"":["onClickToolbarbuttonConsultaBuscar"]},True)
    return *parse_rows(answer,day),latest_issue(form)

def missing_issues(last:date,end:date,session_factory,reader=read_day)->list[dict]:
    """Boletines publicados después de `last` (el último de la hemeroteca) hasta `end`."""
    days=(end-last).days
    if not 1<=days<=MAX_DAYS:
        raise fail(f"la hemeroteca lleva {days} días sin boletines nuevos")
    issues,latest=[],None
    for i in range(1,days+1):
        day=last+timedelta(days=i)
        for attempt in range(3):
            s=session_factory()
            try:
                number,rows,latest=reader(day,s)
                break
            except ProvincialCoverageError as ex:
                if attempt==2:raise
                print(f"Almería {day}: se repite la consulta ({ex})",flush=True)
            finally:s.close()
        if number is None:continue
        print(f"Almería {day}: BOP {number} leído en el buscador oficial "
              f"(aún no está en la hemeroteca) · {len(rows)} edictos",flush=True)
        issues.append({"date":day,"number":number,"rows":rows})
    if issues and latest!=(issues[-1]["date"].year,issues[-1]["number"]):
        raise fail(f"el último boletín es {latest} y se ha leído hasta el {issues[-1]['number']}")
    return issues
