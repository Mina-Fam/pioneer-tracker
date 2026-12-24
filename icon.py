"""Draws logo.png and icon.ico: a gear that has had enough. Needs Pillow."""
from PIL import Image,ImageDraw,ImageFilter,ImageChops
import math
N=2048;S=1024;INK='#15161f'
def rgb(h):return tuple(int(h[i:i+2],16) for i in(1,3,5))
def mask(f):
    m=Image.new('L',(N,N));f(ImageDraw.Draw(m));return m
def shade(a,b,cx=.36,cy=.24,r=.95):             # light from the top left
    g=Image.radial_gradient('L').resize((int(N*r*2),)*2);G=Image.new('L',(N,N),255);G.paste(g,(int(N*(cx-r)),int(N*(cy-r))));return Image.composite(Image.new('RGB',(N,N),rgb(b)),Image.new('RGB',(N,N),rgb(a)),G)
def put(im,m,a,b,**k):im.paste(shade(a,b,**k),(0,0),m)
def shadow(im,m,dx,dy,blur,al,clip=None):
    s=ImageChops.offset(m,dx,dy).filter(ImageFilter.GaussianBlur(blur)).point(lambda v:int(v*al))
    if clip:s=ImageChops.multiply(s,clip)
    im.paste(Image.new('RGB',(N,N),(10,8,16)),(0,0),s)
TILE=mask(lambda d:d.rounded_rectangle((40,40,N-40,N-40),440,fill=255))
def spiral(d,x,y,r,turns,w,flip,c):
    n=900;R=r-w*.55
    for i in range(n+1):
        t=i/n;a=flip*(t*turns*2*math.pi)+.6;q=R*t;k=w*(.55+.45*t)/2;px,py=x+q*math.cos(a),y+q*math.sin(a);d.ellipse((px-k,py-k,px+k,py+k),fill=c)
def eye(im,x,y,r,flip,turns=2.6):
    o=mask(lambda d:d.ellipse((x-r-34,y-r-34,x+r+34,y+r+34),fill=255));shadow(im,o,0,26,30,.45);im.paste(Image.new('RGB',(N,N),rgb(INK)),(0,0),o)
    put(im,mask(lambda d:d.ellipse((x-r,y-r,x+r,y+r),fill=255)),'#ffffff','#cfd6ea',cx=(x-r*.3)/N,cy=(y-r*.4)/N,r=.34)
    spiral(ImageDraw.Draw(im),x,y,r*.93,turns,r*.19,flip,INK)
def bag(im,x,y,r,c):                            # tired bags under the eye
    d=ImageDraw.Draw(im)
    for k,w in((1.3,34),(1.52,26)):d.arc((x-r*k,y-r*k,x+r*k,y+r*k),58,122,fill=c,width=w)
def wave(im,x0,x1,y,amp,waves,w,c=INK):
    d=ImageDraw.Draw(im)
    for i in range(700):
        t=i/699;px=x0+(x1-x0)*t;py=y+amp*math.sin(t*waves*2*math.pi);d.ellipse((px-w/2,py-w/2,px+w/2,py+w/2),fill=c)
def start(a,b):
    im=Image.new('RGB',(N,N));put(im,TILE,a,b);return im
def end(im):
    r=im.convert('RGBA');r.putalpha(TILE);return r.resize((S,S),Image.LANCZOS)
def gear():                                        # a gear that has had enough
    im=start('#39405c','#191b28')
    def g(d,k=0):
        for i in range(8):
            a=math.pi/4*i+.2;c,s=math.cos(a),math.sin(a);p=[(620,-190-k),(865+k,-135-k),(865+k,135+k),(620,190+k)];d.polygon([(1024+u*c-v*s,1024+u*s+v*c) for u,v in p],fill=255)
        d.ellipse((1024-700-k,1024-700-k,1024+700+k,1024+700+k),fill=255)
    m=mask(g);shadow(im,m,0,50,60,.6);im.paste(Image.new('RGB',(N,N),rgb(INK)),(0,0),mask(lambda d:g(d,36)));put(im,m,'#ffc27a','#d5641f')
    E=((765,930,225,1),(1300,900,265,-1))
    for x,y,r,f in E:bag(im,x,y,r,'#a8461a')
    for x,y,r,f in E:eye(im,x,y,r,f,2.3)
    wave(im,830,1230,1440,36,2.5,44);return end(im)
logo=gear();logo.resize((512,512),Image.LANCZOS).save('logo.png');logo.resize((256,256),Image.LANCZOS).save('icon.ico',sizes=[(n,n) for n in(16,24,32,48,64,128,256)])
