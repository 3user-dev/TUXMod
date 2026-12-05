import sys, struct, zlib, hashlib, io, os, re
sys.path.insert(0,'/home/claude/tools')
from axml import parse_pool
import numpy as np
from PIL import Image

APK='/mnt/user-data/uploads/GDroid-0_1_31.apk'
import zipfile
z=zipfile.ZipFile(APK)
def rd(n): return z.read(n)

COLORS={0xFF0B0E10:0xFF000000,0xFF12171B:0xFF0C0C0C,0xFF1B2227:0xFF141414,0xFF232B31:0xFF1C1C1C,
        0xFF38434C:0xFF2E2E2E,0xFF5B666F:0xFF7A7A7A,0xFFE6EAED:0xFFF2F2F2,0xFF2D9CFF:0xFFFFFFFF}

# ---------- resources.arsc
arsc=bytearray(rd('resources.arsc'))
n_col=0
for i in range(0,len(arsc)-8):
    sz,r0,ty,val=struct.unpack_from('<HBBI',arsc,i)
    if sz==8 and r0==0 and ty==0x1d and val in COLORS:
        struct.pack_into('<I',arsc,i+4,COLORS[val]); n_col+=1
print('arsc colors patched:',n_col)
gs,utf8,h=parse_pool(bytes(arsc),12)
assert utf8
cnt,ss=h[3],h[6]
offs=struct.unpack_from('<%dI'%cnt,arsc,12+28)
def spos(i):
    p=12+ss+offs[i]
    l=arsc[p];p+=1
    if l&0x80:p+=1
    bl=arsc[p];p+=1
    if bl&0x80: bl=((bl&0x7f)<<8)|arsc[p];p+=1
    return p,bl
n_s=0
for i,s in enumerate(gs):
    p,bl=spos(i)
    if s=='res/Qr.xml': arsc[p:p+bl]=b'res/Qr.png'
    elif s=='res/Vy.xml': arsc[p:p+bl]=b'res/Vy.png'
    elif 'GDroid' in s and 'tinsarfal' not in s and 'github' not in s.lower():
        arsc[p:p+bl]=bytes(arsc[p:p+bl]).replace(b'GDroid',b'TUXMod'); n_s+=1
print('arsc strings patched:',n_s)

# ---- arsc string pool rebuild (UTF-8) with wording changes
def pool_utf8_rebuild(buf, edits):
    gs,_,hh=parse_pool(bytes(buf),12)
    cnt,fl,ss=hh[3],hh[5],hh[6]
    new=list(gs)
    for i,sv in enumerate(new):
        if i in edits: new[i]=edits[i](sv)
    data=bytearray(); offs=[]
    for sv in new:
        b=sv.encode('utf-8'); offs.append(len(data))
        def ln(n): return bytes([n]) if n<0x80 else bytes([0x80|(n>>8),n&0xff])
        data+=ln(len(sv))+ln(len(b))+b+b'\0'
    while len(data)%4: data+=b'\0'
    hdr=28+4*cnt
    chunk=struct.pack('<HHIIIIII',1,28,hdr+len(data),cnt,0,fl,hdr,0)+struct.pack('<%dI'%cnt,*offs)+bytes(data)
    old_end=12+hh[2]
    out=bytearray(buf[:12])+chunk+bytes(buf[old_end:])
    struct.pack_into('<I',out,4,len(out))
    return out,new
def E(txt): return lambda old: txt
edits={}
for i,sv in enumerate(gs):
    if sv=='Discord support': edits[i]=E('TUXMod on GitHub')
    elif sv.startswith('Get updates from tinsarfal/GDroid'): edits[i]=E('Get updates from 3user-dev/TUXMod on GitHub.')
    elif sv.startswith('No browser is available. Releases are at'): edits[i]=E('No browser is available. Releases are at github.com/3user-dev/TUXMod/releases.')
    elif sv.startswith('Open %1$s in a browser for'): edits[i]=E('Open %1$s in a browser for TUXMod.')
    elif sv=='Open the GDroid Discord community' or sv=='Open the TUXMod Discord community': edits[i]=E('Open the TUXMod GitHub page')
    elif sv=='Open GitHub releases': pass
arsc,_=pool_utf8_rebuild(arsc,edits)
print('arsc pool rebuilt, edited strings:',len(edits),'size',len(arsc))

NEWPKG='com.tuxmod.dev'
gs,_,h=parse_pool(bytes(arsc),12)
ppos=12+h[2]
assert struct.unpack_from('<H',arsc,ppos)[0]==0x200
oldname=bytes(arsc[ppos+12:ppos+268]).decode('utf-16le').split('\0')[0]; assert oldname=='com.gmodvr.flat',oldname
nb=NEWPKG.encode('utf-16le'); arsc[ppos+12:ppos+268]=nb+b'\0'*(256-len(nb))
print('arsc package ->',NEWPKG)

# ---------- dex colors (const instructions only) + checksum/signature
dex=bytearray(rd('classes.dex')); n_dex=0
for i in range(2,len(dex)-4,2):
    if dex[i-2]==0x14:
        v=struct.unpack_from('<I',dex,i)[0]
        if v in COLORS: struct.pack_into('<I',dex,i,COLORS[v]); n_dex+=1
print('dex const colors patched:',n_dex)

# ---- dex string edits, same byte length, string table order verified
def u16key(b): return b.replace(b'\xc0\x80',b'\x00').decode('utf-8','surrogatepass').encode('utf-16-be')
dpos=struct.unpack_from('<I',dex,60)[0]; dn=struct.unpack_from('<I',dex,56)[0]
spos=[]
for i in range(dn):
    o=struct.unpack_from('<I',dex,dpos+4*i)[0]; p=o
    while dex[p]&0x80: p+=1
    p+=1; e=dex.index(b'\0',p); spos.append((p,e))
vals=[bytes(dex[a:b]) for a,b in spos]
assert all(u16key(vals[i-1])<u16key(vals[i]) for i in range(1,dn)), 'original dex string table not sorted?'
def find(b):
    return vals.index(b)
def setstr(i,newb):
    a,b=spos[i]
    assert len(newb)<=b-a, (vals[i][:40],len(newb),b-a)
    newb=newb+b' '*((b-a)-len(newb))
    return newb
pending={}
def want(i,newb): pending[i]=setstr(i,newb)
ABOUT_IDX=[i for i,v in enumerate(vals) if v.startswith(b"GDroid brings Garry's Mod to Android phones")][0]
ABOUT=("GDroid base by s3551. TUXMod is a mod of GDroid that makes it far more convenient and better.\n\n"
 "Modded By User\n\n"
 "Controls: the left of the screen moves (floating joystick), the right looks. Top row: score, chat, zoom, menus, undo, pause, console, kill, cleanup, camera, more. "
 "Right side: attack, secondary attack, reload, jump, crouch, use. Left edge: noclip, flashlight, run (tap once to run, again to walk). "
 "The gear button edits the layout. In menus, tap to select, drag to move controls, or hold an element for half a second to right-click it. "
 "Custom buttons (Settings & tools) add on-screen keys for addons. Bluetooth controllers, keyboards and mice also work.\n\n"
 "Game data is user-supplied (your Garry's Mod folder) or downloaded via Steam.\n\n"
 "Launcher from SourceAndroid; engine from SourceVRPort with nillerusr's Android work.").encode()
want(ABOUT_IDX,ABOUT)
want(find(b"Garry's Mod // flatscreen runtime"),b"Garry's Mod // Modded By User")
want(find(b"https://discord.gg/2gkvTSrjdG"),b"https://github.com/3user-dev/")
for old in (b"https://api.github.com/repos/tinsarfal/GDroid/releases/latest",b"/tinsarfal/GDroid/releases/download/",
            b"https://github.com/tinsarfal/GDroid",b"https://github.com/tinsarfal/GDroid/releases",
            b"The APK must be hosted in tinsarfal/GDroid releases."):
    want(find(old),old.replace(b"tinsarfal/GDroid",b"3user-dev/TUXMod"))
skipped=[]
for i,v in enumerate(vals):
    if i in pending: continue
    if b'GDroid' in v and not v.startswith(b'GDroid') and b'tinsarfal' not in v and len(v)>12:
        want(i,v.replace(b'GDroid',b'TUXMod'))
# apply only if table stays strictly sorted; drop offenders one by one
def sorted_ok(vs): return all(u16key(vs[i-1])<u16key(vs[i]) for i in range(1,len(vs)))
cur=list(vals); applied={}
for i,nb in sorted(pending.items()):
    trial=cur[:]; trial[i]=nb
    lo=u16key(trial[i-1])<u16key(trial[i]) if i>0 else True
    hi=u16key(trial[i])<u16key(trial[i+1]) if i+1<dn else True
    if lo and hi and nb not in cur: cur=trial; applied[i]=nb
    else: skipped.append(vals[i][:60])
assert sorted_ok(cur)
for i,nb in applied.items():
    a,b=spos[i]; dex[a:b]=nb
print('dex strings edited:',len(applied),'skipped (would break order):',len(skipped)); [print('  skip',x) for x in skipped]

dex[12:32]=hashlib.sha1(bytes(dex[32:])).digest()
struct.pack_into('<I',dex,8,zlib.adler32(bytes(dex[12:])) & 0xffffffff)

# ---------- manifest versionName
m=bytearray(rd('AndroidManifest.xml'))
strs,u8,h=parse_pool(bytes(m),8)
assert not u8 and h[0]==1
cnt,sc,fl,ss,sts=h[3],h[4],h[5],h[6],h[7]; assert sc==0
REPL={'0.1.31':'1.133','com.gmodvr.flat':NEWPKG,'com.gmodvr.flat.androidx-startup':NEWPKG+'.androidx-startup',
      'com.gmodvr.flat.diagnostics':NEWPKG+'.diagnostics','com.gmodvr.flat.steam_identity':NEWPKG+'.steam_identity'}
for k,v in REPL.items():
    assert strs.count(k)==1,k
    strs[strs.index(k)]=v
idx=strs.index('1.133')
data=bytearray()
newoffs=[]
for s in strs:
    newoffs.append(len(data)); data+=struct.pack('<H',len(s))+s.encode('utf-16le')+b'\0\0'
while len(data)%4: data+=b'\0'
hdr_len=28+4*cnt
pool=struct.pack('<HHIIIIII',1,28,hdr_len+len(data),cnt,0,fl,hdr_len,0)+struct.pack('<%dI'%cnt,*newoffs)+bytes(data)
old_end=8+h[2]
m=bytearray(m[:8])+pool+bytes(m[old_end:])
struct.pack_into('<I',m,4,len(m))
chk,_,_=parse_pool(bytes(m),8); assert chk==strs
print('manifest rebuilt',len(m))

# ---------- background vector color -> black
bg=bytearray(rd('res/0w.xml')); nb=0
for i in range(0,len(bg)-8):
    sz,r0,ty,val=struct.unpack_from('<HBBI',bg,i)
    if sz==8 and r0==0 and ty in(0x1c,0x1d) and (val>>24)==0xff:
        print('bg vector color',hex(val)); struct.pack_into('<I',bg,i+4,0xFF000000); nb+=1
print('bg colors',nb)

# ---------- icons
src=Image.open('/mnt/user-data/uploads/812753.png').convert('RGB').resize((432,432),Image.LANCZOS)
b=io.BytesIO(); src.save(b,'PNG',optimize=True); fg=b.getvalue()
lum=np.array(src.convert('L'))
mono=np.dstack([np.full_like(lum,255)]*3+[lum]); b=io.BytesIO(); Image.fromarray(mono,'RGBA').save(b,'PNG',optimize=True); mo=b.getvalue()

replace={'resources.arsc':bytes(arsc),'classes.dex':bytes(dex),'AndroidManifest.xml':bytes(m),'res/0w.xml':bytes(bg),
 'assets/runtime.zip':open('runtime_new.zip','rb').read(),'assets/runtime.sha256':open('runtime.sha256','rb').read(),
 'assets/runtime-manifest.json':open('runtime-manifest.json','rb').read(),'assets/touch_default.cfg':open('touch_default.cfg','rb').read()}
rename={'res/Qr.xml':('res/Qr.png',fg),'res/Vy.xml':('res/Vy.png',mo)}
import pickle; pickle.dump((replace,rename),open('patched.pkl','wb'))
print('orig entries with sha file:', 'assets/runtime.sha256' in z.namelist())
