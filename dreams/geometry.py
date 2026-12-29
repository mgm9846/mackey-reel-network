"""Compute depth mesh inputs, sky, glazing and liquid surfaces from each new frame."""
import os, subprocess as sp, sys, hashlib, math
from pathlib import Path
import numpy as np
import onnxruntime as ort
from PIL import Image,ImageFilter
from stories import make_start

MODELS={
    'seg': ('Xenova/segformer-b0-finetuned-ade-512-512','d3e5499fa8701ff0453ca940a8dfeae39b2f1504',
            '3e5c18a4be395f16646438d54c42377ddc202edfa33d5eced0c9506de75c44c2'),
    'd': ('onnx-community/depth-anything-v2-small','4472b7362082ad9968fee890ca0f1e5aca36b93d',
          'afb6a5c28f3b6bf1618c6e43f02073ef9dfdc70e937502d51603e57b0a1df10c')
}
def load_models(folder):
    folder.mkdir(exist_ok=True,parents=True); out={}
    opts=ort.SessionOptions();opts.intra_op_num_threads=3;opts.inter_op_num_threads=1
    for name,(project,rev,digest) in MODELS.items():
        f=folder/(name+'.onnx')
        if not f.exists():
            sp.run(['curl','-fsSL','--retry','3','--max-time','120','-o',str(f),
                  f'https://huggingface.co/{project}/resolve/{rev}/onnx/model.onnx'],check=True)
        if hashlib.sha256(f.read_bytes()).hexdigest()!=digest:raise ValueError('Model checksum error')
        out[name]=ort.InferenceSession(str(f),sess_options=opts,providers=['CPUExecutionProvider'])
    return out
def pred(m,im,size):
    a=np.array(im.resize(size,Image.Resampling.BICUBIC),np.float32)/255
    a=((a-[.485,.456,.406])/[.229,.224,.225]).transpose(2,0,1).astype('f')
    return m.run(None,{'pixel_values':a[None]})[0][0]

def fields(models,pic,weather,number,index,folder):
    dep=pred(models['d'],pic,(392,686))
    lo,hi=np.percentile(dep,[1,99])
    if hi-lo<.08:raise ValueError('Depth too shallow')
    seg=pred(models['seg'],pic,(384,672)).argmax(axis=0)
    if number>=3 and (seg==12).mean()>.028:raise RuntimeError('Human figure in an empty scene')
    w,h=540,960
    def scaled(a,blur=0):
        b=Image.fromarray((np.clip(a,0,1)*255).astype('uint8')).resize((w,h),Image.Resampling.BILINEAR)
        if blur:b=b.filter(ImageFilter.GaussianBlur(blur))
        return np.asarray(b,dtype='f')/255
    D=scaled((dep-lo)/(hi-lo),2.1)
    def m(*ids):return scaled(np.isin(seg,ids),2)
    x,y=np.meshgrid((np.arange(w)+.5)/w,(np.arange(h)+.5)/h)
    def edge(f,b=.006):return np.clip(.5+f/b,0,1)
    def rect(a,b,c,d):return edge(np.minimum.reduce([x-a,c-x,y-b,d-y]))
    def ellipse(a,b,c,d):return edge(1-((x-a)/c)**2-((y-b)/d)**2,.06)
    def poly(*verts):
        val=np.zeros_like(x)
        ax,ay=verts[-1]
        for bx,by in verts:
            if ay!=by:val+=((y<ay)!=(y<by))&(x<(bx-ax)*(y-ay)/(by-ay)+ax)
            ax,ay=bx,by
        return val%2
    def line(a,b,c,d,size=.009):return edge(np.abs(x-a-(c-a)*(y-b)/(d-b))-size)
    sky=m(2);out=m(1,2,4,8,9,16,21,26,48,60,68,72,128);glass=m(8,58)
    veg=m(4,9,17,66,72)
    water=m(21,26,60,104,109,128)*edge(y-.33,.07)
    if weather in ('water','mist'):water=np.maximum(water,m(37)*edge(y-.5))
    glow=m(36,49,71,82,85,87,89)
    if number==0:
        if index==0:out=np.ones_like(x)
        if index==1:out=poly((.225,.636),(.224,.405),(.483,.181),(.792,.416),(.791,.635))*line(.486,0,.493,1,.019)
        if index==2:out=poly((.236,.101),(.763,.128),(.773,.575),(.728,.553),(.678,.630),(.25,.676))*line(.417,0,.434,1,.011)*line(.592,0,.604,1,.012)*edge(np.abs(y-.24-.02*x)-.009)*edge(np.abs(y-.482+.012*x)-.009)
        if index==3:out=ellipse(.510,.424,.182,.105)
        if index==4:out=poly((.514,.201),(.87,.165),(.868,.490),(.726,.480),(.516,.329))
        if index==5:out=(y<.62)*edge(.38-D,.09)*(1-m(0,7,38))*(1-((np.array(pic.resize((w,h))).mean(2)<47)*.95))
        water*=0
    if number==1:
        if index==0:water=rect(0,.526,1,.99)*edge(.949-y+.028*x)
        if index==1:water=poly((.145,.463),(.862,.461),(1,.517),(1,.97),(.009,.78),(.006,.712))
        if index==2:water=edge(y-.746-.025*(2*x-1)**2)
        if index==3:water=poly((.30,.678),(.714,.678),(.976,.929),(.037,.929))
        if index==4:water=poly((0,.62),(.22,.566),(.79,.598),(.995,.688),(.8,.98),(.04,.779))
        if index==5:water=poly((.01,.591),(.315,.565),(.925,.553),(1,.585),(.995,.86),(.64,.918),(.11,.942),(0,.923))
    if number==2:
        if index==0:out=edge(.745-y,.02)
        if index==1:out=poly((.003,.009),(.335,.063),(.356,.475),(.015,.513))+poly((.423,.096),(.633,.132),(.609,.445),(.409,.46))
        if index==2:water=rect(0,.48,1,.65)*edge(np.abs(x-.53)-.105-(y-.48)*.9)*edge(1-m(19,69)-.45)
        if index==3:sky=poly((.003,0),(.371,0),(.776,.25),(.684,.33),(.398,.427),(.003,.261))
        if index==4:out=poly((.007,.008),(.54,.11),(.536,.486),(.134,.445),(.009,.482))
        if index==5:water=rect(.0,.415,1,.55)*(1-m(20,33,15))
    rain=out if weather in ('snow','rain','storm') else glass
    if weather in ('rain','snow','storm') and rain.mean()<.025:rain=np.maximum(sky,edge(.28-D,.18))
    if weather=='water' and water.mean()<.025:raise RuntimeError('Water story lacks visible water')
    ylight=np.array(pic.resize((w,h)),np.float32)/255
    lit=np.maximum(glow*.72, np.clip((ylight[:,:,0]-ylight[:,:,2]-.02)*3,0,1)*edge(ylight[:,:,0]-.78,.24))
    emit=scaled(lit,12)
    masks=np.stack([D,water,rain,sky,emit,veg,m(49,113),m(18,149)],axis=-1)
    folder.mkdir(exist_ok=True,parents=True)
    (np.clip(masks,0,1)*255+.5).astype('uint8').tofile(folder/('f%d.bin'%index))
    np.asarray(pic.resize((1080,1920),Image.Resampling.LANCZOS)).tofile(folder/('i%d.rgb'%index))
    print('Depth',number,index,'water/window/sky/trees %s'%np.round(masks.mean((0,1))[[1,2,3,5]],3),flush=True)
failed_index=-1
def prepare(models,root,s,work):
    global failed_index
    for i,c in enumerate(s['scenes']):
        failed_index=i
        with Image.open(root/s['id']/('%d.jpg'%i)) as im:fields(models,im.convert('RGB'),c['weather'],s['number'],i,work/s['id'])
if __name__=='__main__':
    models=load_models(Path(sys.argv[1]))
    for n in range(3):prepare(models,Path(sys.argv[2]),make_start(n),Path(sys.argv[3]))

