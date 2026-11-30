import datetime as dt, email.utils, html, json, pathlib, re, urllib.request, xml.etree.ElementTree as ET
FEEDS=[('Region','SWR Aktuell Baden-Württemberg','https://www.swr.de/swraktuell/baden-wuerttemberg/-/id=1622/format=rss/index.xml'),('Region','Tagesschau Baden-Württemberg','https://www.tagesschau.de/inland/regional/badenwuerttemberg/index~rss2.xml'),('Deutschland','Tagesschau Inland','https://www.tagesschau.de/inland/index~rss2.xml'),('Welt','Tagesschau Ausland','https://www.tagesschau.de/ausland/index~rss2.xml'),('Welt','Deutsche Welle','https://rss.dw.com/rdf/rss-de-all'),('Wissen','Deutschlandfunk Wissen','https://www.deutschlandfunk.de/wissen-100.rss')]
NS={'a':'http://www.w3.org/2005/Atom','dc':'http://purl.org/dc/elements/1.1/'}
def get(el,names):
 for name in names:
  e=el.find(name,NS)
  if e is not None and e.text:return e.text.strip()
 return ''
def clean(s):return re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]*>',' ',s or ''))).strip()
def date(s):
 try:return email.utils.parsedate_to_datetime(s).astimezone(dt.timezone.utc).isoformat()
 except Exception:
  try:return dt.datetime.fromisoformat(s.replace('Z','+00:00')).isoformat()
  except Exception:return ''
def fetch(section,source,url):
 req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 Morgenzeitung RSS reader'})
 with urllib.request.urlopen(req,timeout=20) as response:root=ET.fromstring(response.read(2000000))
 entries=root.findall('.//item') or root.findall('.//a:entry',NS)
 items=[]
 for e in entries[:40]:
  title=clean(get(e,['title','a:title']));link=get(e,['link'])
  if not link:
   node=e.find('a:link',NS);link=node.get('href','') if node is not None else ''
  if not (title and link.startswith('https://')):continue
  items.append({'section':section,'source':source,'title':title,'lead':clean(get(e,['description','a:summary','a:content']))[:1100],'url':link,'published':date(get(e,['pubDate','a:published','a:updated','dc:date'])),'verification':'Quellenmeldung; nicht unabhängig geprüft'})
 return items
def main():
 all_items=[];errors=[]
 for section,source,url in FEEDS:
  try:all_items.extend(fetch(section,source,url))
  except Exception as exc:errors.append(source+' ('+type(exc).__name__+')')
 if not all_items:raise RuntimeError('Keine Feeds erreichbar; alte Ausgabe bleibt bestehen')
 seen=set();unique=[]
 for item in sorted(all_items,key=lambda x:x['published'],reverse=True):
  key=re.sub(r'\W','',item['title'].lower())
  if key not in seen:seen.add(key);unique.append(item)
 articles=[]
 for section,limit in [('Region',6),('Deutschland',5),('Welt',6),('Wissen',4)]:articles += [x for x in unique if x['section']==section][:limit]
 now=dt.datetime.now(dt.timezone.utc)
 data={'generated_at':now.isoformat(),'status':'Automatisch aus RSS-Feeds zusammengestellt. Inhalte nicht unabhängig faktengeprüft.','articles':articles,'source_errors':errors}
 path=pathlib.Path('data/latest.json');path.parent.mkdir(parents=True,exist_ok=True)
 path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 archive=pathlib.Path('data/archive')/(now.strftime('%Y-%m-%d')+'.json');archive.parent.mkdir(exist_ok=True)
 archive.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(len(articles),'Meldungen,',len(errors),'Feedfehler')
if __name__=='__main__':main()
