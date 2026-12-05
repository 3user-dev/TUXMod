import sys, re, glob, os, base64, io, json, hashlib, zipfile, shutil
sys.path.insert(0,'/home/claude/tools')
import numpy as np
from PIL import Image
from vtf import read_vtf_rgba, write_rgba8888_vtf

RT='/home/claude/build/rt_mod'
T=f'{RT}/materials/vgui/touch'
tmpl='/home/claude/build/knob_template.vtf'
shutil.copy(f'/home/claude/rt/materials/vgui/touch/joystick_knob.vtf',tmpl)

# ---- 1. textures: green -> red, dark -> black
changed=[]
for f in sorted(glob.glob(f'{T}/*.vtf')):
    a=read_vtf_rgba(f).astype(np.float32)
    g=np.clip((a[...,1]-a[...,2])/205.0,0,1)
    if (g[a[...,3]>128]).mean()<0.02: continue          # no green content -> leave alone
    dark=a[...,:3]*0.35
    red=np.array([232,14,14],dtype=np.float32)
    rgb=dark*(1-g[...,None])+red*g[...,None]
    out=np.dstack([rgb,a[...,3]]).clip(0,255).astype(np.uint8)
    if out.shape[0]==512:
        out=np.array(Image.fromarray(out).resize((256,256),Image.LANCZOS))
    write_rgba8888_vtf(f,out,tmpl)
    changed.append(os.path.relpath(f,RT))
print('textures recolored:',len(changed))

# ---- 2. layout
src=open('/home/claude/rt/cfg/touch_default.cfg',encoding='utf-8',errors='replace').read().replace('\r','')
lines=src.split('\n')
AR=0.45   # button width = height*0.45 on 20:9 screens (matches original squares)
L={ # name: (cx, cy, h, wmul)
 'score':(.04,.085,.15,1),'chat':(.11,.085,.15,1),'zoom':(.18,.085,.15,1),
 'spawnmenu':(.40,.085,.15,1),'contextmenu':(.47,.085,.15,1),'undo':(.54,.085,.15,1),'pause':(.61,.085,.15,1),
 'console':(.68,.085,.15,1),'kill':(.75,.085,.15,1),'cleanup':(.82,.085,.15,1),'thirdperson':(.89,.085,.15,1),'more':(.96,.085,.15,1),
 'noclip':(.045,.30,.15,1),'flashlight':(.045,.46,.15,1),'speed':(.05,.64,.19,1),'edit':(.04,.93,.13,1),
 'invprev':(.385,.92,.15,1),'lastinv':(.50,.92,.15,2),'invnext':(.615,.92,.15,1),
 'voice':(.58,.66,.15,1),
 'attack':(.89,.62,.30,1),'attack2':(.93,.35,.19,1),'reload':(.78,.48,.18,1),
 'jump':(.77,.78,.22,1),'duck':(.915,.88,.19,1),'use':(.665,.66,.20,1),
}
rects={};out=[];seen=set()
for ln in lines:
    m=re.match(r'touch_addbutton\s+"([^"]*)"\s+"([^"]*)"\s+"([^"]*)"\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+([\d.]+)',ln)
    if not m: out.append(ln); continue
    name,tex,cmd=m.group(1),m.group(2),m.group(3)
    if name=='speed': cmd='tuxmod_sprint_toggle'
    if name in L:
        cx,cy,h,wm=L[name]; w=h*AR*wm
        x1,y1,x2,y2=cx-w/2,cy-h/2,cx+w/2,cy+h/2
        rects[name]=(x1,y1,x2,y2); seen.add(name)
        a=235 if name in('attack','jump') else 205
        out.append(f'touch_addbutton "{name}" "{tex}" "{cmd}" {x1:.3f} {y1:.3f} {x2:.3f} {y2:.3f} 255 255 255 {a} {m.group(12)} {m.group(13)}')
    else: out.append(ln)
ri=[i for i,l in enumerate(out) if l.startswith('touch_removeall')][0]
out.insert(ri+1,'touch_show_joystick 1')
missing=set(L)-seen
print('layout buttons not found in original cfg:',missing)
open(f'{RT}/cfg/touch_default.cfg','w',encoding='utf-8',newline='\n').write('\n'.join(out))
# overlap check
names=list(rects)
bad=[(a,b) for i,a in enumerate(names) for b in names[i+1:]
     if not (rects[a][2]<=rects[b][0] or rects[b][2]<=rects[a][0] or rects[a][3]<=rects[b][1] or rects[b][3]<=rects[a][1])]
print('overlaps:',bad)
bounds=[n for n,r in rects.items() if r[0]<0 or r[1]<0 or r[2]>1 or r[3]>1]
print('out of bounds:',bounds)
import pickle; pickle.dump(rects,open('/home/claude/build/rects.pkl','wb'))

# ---- 2b. joystick art: black translucent ring + red knob
from PIL import ImageDraw
def disc(size,draw):
    S=size*4; im=Image.new('RGBA',(S,S),(0,0,0,0)); d=ImageDraw.Draw(im); draw(d,S); return im.resize((size,size),Image.LANCZOS)
def base_draw(d,S):
    d.ellipse((S*0.04,S*0.04,S*0.96,S*0.96),fill=(0,0,0,120),outline=(225,14,14,235),width=int(S*0.03))
    d.ellipse((S*0.30,S*0.30,S*0.70,S*0.70),outline=(225,14,14,110),width=int(S*0.012))
def knob_draw(d,S):
    d.ellipse((S*0.05,S*0.05,S*0.95,S*0.95),fill=(200,10,10,215),outline=(10,10,10,255),width=int(S*0.06))
for nm,fn in (('joystick_base',base_draw),('joystick_knob',knob_draw)):
    arr=np.array(disc(256,fn)); write_rgba8888_vtf(f'{T}/{nm}.vtf',arr,tmpl)
    p=f'materials/vgui/touch/{nm}.vtf'
    if p not in changed: changed.append(p)

# ---- 2c. extra Lua: tap-to-toggle sprint
LUA = """-- TUXMod: tap the run button once to start running, tap again to walk.
local sprinting = false

local function Release()
\tif ( sprinting ) then
\t\tsprinting = false
\t\tRunConsoleCommand( "-speed" )
\tend
end

concommand.Add( "tuxmod_sprint_toggle", function()
\tsprinting = !sprinting
\tRunConsoleCommand( sprinting and "+speed" or "-speed" )
end, nil, "TUXMod: toggle running (tap to run, tap again to walk)." )

hook.Add( "InitPostEntity", "tuxmod_sprint_toggle", Release )

hook.Add( "Think", "tuxmod_sprint_toggle", function()
\tif ( !sprinting ) then return end
\tlocal ply = LocalPlayer()
\tif ( !IsValid( ply ) or !ply:Alive() ) then Release() end
end )
"""
os.makedirs(f'{RT}/lua/autorun/client',exist_ok=True)
open(f'{RT}/lua/autorun/client/tuxmod_touch.lua','w',encoding='utf-8',newline='\n').write(LUA)
NEWFILES=['lua/autorun/client/tuxmod_touch.lua']

# ---- 3. loading screen credit (avatar embedded)
av=Image.open('/home/claude/build/lizard.jpg').convert('RGB').resize((68,81),Image.LANCZOS)
b=io.BytesIO(); av.save(b,'JPEG',quality=88); b64=base64.b64encode(b.getvalue()).decode()
html=open(f'{RT}/html/loading.html',encoding='utf-8',errors='surrogateescape',newline='').read()
credit=('<div style="position:fixed;left:14px;bottom:12px;display:flex;align-items:center;font-family:Arial,sans-serif;color:#ddd;">'
        f'<img src="data:image/jpeg;base64,{b64}" style="width:48px;height:57px;border-radius:8px;border:2px solid #e10e0e;margin-right:10px;"/>'
        '<div><div style="font-weight:bold;font-size:14px;letter-spacing:1px;">TUXMod 1.133</div>'
        '<div style="font-size:12px;color:#e10e0e;">Modded By User</div>'
        '<div style="font-size:10px;color:#888;">a mod of GDroid</div></div></div>\r\n\r\n\t\t')
assert '<div id="spambox">' in html
html=html.replace('<div id="spambox">',credit+'<div id="spambox">',1)
open(f'{RT}/html/loading.html','w',encoding='utf-8',errors='surrogateescape',newline='').write(html)
changed+=['cfg/touch_default.cfg','html/loading.html']

# ---- 4. rebuild runtime.zip in original order
zo=zipfile.ZipFile('/home/claude/runtime.zip')
new='/home/claude/build/runtime_new.zip'
man=json.load(open('/home/claude/apk/assets/runtime-manifest.json'))
with zipfile.ZipFile(new,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as zn:
    for zi in zo.infolist():
        if zi.is_dir(): continue
        p=os.path.join(RT,zi.filename)
        data=open(p,'rb').read()
        ni=zipfile.ZipInfo(zi.filename,date_time=zi.date_time); ni.compress_type=zipfile.ZIP_DEFLATED; ni.external_attr=zi.external_attr
        zn.writestr(ni,data)
        if zi.filename in man:
            man[zi.filename]=hashlib.sha256(data).hexdigest()
        else:
            print('not in manifest:',zi.filename)
    for nf in NEWFILES:
        data=open(os.path.join(RT,nf),'rb').read()
        ni=zipfile.ZipInfo(nf,date_time=(2026,1,1,0,0,0)); ni.compress_type=zipfile.ZIP_DEFLATED
        zn.writestr(ni,data); man[nf]=hashlib.sha256(data).hexdigest()
json.dump(man,open('/home/claude/build/runtime-manifest.json','w'),indent=2)
h=hashlib.sha256(open(new,'rb').read()).hexdigest()
open('/home/claude/build/runtime.sha256','w').write(h+'\n')
shutil.copy(f'{RT}/cfg/touch_default.cfg','/home/claude/build/touch_default.cfg')
print('runtime.zip',os.path.getsize(new),h[:16])
