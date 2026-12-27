"""Shared handbook query normalization. No account data or query results cached."""
import json
from pathlib import Path
from functools import lru_cache
import re
import unicodedata

CODE=re.compile(r'(?<![A-Za-z0-9])([A-Za-z]{2,12})\s*[-－–—]\s*(\d{2,8})(?![A-Za-z0-9])')
@lru_cache(maxsize=1)
def aliases():
    return json.loads(Path(__file__).with_name('synonyms.json').read_text('utf8'))

def codes(query):
    return list(dict.fromkeys(prefix.upper()+'-'+n for prefix,n in CODE.findall(unicodedata.normalize('NFKC',query))))

def normalize(query):
    query=unicodedata.normalize('NFKC',query).strip()
    for term,alias in aliases().items():query=query.replace(term,alias)
    return query

def handbook_search(query,rows):
    ids=codes(query)
    if ids:return [d for d in rows if d['id'].upper() in ids][:3]
    query=normalize(query)
    words=re.findall('[一-鿿]+',query)
    terms={word[i:i+2] for word in words for i in range(len(word)-1)}
    def score(doc):
        title=doc['title']
        tags=doc['tags'].split()
        return (10*int(title in query)+5*sum(word in query for word in tags)
                +sum(3 if t in title else 1 if t in doc['text'] else 0 for t in terms))
    ranked=sorted(((score(doc),doc) for doc in rows),key=lambda row:row[0],reverse=True)
    return [d for value,d in ranked[:2] if value>=max(2,ranked[0][0]*.4)]

def answer(docs):
    if not docs:return '当前可查范围内未找到匹配的有效条款。请提供制度文号或更具体的业务关键词。'
    doc=docs[0]
    return f"《{doc['title']}》{doc['id']}\n{doc['text']}"
