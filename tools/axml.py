import struct
def parse_pool(d,pos):
    t,hs,sz,cnt,sc,fl,ss,sts=struct.unpack('<HHIIIIII',d[pos:pos+28])
    utf8=bool(fl&0x100)
    offs=struct.unpack('<%dI'%cnt,d[pos+28:pos+28+4*cnt])
    strs=[]
    for o in offs:
        p=pos+ss+o
        if utf8:
            l=d[p];p+=1
            if l&0x80:p+=1
            bl=d[p];p+=1
            if bl&0x80: bl=((bl&0x7f)<<8)|d[p];p+=1
            strs.append(d[p:p+bl].decode('utf8','replace'))
        else:
            l=struct.unpack('<H',d[p:p+2])[0]
            if l&0x8000: raise ValueError('long str')
            strs.append(d[p+2:p+2+l*2].decode('utf-16le'))
    return strs,utf8,(t,hs,sz,cnt,sc,fl,ss,sts)
