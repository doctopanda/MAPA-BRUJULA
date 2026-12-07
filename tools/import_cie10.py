"""Fetch only the openly licensed HJM CIE-10 reference catalog; never patient data."""
import csv, io, json, re, hashlib, urllib.request, urllib.parse, datetime, pathlib, sys, unicodedata
RID="8e99b4f4-9b12-4e6a-9379-4bcb7a9cd69e"
SOURCE="https://www.datos.gob.mx/dataset/catalogo_cie_10/resource/"+RID
API="https://www.datos.gob.mx/api/3/action/"
FIELDS=["CATALOG_KEY","NOMBRE","CAPITULO","CLAVE_CAPITULO","LSEX","LINF","LSUP","VALID","RUBRICA_TYPE","YEAR_APLICACION","DIA_SIS"]
def permitted(url):
    p=urllib.parse.urlsplit(url)
    return p.scheme=="https" and p.hostname and (p.hostname=="datos.gob.mx" or p.hostname.endswith(".datos.gob.mx") or p.hostname=="salud.gob.mx" or p.hostname.endswith(".salud.gob.mx"))
class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not permitted(newurl): raise ValueError("Redirect outside approved government domains")
        return super().redirect_request(req,fp,code,msg,headers,newurl)
opener=urllib.request.build_opener(Redirect())
def fetch(url,max_bytes=30_000_000):
    if not permitted(url): raise ValueError("URL outside approved government domains")
    req=urllib.request.Request(url,headers={"User-Agent":"BRUJULA-CODEX public reference catalogue importer/1.0"})
    with opener.open(req,timeout=25) as r:
        if not permitted(r.geturl()): raise ValueError("Final URL outside approved domains")
        raw=r.read(max_bytes+1)
    if len(raw)>max_bytes: raise ValueError("Source too large")
    return raw
def normal(s): return unicodedata.normalize("NFKC",str(s or "")).strip().upper()
def process(raw):
    try: text=raw.decode("utf-8-sig")
    except UnicodeDecodeError: text=raw.decode("cp1252")
    if "\x00" in text: raise ValueError("Unexpected binary file")
    first=text.splitlines()[0]
    delimiter="\t" if "\t" in first else ";" if ";" in first else ","
    rdr=csv.DictReader(io.StringIO(text),delimiter=delimiter)
    heads={normal(k):k for k in (rdr.fieldnames or [])}
    if len(heads)!=len(rdr.fieldnames or []): raise ValueError("Duplicate headers")
    if not {"CATALOG_KEY","NOMBRE"}<=heads.keys(): raise ValueError("Required catalog columns absent")
    fields=[k for k in FIELDS if k in heads]
    seen={}; count=0; dup=0; noncode=[]
    for row in rdr:
        count+=1
        if count>100000: raise ValueError("Unexpected catalog size")
        item={k:str(row.get(heads[k]) or "").strip() for k in fields}
        code=normal(item["CATALOG_KEY"])
        if code=="9999" and item["NOMBRE"]=="9999":
            noncode.append({"row":count+1,"reason":"source sentinel 9999; not a diagnosis code","source_fields":item})
            continue
        if not code and not item["NOMBRE"] and not any(item.values()):
            noncode.append({"row":count+1,"reason":"all selected catalog fields blank"})
            continue
        if not re.fullmatch(r"[A-Z][0-9]{2}(?:\.?[0-9A-Z]{1,3})?",code) or not 0<len(item["NOMBRE"])<=800:
            print("Invalid reference row:",json.dumps({"row":count+1,"code":code[:100],"name":item["NOMBRE"][:150],"nonempty_fields":[k for k,v in item.items() if v]},ensure_ascii=False))
            raise ValueError(f"Invalid code/name at row {count+1}")
        if any(any(ord(c)<32 and c not in "\t\n\r" for c in v) for v in item.values()): raise ValueError("Control characters in catalog")
        key=code.replace(".","");item["CATALOG_KEY"]=code
        if key in seen:
            if {**seen[key],"CATALOG_KEY":key}!={**item,"CATALOG_KEY":key}: raise ValueError(f"Conflicting duplicate code {code}")
            dup+=1; continue
        seen[key]=item
    if len(seen)<5000 or len({k[0] for k in seen})<20: raise ValueError("Catalog appears incomplete; refusing publication")
    out=io.StringIO(newline="")
    w=csv.DictWriter(out,fieldnames=fields,lineterminator="\n");w.writeheader();w.writerows(seen.values())
    return out.getvalue().encode("utf-8"),len(seen),count,dup,noncode
def main():
    meta=json.loads(fetch(API+"resource_show?"+urllib.parse.urlencode({"id":RID}),2_000_000))
    if not meta.get("success") or meta.get("result",{}).get("id")!=RID: raise ValueError("Unexpected resource identity")
    resource=meta["result"]
    if str(resource.get("format","")).upper()!="CSV": raise ValueError("Source is not declared CSV")
    url=resource["url"]
    if permitted(url):
        try: raw=fetch(url)
        except Exception as exc:
            print("Direct CSV unavailable; using official datastore:",type(exc).__name__)
            raw=None
    else:
        print("Direct URL outside approved government HTTPS domains; using official datastore")
        raw=None
    if raw is None:
        url=API+"datastore_search"
        offset=0; total=None; seen_ids=set(); buffer=io.StringIO(newline=""); writer=None
        while True:
            q=urllib.parse.urlencode({"resource_id":RID,"limit":1000,"offset":offset,"sort":"_id asc"})
            page=json.loads(fetch(url+"?"+q,15_000_000))
            if not page.get("success"): raise ValueError("Datastore request failed")
            result=page["result"]
            count=result.get("total")
            if not isinstance(count,int) or count<5000 or count>100000 or (total is not None and count!=total): raise ValueError("Inconsistent or incomplete datastore count")
            total=count
            records=result.get("records",[])
            if not records: raise ValueError("Unexpected empty page")
            if writer is None:
                heads={normal(k):k for k in records[0]}
                if not {"CATALOG_KEY","NOMBRE"}<=heads.keys(): raise ValueError("Required catalog fields absent")
                fields=[k for k in FIELDS if k in heads]
                writer=csv.DictWriter(buffer,fieldnames=fields,lineterminator="\n");writer.writeheader()
            for row in records:
                key=row.get("_id")
                if key is None or key in seen_ids: raise ValueError("Missing or duplicated datastore row id")
                seen_ids.add(key)
                writer.writerow({k:row.get(heads[k],"") for k in fields})
            offset+=len(records)
            if offset==total: break
            if offset>total: raise ValueError("Datastore exceeds reported count")
        raw=buffer.getvalue().encode("utf-8")
        print("Official datastore rows recovered:",total)
    data,n,rows,dup,noncode=process(raw)
    output=pathlib.Path("codex");output.mkdir(exist_ok=True)
    manifest={"schema":"brujula.cie10.catalog.v1","source":SOURCE,"download_url":url,"publisher":"Hospital Juárez de México / Secretaría de Salud","license":"CC BY 4.0","license_url":"https://creativecommons.org/licenses/by/4.0/","resource_id":RID,"source_last_modified":resource.get("last_modified"),"retrieved_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"source_sha256":hashlib.sha256(raw).hexdigest(),"csv_sha256":hashlib.sha256(data).hexdigest(),"codes":n,"source_rows":rows,"identical_duplicates":dup,"noncode_rows":noncode,"clinical_validation":False}
    (output/"cie10.csv").write_bytes(data);(output/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("Validated reference codes:",n)
if __name__=="__main__": main()
