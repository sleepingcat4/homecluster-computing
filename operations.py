"""Versioned deterministic operations; jobs never contain executable code or URLs."""
import hashlib,json,re,unicodedata
OPS=('text.normalize.v1','text.sha256.v1','json.validate.v1','transfer.roundtrip.v1')
def bounded_json(text):
 depth=0;quoted=False;escape=False
 for c in text:
  if quoted:
   if escape:escape=False
   elif c=='\\':escape=True
   elif c=='"':quoted=False
  elif c=='"':quoted=True
  elif c in '[{':
   depth+=1
   if depth>64:raise ValueError('JSON nesting limit')
  elif c in ']}':depth-=1
 return json.loads(text,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('Non-JSON constant')))
def compute(op,text):
 if op=='transfer.roundtrip.v1':return json.loads(text)['expected']
 if op=='text.normalize.v1':return re.sub(r'[ \t\r\n\f\v]+',' ',unicodedata.normalize('NFKC',text)).strip(' \t\r\n\f\v')
 if op=='text.sha256.v1':return hashlib.sha256(text.encode('utf-8')).hexdigest()
 if op=='json.validate.v1':
  try:
   value=bounded_json(text);kind={dict:'object',list:'array',str:'string',int:'number',float:'number',bool:'boolean',type(None):'null'}[type(value)];return {'valid':True,'kind':kind}
  except (ValueError,RecursionError):return {'valid':False,'kind':None}
 raise ValueError('Operation not supported')
def valid_shape(op,source,result):
 if op=='transfer.roundtrip.v1':return isinstance(result,dict) and set(result)=={'bytes','sha256'} and type(result['bytes']) is int and isinstance(result['sha256'],str) and bool(re.fullmatch('[a-f0-9]{64}',result['sha256']))
 if op=='text.sha256.v1':return isinstance(result,str) and bool(re.fullmatch('[a-f0-9]{64}',result))
 if op=='text.normalize.v1':return isinstance(result,str) and len(result)<=len(source)*32+256
 return isinstance(result,dict) and set(result)=={'valid','kind'} and isinstance(result['valid'],bool) and result['kind'] in ('object','array','string','number','boolean','null',None)
