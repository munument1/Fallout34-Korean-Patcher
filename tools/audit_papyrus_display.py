"""Local audit of Fallout34 compiled display calls; no game data distributed.
FO4 layout cross-checked against Champollion Pex/FileReader.cpp and Instruction.cpp.
Only direct literal parameters of Debug.Notification/MessageBox are accepted,
with all references to the table index accounted for.
"""
import collections,hashlib,json,re,struct,sys,zlib
from pathlib import Path
from papyrus_ui_091213 import parse_pex
# Number of fixed operands, FO4 opcodes 0..46.
argc=(0,3,3,3,3,3,3,3,3,3,2,2,2,2,2,3,3,3,3,3,1,2,2,3,2,3,1,3,3,3,2,2,3,3,4,4,3,1,3,3,5,5,3,3,1,3,1)
def audit(raw):
 prefix,strings,b=parse_pex(raw);p=0
 refs=collections.Counter(); hits=collections.defaultdict(list)
 def get(fmt):
  nonlocal p
  v=struct.unpack_from('<'+fmt,b,p)[0];p+=struct.calcsize('<'+fmt);return v
 def skip(n):
  nonlocal p
  p+=n
  if p>len(b):raise ValueError('truncated')
 def ix():
  i=get('H')
  if i>=len(strings):raise ValueError('invalid string index')
  refs[i]+=1;return i
 def value():
  t=get('B')
  if t==0:return (t,None)
  if t in (1,2):return (t,ix())
  if t==3:return (t,get('i'))
  if t==4:return (t,get('I'))
  if t==5:return (t,get('B'))
  raise ValueError('operand type '+str(t))
 def many(n):
  for _ in range(n):ix()
 def function(name):
  many(2);skip(5)
  for _ in range(2):many(2*get('H'))
  for j in range(get('H')):
   op=get('B')
   if op>=len(argc):raise ValueError('unsupported opcode '+str(op))
   args=[value() for _ in range(argc[op])]
   if op in (23,24,25):
    t,n=value()
    if t!=3 or not 0<=n<=65535:raise ValueError('invalid variable args')
    var=[value() for _ in range(n)]
    if op==25 and args[0][0]==1 and args[1][0]==1 and strings[args[0][1]].lower()==b'debug' and strings[args[1][1]].lower() in (b'notification',b'messagebox') and var and var[0][0]==2:
     hits[var[0][1]].append((name.decode('utf8','replace'),strings[args[1][1]].decode(),j))
    # Callmethod SetDisplayName takes a string name and optional force bool.
    if op==23 and args[0][0]==1 and strings[args[0][1]].lower()==b'setdisplayname' and var and var[0][0]==2:
     hits[var[0][1]].append((name.decode('utf8','replace'),'SetDisplayName',j))
 if get('B'):
  skip(8)
  for _ in range(get('H')):
   many(3);skip(1);skip(2*get('H'))
  for _ in range(get('H')):
   many(3);skip(4);many(get('H'))
  for _ in range(get('H')):
   many(2);many(get('H'))
 for _ in range(get('H')):ix();skip(1)
 for _ in range(get('H')):
  obj=ix();size=get('I');start=p
  many(2);skip(5);ix()
  for _ in range(get('H')):
   ix()
   for _ in range(get('H')):
    many(2);skip(4);value();skip(1);ix()
  for _ in range(get('H')):
   many(2);skip(4);value();skip(1)
  for _ in range(get('H')):
   name=ix();many(2);skip(4);flags=get('B')
   if flags&4:ix()
   else:
    if flags&1:function(strings[name]+b':get')
    if flags&2:function(strings[name]+b':set')
  for _ in range(get('H')):
   ix()
   for _ in range(get('H')):function(strings[ix()])
  if p!=start+size and p!=start+size-4:
   raise ValueError(f'object length {p-start} vs {size}')
 if p!=len(b):raise ValueError(f'trailing bytes {len(b)-p}')
 return strings,refs,hits
def members(p):
 with p.open('rb') as f:
  magic,v,k,count,off=struct.unpack('<4sI4sIQ',f.read(24))
  if magic!=b'BTDX' or v not in (1,7,8) or k!=b'GNRL':return
  recs=[struct.unpack('<I4sIIQIII',f.read(36)) for _ in range(count)]
  f.seek(off); names=[]
  for rec in recs:
   n=struct.unpack('<H',f.read(2))[0]
   name=f.read(n).decode('ascii').replace('\\','/').lower()
   if name.startswith('scripts/') and name.endswith('.pex'):names.append((name,rec))
  for name,rec in names:
   offset,packed,unpacked=rec[4:7]
   if unpacked>8*1024*1024:continue
   f.seek(offset);raw=f.read(packed or unpacked)
   if packed:raw=zlib.decompress(raw)
   if len(raw)!=unpacked:raise ValueError('archive size mismatch')
   yield name,raw
def main(root, output):
 allrows=[];counts=collections.Counter();errors=[];hashes=collections.defaultdict(set);cache={}
 def check(archive,name,raw):
  h=hashlib.sha256(raw).hexdigest()
  hashes[name].add(h);counts['files']+=1
  if h in cache:
   candidates=cache[h]
  else:
   try:
    _,s,_=parse_pex(raw)
    if not {b'notification',b'messagebox',b'setdisplayname'}.intersection(x.lower() for x in s):
     counts['no_display_method']+=1;cache[h]=[];return
    counts['parsed_candidates']+=1
    strings,refs,hits=audit(raw)
    candidates=[]
    for idx,uses in hits.items():
     text=strings[idx].decode('utf8','replace')
     if re.search('[A-Za-z]',text) and '\ufffd' not in text and not re.search('[가-힣]',text):
      candidates.append(dict(index=idx,text=text,uses=uses,refs=refs[idx],exclusive=refs[idx]==len(uses),before_sha256=hashlib.sha256(strings[idx]).hexdigest()))
    cache[h]=candidates
   except (ValueError,struct.error,UnicodeError) as e:
    counts['errors']+=1;errors.append((archive,name,str(e)));cache[h]=[];return
  for r in candidates:allrows.append(dict(archive=archive,path=name,source_sha256=h,**r))
 for p in sorted(root.glob('*Main.ba2')):
  for name,raw in members(p):check(p.name,name,raw)
  print(p.name,dict(counts),'rows',len(allrows),flush=True)
 for p in sorted((root/'Scripts').rglob('*.pex')):check('loose',p.relative_to(root).as_posix().lower(),p.read_bytes())
 for r in allrows:r['versions']=len(hashes[r['path']])
 output.parent.mkdir(parents=True,exist_ok=True)
 output.write_text(json.dumps({'counts':counts,'rows':allrows,'errors':errors},ensure_ascii=False,indent=2),'utf8')
 print('FINAL',dict(counts),'unique files',len(hashes),'rows',len(allrows),'unique texts',len({r['text'] for r in allrows}),flush=True)
 print('errors',errors[:8],flush=True)


if __name__ == '__main__':
 import argparse
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('source', type=Path)
 parser.add_argument('report', type=Path)
 args=parser.parse_args()
 main(args.source, args.report)
