import datetime as dt
import email.utils
import html
import json
import pathlib
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

FEEDS = [
 ('Region','Tagesschau Baden-Württemberg','https://www.tagesschau.de/inland/regional/badenwuerttemberg/index~rss2.xml'),
 ('Deutschland','Tagesschau Inland','https://www.tagesschau.de/inland/index~rss2.xml'),
 ('Welt','Tagesschau Ausland','https://www.tagesschau.de/ausland/index~rss2.xml'),
 ('Welt','Deutsche Welle','https://rss.dw.com/rdf/rss-de-all'),
 ('Wissen','Deutschlandfunk Wissen','https://www.deutschlandfunk.de/wissen-100.rss'),
]
NS={'a':'http://www.w3.org/2005/Atom','dc':'http://purl.org/dc/elements/1.1/'}

def clean(s):
 return re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]+>',' ',s or ''))).strip()

def get(el,names):
 for name in names:
  node=el.find(name,NS)
  if node is not None and node.text:return node.text.strip()
 return ''

def date(s):
 if not s:return ''
 try:return email.utils.parsedate_to_datetime(s).astimezone(dt.timezone.utc).isoformat()
 except Exception:
  try:return dt.datetime.fromisoformat(s.replace('Z','+00:00')).isoformat()
  except Exception:return ''

def download(url):
 req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 (compatible; Morgenzeitung/1.2; +https://tammanja-bot.github.io/morgenzeitung/)'})
 with urllib.request.urlopen(req,timeout=20) as response:return response.read(2500000).decode('utf-8','replace')

def rss(section,source,url):
 root=ET.fromstring(download(url));entries=root.findall('.//item') or root.findall('.//a:entry',NS)
 items=[]
 for entry in entries[:40]:
  title=clean(get(entry,['title','a:title']));link=get(entry,['link'])
  if not link:
   node=entry.find('a:link',NS);link=node.get('href','') if node is not None else ''
  if not title or not link.startswith('https://'):continue
  items.append(dict(section=section,source=source,title=title,lead=clean(get(entry,['description','a:summary','a:content']))[:1100],url=link,published=date(get(entry,['pubDate','a:published','a:updated','dc:date'])),verification='Quellenmeldung; nicht unabhängig geprüft'))
 return items

class LinkParser(HTMLParser):
 def __init__(self):
  super().__init__();self.links=[];self.href=None;self.parts=[];self.depth=0
 def handle_starttag(self,tag,attrs):
  if tag=='a' and self.href is None:
   self.href=dict(attrs).get('href');self.parts=[];self.depth=1
  elif tag=='a' and self.href is not None:self.depth+=1
 def handle_data(self,data):
  if self.href is not None:self.parts.append(data)
 def handle_endtag(self,tag):
  if tag=='a' and self.href is not None:
   self.depth-=1
   if self.depth<=0:self.links.append((clean(' '.join(self.parts)),self.href));self.href=None

def metadata(raw,key):
 for tag in re.findall(r'<meta\b[^>]*>',raw,re.I):
  if re.search(r'(?:name|property)\s*=\s*[\"\']'+re.escape(key)+r'[\"\']',tag,re.I):
   m=re.search(r'content\s*=\s*([\"\'])(.*?)\1',tag,re.I|re.S)
   if m:return clean(m.group(2))
 return ''

def municipal(section,source,url,host,pattern):
 raw=download(url);p=LinkParser();p.feed(raw)
 candidates=[];seen=set()
 for title,href in p.links:
  if not href:continue
  link=urllib.parse.urljoin(url,href).split('#')[0]
  parsed=urllib.parse.urlparse(link)
  if parsed.hostname not in (host,'www.'+host) or not re.search(pattern,link,re.I):continue
  if link in seen:continue
  seen.add(link);candidates.append((title,link))
 print(source+': '+str(len(candidates))+' mögliche Artikellinks')
 items=[]
 for title,link in candidates[:35]:
  try:
   article=download(link)
   headline=metadata(article,'og:title') or metadata(article,'twitter:title') or title
   lead=metadata(article,'description') or metadata(article,'og:description') or metadata(article,'twitter:description')
   if not lead:
    # Nur bereits öffentlich auf der Übersichtsseite vorhandene Teaser verwenden.
    lead=title if len(title)>90 else ''
   headline=clean(headline)
   if not (len(headline)>=15 and lead):continue
   published=date(metadata(article,'article:published_time') or metadata(article,'date') or metadata(article,'DC.date'))
   items.append(dict(section=section,source=source,title=headline[:220],lead=lead[:950],url=link,published=published,verification='Amtliche Mitteilung; nicht unabhängig geprüft',kind='Amtliche Mitteilung'))
  except Exception as exc:print(source+': Einzelartikel nicht lesbar ('+type(exc).__name__+')')
  if len(items)>=8:break
 print(source+': '+str(len(items))+' übernommene Meldungen')
 return items

def main():
 all_items=[];errors=[]
 for section,source,url in FEEDS:
  try:all_items+=rss(section,source,url)
  except Exception as exc:errors.append(source+' ('+type(exc).__name__+')')
 local_sources=[
  ('Schwäbisch Gmünd','Stadt Schwäbisch Gmünd · amtliche Mitteilung','https://nachrichten-gd.de/','nachrichten-gd.de',r'nachrichten-gd\.de/.+'),
  ('Ostalbkreis','Landratsamt Ostalbkreis · amtliche Mitteilung','https://newsroom.ostalbkreis.de/start-newsroom','newsroom.ostalbkreis.de',r'id_pressemitteilung=\d+'),
 ]
 for section,source,url,host,pattern in local_sources:
  try:
   found=municipal(section,source,url,host,pattern)
   if not found:errors.append(source+' (keine auslesbaren Artikel gefunden)')
   all_items+=found
  except Exception as exc:errors.append(source+' ('+type(exc).__name__+': '+str(exc)[:120]+')')
 if not all_items:raise RuntimeError('Keine Nachrichtenquelle erreichbar; letzte Ausgabe bleibt erhalten')
 unique=[];seen=set()
 for item in sorted(all_items,key=lambda a:a['published'],reverse=True):
  key=re.sub(r'\W','',item['title'].lower())
  if key not in seen:seen.add(key);unique.append(item)
 articles=[]
 for section,limit in [('Schwäbisch Gmünd',6),('Ostalbkreis',6),('Region',5),('Deutschland',5),('Welt',6),('Wissen',4)]:
  articles += [x for x in unique if x['section']==section][:limit]
 now=dt.datetime.now(dt.timezone.utc)
 data={'generated_at':now.isoformat(),'status':'Automatisch aus öffentlichen Quellen zusammengestellt; nicht unabhängig faktengeprüft.','articles':articles,'source_errors':errors}
 out=pathlib.Path('data/latest.json');out.parent.mkdir(parents=True,exist_ok=True)
 out.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 archive=pathlib.Path('data/archive')/(now.strftime('%Y-%m-%d')+'.json');archive.parent.mkdir(parents=True,exist_ok=True)
 archive.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print('Gesamt:',len(articles),'Meldungen; Quellenprobleme:',errors)

if __name__=='__main__':main()
