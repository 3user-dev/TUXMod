import struct, zlib, hashlib, pickle, zipfile, os, datetime
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, padding

APK='/mnt/user-data/uploads/GDroid-0_1_31.apk'
OUT='/mnt/user-data/outputs/TUXMod-1.133.apk'
replace,rename=pickle.load(open('patched.pkl','rb'))
zin=zipfile.ZipFile(APK); raw=open(APK,'rb')

# --- signing key (persisted so later builds can update the same install)
if not os.path.exists('tuxmod-key.pem'):
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'TUXMod'),x509.NameAttribute(NameOID.ORGANIZATION_NAME,'By User')])
    now=datetime.datetime(2026,12,5)
    cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
          .serial_number(x509.random_serial_number()).not_valid_before(now).not_valid_after(now+datetime.timedelta(days=36500))
          .sign(key,hashes.SHA256()))
    open('tuxmod-key.pem','wb').write(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    open('tuxmod-cert.pem','wb').write(cert.public_bytes(serialization.Encoding.PEM))
key=serialization.load_pem_private_key(open('tuxmod-key.pem','rb').read(),None)
cert=x509.load_pem_x509_certificate(open('tuxmod-cert.pem','rb').read())

# --- build entries
entries=[]  # dict(name, method, crc, csize, usize, data, time, date)
def mk(name,data,method,zi_time,zi_date):
    if method==8:
        c=zlib.compressobj(9,zlib.DEFLATED,-15); cd=c.compress(data)+c.flush()
    else: cd=data
    return dict(name=name,method=method,crc=zlib.crc32(data)&0xffffffff,csize=len(cd),usize=len(data),data=cd,time=zi_time,date=zi_date)
def rawentry(zi):
    raw.seek(zi.header_offset)
    sig,ver,fl,meth,t,d,crc,cs,us,nl,el=struct.unpack('<IHHHHHIIIHH',raw.read(30))
    raw.seek(zi.header_offset+30+nl+el); data=raw.read(zi.compress_size)
    return dict(name=zi.filename,method=zi.compress_type,crc=zi.CRC,csize=zi.compress_size,usize=zi.file_size,data=data,time=t,date=d)
dos=lambda zi:( zi.date_time[3]<<11|zi.date_time[4]<<5|zi.date_time[5]//2, (zi.date_time[0]-1980)<<9|zi.date_time[1]<<5|zi.date_time[2])
done=set()
for zi in zin.infolist():
    nm=zi.filename
    if nm.startswith('META-INF/') and nm.rsplit('.',1)[-1] in('SF','RSA','DSA','EC') or nm=='META-INF/MANIFEST.MF': continue
    t,d=dos(zi)
    if nm in rename:
        nn,data=rename[nm]; entries.append(mk(nn,data,8,t,d)); continue
    if nm in replace:
        meth=0 if nm=='resources.arsc' else 8
        entries.append(mk(nm,replace[nm],meth,t,d)); done.add(nm); continue
    entries.append(rawentry(zi))
assert done==set(replace), set(replace)-done

# --- write zip with 4-byte alignment for stored entries
buf=bytearray(); cd=bytearray()
for e in entries:
    nb=e['name'].encode(); off=len(buf)
    extra=b''
    if e['method']==0:
        pad=(-(off+30+len(nb)+4))%4096 if False else (-(off+30+len(nb)))%4
        extra=b'\0'*pad
    buf+=struct.pack('<IHHHHHIIIHH',0x04034b50,20,0,e['method'],e['time'],e['date'],e['crc'],e['csize'],e['usize'],len(nb),len(extra))+nb+extra+e['data']
    cd+=struct.pack('<IHHHHHHIIIHHHHHII',0x02014b50,20,20,0,e['method'],e['time'],e['date'],e['crc'],e['csize'],e['usize'],len(nb),0,0,0,0,0,off)+nb
sb_off=len(buf)

# --- APK Signature Scheme v2
def eocd(cd_off): return struct.pack('<IHHHHIIH',0x06054b50,0,0,len(entries),len(entries),len(cd),cd_off,0)
def chunks(b):
    for i in range(0,len(b),1<<20): yield b[i:i+(1<<20)]
def digest(sec1,sec2,sec3):
    ds=[]
    for part in (sec1,sec2,sec3):
        for c in chunks(part): ds.append(hashlib.sha256(b'\xa5'+struct.pack('<I',len(c))+c).digest())
    return hashlib.sha256(b'\x5a'+struct.pack('<I',len(ds))+b''.join(ds)).digest()
dg=digest(bytes(buf),bytes(cd),eocd(sb_off))
L=lambda b:struct.pack('<I',len(b))+b
algo=0x0103
digests=L(struct.pack('<I',algo)+L(dg))
certs=L(cert.public_bytes(serialization.Encoding.DER))
signed=L(digests)+L(certs)+L(b'')
sig=key.sign(signed,padding.PKCS1v15(),hashes.SHA256())
pub=key.public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
signer=L(signed)+L(L(struct.pack('<I',algo)+L(sig)))+L(pub)
v2=L(L(signer))
pair=struct.pack('<QI',len(v2)+4,0x7109871a)+v2
block=struct.pack('<Q',len(pair)+24)+pair+struct.pack('<Q',len(pair)+24)+b'APK Sig Block 42'
final=bytes(buf)+block+bytes(cd)+eocd(sb_off+len(block))
os.makedirs('/mnt/user-data/outputs',exist_ok=True)
open(OUT,'wb').write(final)
print('written',len(final))
