"""Bounded, metadata-only public clinical library harvest. Never activates clinical rules."""
import json,re,time,hashlib,datetime,urllib.request,urllib.parse,pathlib,concurrent.futures,unicodedata
from html.parser import HTMLParser
IMSS="https://www.imss.gob.mx/guias_practicaclinica?field_categoria_gs_value=All"
CEN="https://gpc.salud.gob.mx/DDIMBE/"
PRO="https://pronamsalud.csg.gob.mx/"
HOSTS={"www.imss.gob.mx","imss.gob.mx","gpc.salud.gob.mx","pronamsalud.csg.gob.mx"}
def allowed(url):
    p=urllib.parse.urlsplit(url)
    return p.scheme=="https" and p.hostname in HOSTS and not p.username and not p.password
class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not allowed(newurl): raise ValueError("redirect outside allowed hosts")
        return super().redirect_request(req,fp,code,msg,headers,newurl)
def fetch(url,limit=8_000_000):
    if not allowed(url): raise ValueError("outside approved hosts")
    with urllib.request.build_opener(Redirect()).open(urllib.request.Request(url,headers={"User-Agent":"BRUJULA-ALEXANDRIA/1.0 public clinical metadata index"}),timeout=9) as r:
        if not allowed(r.geturl()): raise ValueError("unexpected final host")
        data=r.read(limit+1)
        if len(data)>limit: raise ValueError("size limit")
        return data,r.geturl(),r.headers.get("Content-Type","")
class Links(HTMLParser):
    def __init__(self): super().__init__(convert_charrefs=True);self.events=[];self.current=None
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="a":
            self.current={"href":a.get("href",""),"text":"","title":a.get("title","")}
        elif tag=="img" and self.current is not None:
            self.current["text"]+=" "+a.get("alt","")
    def handle_data(self,data):
        if self.current is not None: self.current["text"]+=data
        else:
            if data.strip(): self.events.append(("text",data.strip()))
    def handle_endtag(self,tag):
        if tag=="a" and self.current is not None:
            self.current["text"]=" ".join(self.current["text"].split())
            self.events.append(("link",self.current));self.current=None
def links(html): p=Links();p.feed(html);return p.events
def official_url(base,href):
    u=urllib.parse.urljoin(base,href)
    if u.startswith("http://"): u="https://"+u[7:]
    u=urllib.parse.urldefrag(u)[0]
    return u if allowed(u) else None
CODE=re.compile(r"\b(?:IMSSB|IMSS|SSA|SS|DIF|ISSSTE|SEDENA|SEMAR|HGM|S)-\d{2,5}-\d{2}\b",re.I)
def identifier(t):
    m=CODE.search(t or "")
    return m.group(0).upper() if m else None
def pdfkind(t,u):
    for k in ("GER","GRR"):
        if re.search(r"\b"+k+r"\b",t,re.I) or re.search(k+r"(?:[_.-]|\d|$)",urllib.parse.urlsplit(u).path,re.I): return k
    return "PDF"
def row(source,code,title,kind,url,page):
    return {"source":source,"code":code,"title":title[:500],"kind":kind,"url":url,"catalog_page":page,"status":"located","clinical_approved":False}
def imss_parse(html,page):
    result=[];current=None
    for kind,x in links(html):
        if kind!="link": continue
        u=official_url(page,x["href"]);t=x["text"] or x["title"]
        if not u: continue
        if urllib.parse.urlsplit(u).path.lower().endswith(".pdf"):
            k=pdfkind(t,u)
            if k in ("GER","GRR") and current:
                result.append(row("IMSS",current[0],current[1],k,u,page))
            elif k in ("GER","GRR"):
                result.append(row("IMSS",None,t or pathlib.PurePosixPath(u).name,k,u,page))
        elif identifier(t) and len(t)>12:
            current=(identifier(t),t)
        elif "/guias_practicaclinica/" in urllib.parse.urlsplit(u).path and len(t)>12:
            current=(None,t)
    return result
def cen_parse(html,page):
    result=[];events=links(html)
    for i,(kind,x) in enumerate(events):
        if kind!="link" or len(x["text"])<12 or "leer más" in x["text"].lower(): continue
        u=official_url(page,x["href"])
        if not u or "contenidoguia" not in u.lower(): continue
        following=[]
        for typ,v in events[i+1:i+25]:
            if typ=="link": break
            following.append(v)
        info=" ".join(following);code=identifier(info)
        result.append(row("CENETEC",code,x["text"],"GPC digital",u,page))
    return result
def pro_parse(html,page):
    result=[]
    for kind,x in links(html):
        if kind!="link": continue
        u=official_url(page,x["href"])
        if not u or not urllib.parse.urlsplit(u).path.lower().endswith(".pdf"): continue
        name=urllib.parse.unquote(pathlib.PurePosixPath(urllib.parse.urlsplit(u).path).name)
        k="PRONAM" if name.lower().startswith("pronam") else "Infografía" if "infografia" in name.lower() else "Complemento"
        result.append(row("CSG",None,x["text"] or name,k,u,page))
    return result
def job(task):
    source,url,parser=task
    try:
        data,final,ctype=fetch(url)
        result=parser(data.decode("utf-8",errors="replace"),final)
        return result,{"source":source,"url":url,"count":len(result),"status":"ok" if result else "no_metadata_extracted"}
    except Exception as exc:
        return [],{"source":source,"url":url,"count":0,"status":"failed","error":str(exc)[:250]}
def verify(item):
    try:
        data,final,ctype=fetch(item["url"],16_000_000)
        if not data.startswith(b"%PDF-"): raise ValueError("response not PDF")
        return {"url":item["url"],"status":"retrieved_transiently","sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data),"final_url":final}
    except Exception as e: return {"url":item["url"],"status":"failed","error":str(e)[:200]}
def test():
    a=imss_parse('<a href="/x">IMSS-001-24, Prueba</a><a href="/aGER.pdf">GER Prueba</a><a href="/aGRR.pdf">GRR Prueba</a>',IMSS)
    assert len(a)==2 and a[0]["code"]=="IMSS-001-24" and a[1]["kind"]=="GRR"
    b=cen_parse('<a href="/DDIMBE/DDIMBE/ContenidoGuia?DocumentoID=1">Diagnóstico prueba clínica</a><p>Clave de Catálogo Maestro: SS-160-22</p><a href="/DDIMBE/DDIMBE/ContenidoGuia?DocumentoID=1">Leer más...</a>',CEN)
    assert len(b)==1 and b[0]["code"]=="SS-160-22"
    assert len(pro_parse('<a href="/pronam-test.pdf">PRONAM de prueba</a><a href="https://example.com/x.pdf">otro</a>',PRO))==1
    assert not allowed("https://www.imss.gob.mx.evil.com/a")
def main():
    test()
    gathered=[];audit=[]
    # Stop this source after first explicit denial; do not bypass restrictions.
    for i in range(27):
        url=IMSS+("&page="+str(i) if i else "")
        records,entry=job(("IMSS",url,imss_parse))
        gathered.extend(records);audit.append(entry)
        if entry["status"]=="failed":
            for j in range(i+1,27):
                audit.append({"source":"IMSS","url":IMSS+"&page="+str(j),"count":0,"status":"not_attempted_after_failure"})
            break
        time.sleep(.4)
    for task in [("CENETEC",CEN,cen_parse),("CSG",PRO,pro_parse)]:
        records,entry=job(task);gathered.extend(records);audit.append(entry)
    previous_path=pathlib.Path("alexandria/index.json")
    previous=json.loads(previous_path.read_text(encoding="utf-8")) if previous_path.exists() else {}
    if previous and (previous.get("schema")!="aura.alexandria.v1" or previous.get("clinical_approved") is not False):
        raise ValueError("previous index invalid")
    fresh_urls={x["url"] for x in gathered}
    retained=[{**x,"discovery":"retained_previous_snapshot"} for x in previous.get("records",[]) if x["url"] not in fresh_urls and allowed(x["url"]) and x.get("clinical_approved") is False]
    # Absence from a subsequent partial response is never proof of withdrawal.
    gathered.extend(retained)
    curated=json.loads(pathlib.Path("alexandria/curated.json").read_text(encoding="utf-8"))
    gathered.extend(x for x in curated if allowed(x["url"]) and x["clinical_approved"] is False)
    unique={}
    for x in gathered:
        if x["url"] not in unique or (not unique[x["url"]]["code"] and x["code"]): unique[x["url"]]=x
    docs=sorted(unique.values(),key=lambda x:(x["source"],x["code"] or "",x["kind"],x["title"]))
    if len(docs)<10: raise ValueError("insufficient extracted metadata; existing library remains intact")
    # Only twelve PDF transfers, temporary bytes, no original content committed.
    candidates=[x for x in docs if x["kind"] in ("GRR","PRONAM")]
    priority=[x for x in candidates if x["source"]=="CSG"][:6]+([x for x in candidates if x["source"]=="IMSS"][:6] if any(x["source"]=="IMSS" and x["status"]=="ok" for x in audit) else [])
    checks=[]
    for x in priority:
        check=verify(x);checks.append(check);time.sleep(.3)
        if check["status"]=="failed" and ("403" in check.get("error","") or "429" in check.get("error","")): break
    pairs={}
    for x in docs:
        if x["source"]=="IMSS" and x["code"]: pairs.setdefault(x["code"],set()).add(x["kind"])
    manifest={"schema":"aura.alexandria.v1","retrieved_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"records":docs,"pages":audit,"pdf_checks":checks,"counts":{"documents":len(docs),"sources":{s:sum(x["source"]==s for x in docs) for s in ["IMSS","CENETEC","CSG"]},"paired_guide_codes":sum({"GER","GRR"}<=k for k in pairs.values()),"verified_pdf_transfers":sum(x["status"]=="retrieved_transiently" for x in checks),"pages_ok":sum(x["status"]=="ok" for x in audit)},"clinical_approved":False,"curated_count":len(curated),"fresh_reference_urls":len(fresh_urls),"retained_reference_urls":len(retained),"previous_retrieved_utc":previous.get("retrieved_utc"),"note":"A retained record is not evidence of current availability or validity."}
    out=pathlib.Path("alexandria");out.mkdir(exist_ok=True)
    (out/"index.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(manifest["counts"],ensure_ascii=False))
    print("Page results:",json.dumps(audit,ensure_ascii=False))
if __name__=="__main__":main()
