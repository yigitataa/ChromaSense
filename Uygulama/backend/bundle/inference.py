"""ChromaSense, sRGB D65. Coordinates are zero based after EXIF rotation."""
from pathlib import Path
from functools import lru_cache
import io,json
import numpy as np
from PIL import Image,ImageOps,ImageColor,ImageCms
import tensorflow as tf

ROOT=Path(__file__).resolve().parent
D65=tf.constant([.95047,1.,1.08883],tf.float32)
XYZ=tf.constant([[.4124564,.3575761,.1804375],[.2126729,.7151522,.0721750],[.0193339,.1191920,.9503041]],tf.float32)
INV=tf.linalg.inv(XYZ)
K=6/29
def linear(v):
    return tf.where(v<=.04045,v/12.92,tf.pow(tf.maximum((v+.055)/1.055,0.),2.4))
def gamma(v):
    return tf.where(v<=.0031308,12.92*v,1.055*tf.pow(tf.maximum(v,0.),1/2.4)-.055)
def invf(t):
    return tf.where(t>K,t**3,3*K*K*(t-4/29))
def to_lab(rgb):
    rgb=tf.cast(rgb,tf.float32)
    xyz=tf.linalg.matmul(linear(rgb),XYZ,transpose_b=True)/D65
    f=tf.where(xyz>K**3,tf.pow(tf.maximum(xyz,0.),1/3),xyz/(3*K*K)+4/29)
    x,y,z=tf.unstack(f,axis=-1)
    return tf.stack([116*y-16,500*(x-y),200*(y-z)],axis=-1)
def to_rgb(lab):
    L,a,b=tf.unstack(tf.cast(lab,tf.float32),axis=-1)
    y=(L+16)/116
    xyz=invf(tf.stack([y+a/500,y,y-b/200],-1))*D65
    return tf.clip_by_value(gamma(tf.linalg.matmul(xyz,INV,transpose_b=True)),0.,1.)
def gray(L):
    return 255.*tf.clip_by_value(gamma(invf((tf.cast(L,tf.float32)+16)/116)),0.,1.)
def box(rgb,size):
    h,w=tf.unstack(tf.shape(rgb)[:2])
    scale=tf.cast(size,tf.float32)/tf.cast(tf.maximum(h,w),tf.float32)
    nh,nw=tf.unstack(tf.maximum(1,tf.cast(tf.round(tf.cast([h,w],tf.float32)*scale),tf.int32)))
    y,x=(size-nh)//2,(size-nw)//2
    img=tf.image.resize(tf.cast(rgb,tf.float32),[nh,nw],antialias=True)
    packed=tf.image.pad_to_bounding_box(tf.concat([img,tf.ones_like(img[...,:1])],-1),y,x,size,size)
    return packed,tf.stack([y,x,nh,nw])
def image_rgb(image):
    if isinstance(image,Image.Image): im=ImageOps.exif_transpose(image)
    else:
        with Image.open(image) as f: im=ImageOps.exif_transpose(f)
    icc=im.info.get('icc_profile')
    if icc:
        try:
            return ImageCms.profileToProfile(im,ImageCms.ImageCmsProfile(io.BytesIO(icc)),
                                             ImageCms.createProfile('sRGB'),outputMode='RGB')
        except (ValueError,OSError,ImageCms.PyCMSError): pass
    return im.convert('RGB')
@lru_cache(maxsize=3)
def load(key=None):
    cfg=json.loads((ROOT/'configs/inference.json').read_text())
    key=key or cfg['winner']
    if key not in cfg['models']: raise ValueError('Model A, B or C required')
    return tf.keras.models.load_model(ROOT/'models'/(key+'.keras'),compile=False,safe_mode=True),cfg['models'][key]
def predict_ab(model,g,hints,flip):
    p=model([g,hints],training=False)
    if flip:
        q=model([tf.reverse(g,[2]),tf.reverse(hints,[2])],training=False)
        p=(p+tf.reverse(q,[2]))*.5
    return tf.cast(p,tf.float32)*128.
def colorize(image,hints=(),saturation=1.,flip=None,key=None):
    if not 0<=saturation<=2: raise ValueError('Saturation must be in [0,2]')
    model,cfg=load(key)
    size=cfg['size']
    im=image_rgb(image)
    w,h=im.size
    packed,rect=box(tf.convert_to_tensor(np.asarray(im),tf.float32)/255.,size)
    y,x,nh,nw=map(int,rect)
    g=gray(to_lab(packed[...,:3])[...,:1])
    marks=np.zeros((size,size,3),np.float32)
    for u,v,c in hints:
        if not (0<=u<w and 0<=v<h): raise ValueError('Hint outside image')
        color=np.asarray(ImageColor.getrgb(c)[:3],np.float32)/255.
        ab=to_lab(color[None,:]).numpy()[0,1:]/128.
        i=x+min(nw-1,int((u+.5)*nw/w)); j=y+min(nh-1,int((v+.5)*nh/h))
        marks[max(y,j-2):min(y+nh,j+3),max(x,i-2):min(x+nw,i+3)]=[*ab,1.]
    p=predict_ab(model,g[None],tf.constant(marks[None]),cfg['flip'] if flip is None else flip)
    p=p[0,y:y+nh,x:x+nw].numpy()*saturation
    if not np.isfinite(p).all(): raise FloatingPointError('Invalid prediction')
    planes=[Image.fromarray(p[...,i]).resize((w,h),Image.Resampling.BILINEAR) for i in (0,1)]
    out=Image.new('RGB',(w,h))
    # Limit peak memory for high-resolution scans.
    for start in range(0,h,256):
        r=(0,start,w,min(start+256,h))
        L=to_lab(tf.cast(np.asarray(im.crop(r)),tf.float32)/255.)[...,:1]
        ab=np.stack([np.asarray(a.crop(r)) for a in planes],-1)
        rgb=to_rgb(tf.concat([L,ab],-1)).numpy()
        out.paste(Image.fromarray(np.rint(rgb*255).astype(np.uint8)),(0,start))
    return out
