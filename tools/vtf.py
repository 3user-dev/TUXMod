import struct, numpy as np

def _dxt_color_block(c0, c1, bits, alpha_mode):
    def c565(c):
        r=(c>>11)&31; g=(c>>5)&63; b=c&31
        return np.array([(r<<3)|(r>>2),(g<<2)|(g>>4),(b<<3)|(b>>2)],dtype=np.int32)
    p0,p1=c565(c0),c565(c1)
    cols=[p0,p1]
    if c0>c1 or alpha_mode:
        cols+= [(2*p0+p1)//3,(p0+2*p1)//3]
    else:
        cols+= [(p0+p1)//2,np.zeros(3,dtype=np.int32)]
    out=np.zeros((4,4,3),dtype=np.uint8)
    for i in range(16):
        out[i//4,i%4]=cols[(bits>>(2*i))&3]
    return out

def decode_dxt5(data,w,h):
    img=np.zeros((h,w,4),dtype=np.uint8)
    bw,bh=w//4,h//4
    off=0
    for by in range(bh):
        for bx in range(bw):
            a0,a1=data[off],data[off+1]
            abits=int.from_bytes(data[off+2:off+8],'little')
            c0,c1,cb=struct.unpack('<HHI',data[off+8:off+16])
            off+=16
            if a0>a1:
                al=[a0,a1]+[((7-i)*a0+i*a1)//7 for i in range(1,7)]
            else:
                al=[a0,a1]+[((5-i)*a0+i*a1)//5 for i in range(1,5)]+[0,255]
            blk=_dxt_color_block(c0,c1,cb,True)
            for i in range(16):
                img[by*4+i//4,bx*4+i%4,:3]=blk[i//4,i%4]
                img[by*4+i//4,bx*4+i%4,3]=al[(abits>>(3*i))&7]
    return img

def read_vtf_rgba(path):
    d=open(path,'rb').read()
    hs=struct.unpack('<I',d[12:16])[0]
    w,h=struct.unpack('<HH',d[16:20])
    fmt=struct.unpack('<i',d[52:56])[0]
    mips=d[56]
    lfmt=struct.unpack('<i',d[57:61])[0]; lw,lh=d[61],d[62]
    off=hs
    if lw and lh and lfmt==13: off+=((lw+3)//4)*((lh+3)//4)*8
    if fmt==15:
        # mips stored smallest -> largest
        sizes=[]
        for m in range(mips):
            mw,mh=max(w>>m,1),max(h>>m,1)
            sizes.append(max(mw//4,1)*max(mh//4,1)*16)
        skip=sum(sizes[1:])
        return decode_dxt5(d[off+skip:off+skip+sizes[0]],w,h)
    if fmt==0:
        skip=0
        for m in range(1,mips):
            mw,mh=max(w>>m,1),max(h>>m,1); skip+=mw*mh*4
        arr=np.frombuffer(d[off+skip:off+skip+w*h*4],dtype=np.uint8).reshape(h,w,4)
        return arr.copy()
    raise ValueError(fmt)

def write_rgba8888_vtf(path, rgba, template_path):
    """Write uncompressed RGBA8888 single-mip VTF using the header of an existing RGBA8888 template."""
    h,w=rgba.shape[:2]
    t=open(template_path,'rb').read()
    hs=struct.unpack('<I',t[12:16])[0]
    hdr=bytearray(t[:hs])
    hdr[16:20]=struct.pack('<HH',w,h)
    hdr[56]=1
    open(path,'wb').write(bytes(hdr)+rgba.astype(np.uint8).tobytes())
