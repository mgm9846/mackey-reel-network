// Perspective camera, projected depth surfaces, procedural water, mist, light and particles.
// Field order in the half-resolution volume matches geometry.py.
#include <cmath>
#include <algorithm>
#include <vector>
#include <string>
#include <fstream>
#include <random>
#include <cstdio>
#include <cstdlib>
#include <cstdint>
using namespace std;
using byte_t=unsigned char;
constexpr int W=1080,H=1920,L=540,B=960;
constexpr float tau=6.28318530718f;
constexpr int cut[]={0,76,190,303,398,493,588,600};
int ep,scene,quality,seedval;
string weather;
byte_t tex[W*H*3],mask[L*B*8],frame[H*W*3];
float lut[65536],noisegrid[256*256];
inline float S(float x){return lut[int(x*10430.37835f)&65535];}
inline float C(float x){return S(x+1.57079633f);}
inline float sat(float x){return max(0.f,min(1.f,x));}
inline float sq(float x){return x*x;}
inline float ramp(float a,float b,float x){float t=sat((x-a)/(b-a));return t*t*(3-2*t);}
inline float blend(float a,float b,float k){return a+(b-a)*k;}
inline int ch(float x){return int(min(255.f,max(0.f,x+.5f)));}
inline float fract(float x){return x-floorf(x);}
inline float noise(float x,float y){
 x+=2048;y+=2048;int ix=int(x),iy=int(y);
 float u=x-ix,v=y-iy; u=u*u*(3-2*u);v=v*v*(3-2*v);
 auto a=noisegrid+((iy&255)<<8),b=noisegrid+(((iy+1)&255)<<8);
 return blend(blend(a[ix&255],a[(ix+1)&255],u),blend(b[ix&255],b[(ix+1)&255],u),v);
}
struct P{float r,g,b;};
inline P operator+(P a,P b){return {a.r+b.r,a.g+b.g,a.b+b.b};}
inline P operator*(P a,float x){return {a.r*x,a.g*x,a.b*x};}
inline P color(byte_t*p){return {float(*p),float(p[1]),float(p[2])};}
inline void save(byte_t*p,P a){p[0]=ch(a.r);p[1]=ch(a.g);p[2]=ch(a.b);}
inline P sample(float u,float v){
 u=max(0.f,min(W-1.05f,u));v=max(0.f,min(H-1.05f,v));int x=u,y=v;
 auto p=tex+(y*W+x)*3;u-=x;v-=y;
 return (color(p)*(1-u)+color(p+3)*u)*(1-v)+(color(p+W*3)*(1-u)+color(p+W*3+3)*u)*v;
}
inline byte_t* M(float u,float v){return mask+8*(min(B-1,max(0,int(v*.5f)))*L+min(L-1,max(0,int(u*.5f))));}
inline float depth(float u,float v){
 float a=min(L-1.05f,max(0.f,u*.5f)),b=min(B-1.05f,max(0.f,v*.5f));int x=a,y=b;
 auto p=mask+8*(y*L+x);return blend(blend(p[0],p[8],a-x),blend(p[8*L],p[8*(L+1)],a-x),b-y)*.00392156862745f;
}
mt19937 mt;
float rnd(){return float(mt()>>8)/16777216.f;}
struct Particle{float x,y,z,speed,radius,alpha,phase;};
vector<Particle> drops;
float shore[W],seaTop;
bool steam,snow,rain,stars,mist,wind,isPool,exterior,aurora,midnight,arcade,wheel,pond,opener;
void prepare(){
 mt.seed(seedval+scene*157);
 for(float& a:noisegrid)a=rnd();
 steam=weather=="steam";rain=weather=="rain"||weather=="storm";snow=weather=="snow";stars=weather=="stars";
 mist=weather=="mist";wind=weather=="wind";isPool=weather=="water";
 opener=scene==0;aurora=ep==0&&scene==5;midnight=ep==1&&scene==3;
 arcade=ep==2&&scene==4;wheel=ep==2&&scene==2;exterior=opener||weather=="storm";
 pond=ep==1&&scene==4;
 drops.clear();
 for(int i=0;i<2600;i++){
  float z=rnd(),w=rnd();
  drops.push_back({rnd(),rnd(),z,.5f+rnd(),.35f+2.2f*sq(z)+1.15f*w,.16f+.72f*rnd(),rnd()*tau});
 }
 seaTop=H;for(int x=0;x<W;x++){
   int y=20;
   while(y<H-1&&M(x,y)[1]<120)y+=2;
   shore[x]=float(y);seaTop=min(seaTop,float(y));
 }
}
// Camera rays meet a continuous depth surface. Reprojecting from the displaced
// camera keeps the architecture straight and gives closer objects faster travel.
struct Camera{
 float dolly,slide,rise,roll,pan,tilt;
 Camera(float p,float t){
   float d=(scene+ep)%2==0?1:-1;
   float u=p-.5f;
   dolly=1.049f+.012f*u;
   slide=d*(13.5f*u+1.15f*S(t*1.4f));rise=-7.4f*u+.4f*S(t*1.7f);
   roll=.0007f*S(t*1.17f);
   pan=d*(opener?15.f:9.f)*u;tilt=-8.f*u;
 }
 inline void project(float x,float y,float& u,float& v) const{
  float xx=x-540,yy=y-960;
  float a=(xx+yy*roll)/dolly+540+pan,b=(yy-xx*roll)/dolly+960+tilt;
  float d=depth(a,b);
  float du=slide-(dolly-1.049f)*xx,dv=rise-(dolly-1.049f)*yy;
  float e=depth(a+du*d,b+dv*d);
  u=a+du*(.22f*d+.78f*e);v=b+dv*(.22f*d+.78f*e);
 }
};
float timeS;
inline P wave(float u,float v,float weight,float dep){
 // Perspective wave fronts with three short crossed waves and a traveling swell.
 float d=max(0.f,v-seaTop);
 float rz=1/(.32f+d*.00112f),rx=(u-540)*.0017f*rz;
 float t=timeS;
 float a=12.6f*rz-2.85f*t+4.7f*rx,b=32.7f*rz+3.12f*t-8.1f*rx;
 float c=70.5f*rz-4.7f*t+15.6f*rx+.51f*S(a);
 float sx=.55f*S(a)+.34f*S(b)+.18f*S(c);
 float sy=.51f*C(a)+.35f*C(b)+.24f*C(c)+.08f*C(c*1.8f+2.1f*t);
 float strength=(1.4f+3.2f*dep+min(d,600.f)*.006f)*weight;
 P local=sample(u+sx*strength*1.53f,v+sy*strength);
 float glitter=sat((sy+.22f*sx-.57f)*2.28f);
 float caustic=1-sat(abs(.50f*S(a+sy)+.38f*S(c*.51f+sx)+.32f*C(b*.87f))*6.f);
 P r=sample(u+sx*strength*2.8f,seaTop-.65f*d+sy*strength*3.1f);
 float f=weight*(.046f+.058f*sy+.062f*glitter);
 return local*(1-f+.040f*weight*sy)+r*(f*.82f)+P{.72f,.94f,1}*((4+local.g*.036f)*caustic*weight+sq(glitter)*weight*18);
}
inline void draw(float u,float v,float x,float y,byte_t *dest){
 const auto m=M(u,v);
 const float t=timeS,wet=m[1]/255.f,sky=m[3]/255.f,air=m[2]/255.f;
 float s=u/W,h=v/H;
 float du=0,dv=0;
 if(m[5]>0||m[7]>0){
   float j=(m[5]+m[7]*1.35f)/255.f;
   du=j*(1.18f*S(t*1.8f+v*.0117f)+.52f*S(t*3.4f+u*.016f+v*.021f));
   dv=j*.57f*C(t*2.27f+u*.019f+v*.015f);
 }
 if(sky>0){du+=sky*(t-1.6f)*2.44f;dv+=sky*(t-1.6f)*.46f;}
 if(m[6]>30){
  float heat=(m[6]/255.f)*sat((tex[(int(v)*W+int(u))*3]-130)/105.f);
  du+=heat*S(t*13+h*72)*2;dv+=heat*(C(t*19+s*83)*4+2*S(t*12+s*43));
 }
 P pix=wet>.002f?wave(u,v,wet,m[0]/255.f):sample(u+du,v+dv);
 if(wet>0&&pix.b>pix.r*1.16f){
  float f=(pix.b-pix.r)/255.f;
  float ref=.08f*wet*f*(S(h*95.f+2.1f*t+3*S(s*23+t))+.66f*C(55*s-2.7f*t+8*C(h*21-t)));
  pix=pix*(1+ref);
 }
 if(aurora&&air>0&&h<.49f){
  float curtain=h-.26f-.035f*S(12*s+t*.8f)-.026f*C(21*s-t*.62f);
  float a=(.32f+noise(s*19+t*.5f,h*2+t*.17f))*(1-ramp(.025f,.20f,abs(curtain)))*air;
  pix=pix+P{.18f,1,.73f}*(a*(8+22*sq(S(3.84f*s+t*.73f))));
 }
 if(midnight&&h<.65f){
  float r=(s-.56f)/(.14f+h*.88f);
  float a=sq(sq(sat(.5f+.31f*C(r*12+t*.36f)+.18f*S(43*r-t)+.1f*C(r*68+t*1.4f))));
  float f=a*sat((pix.b-pix.r)/68.f)*ramp(.66f,.32f,h);
  pix=pix+P{.53f,.9f,1}*(32*f);
 }
 if(mist||pond||steam){
  float band=pond?.61f:((seaTop<1670)?seaTop/H+.012f:.47f);
  float delta=abs(h-band-.024f*S(7*s+t*.8f));
  if(delta<.22f){
   float flow=noise(7*s-t*.46f,h*13+t*.65f)*.65f+.35f*noise(21*s-.5f*t,h*23+t*1.1f);
   float f=(1-ramp(.008f,.195f,delta))*sq(flow)*(.31f+.07f*S(5*s+t*.97f))*(1-m[0]*.003f);
   pix=pix*(1-f)+P{204,220,229}*f;
  }
 }
 float l=m[4]/255.f;
 if(l>0){
  float k=1+.043f*S(t*4+u*.009f)+.021f*S(t*9.1f+v*.013f)+.008f*C(t*14+s*17);
  if(rain||arcade)k+=.046f*C(t*3.8f+u*.019f);
  pix=pix*(1+l*(k-1))+P{1,.71f,.38f}*(l*(4.8f+(k-1)*80));
 }
 if(arcade||(ep==0&&scene==4)){
  float f=sat((pix.b-pix.r)*.017f)*sat((pix.g-55)*.02f)*sat((h-.21f)*6);
  if(ep==0&&scene==4)f*=ramp(.58f,.71f,h);
  pix=pix+P{.63f,.8f,1}*((9*S(9*t+u*.007f)+5*S(t*28+v*.083f))*f);
 }
 if(wheel){
  float r=sqrtf(sq(u-574)+sq(v-738));
  if(r<161&&r>62){
   float a=atan2f(v-738,u-574);
   float f=ramp(35,3,abs(r-126))*sq(sat(S(a*6-t*4.42f)));
   pix=pix+P{1,.66f,.29f}*(f*37);
  }
 }
 float shade=1-.065f*(sq(2*s-1)+sq(2*h-1))-.02f;
 if(opener)shade*=1-.19f*ramp(.33f,.065f,abs(h-.414f));
 pix=pix*shade;
 save(dest,pix);
}
inline void dot(float x,float y,float r,float vlen,float dx,P c,float op,int kind=0){
 float rr=r+.65f;
 int j0=max(0,int(y-rr)),j1=min(H-1,int(y+rr+vlen));
 float inv=1/(r*r+.11f);
 for(int j=j0;j<=j1;j++){
  float l=clamp(j-y,0.f,vlen),dy=j-y-l,xx=x-dx*l;
  for(int i=max(int(xx-rr),0);i<=min(W-1,int(xx+rr));i++){
   float a=sat(1-(sq(i-xx)+dy*dy)*inv);
   auto p=frame+(j*W+i)*3;
   float f=a*op*(kind?1.f:.35f+.65f*a);
   save(p,color(p)*(1-f)+c*f);
  }
 }
}
void accents(Camera&cam,float t){
 // Snow is emitted behind glass, scaled by distance and integrated over a short shutter.
 if(rain||snow)for(auto& p:drops){
    float z=p.z,sp=p.speed;
    float u=fract(p.x+t*(.012f+.013f*z)+.012f*S(t*sp*1.6f+p.phase))*(W+80)-40;
    float v=fract(p.y+t*(rain?.52f:.046f+.063f*z)*sp)*(H+160)-80;
    if(v<0||v>=H||u<0||u>=W)continue;
    float a,b;cam.project(u,v,a,b);
    auto m=M(a,b);
    float maskAlpha=m[2]/255.f;
    if(maskAlpha<.07f)continue;
    float alpha=p.alpha*maskAlpha*(.73f+.25f*S(p.phase+1.8f*t));
    if(snow){
      float r=(exterior?1.44f:1.12f)*(p.radius+.59f);
      if(z>.958f){r*=2.15f;alpha*=.41f;}
      dot(u,v,r,z*1.4f,.24f,{239,245,255},alpha);
    }else if(p.x<.75f||p.x>.84f){
      dot(u,v,.96f+z*.72f,(6+32*z)*sp,.14f+.07f*S(.7f*t),{199,222,245},alpha*.44f,1);
    }
 }
 if(rain){
  for(int a=0;a<540;a++){
   auto p=drops[a];
   float t1=t*(.21f+.36f*p.z)+p.phase;
   float q=.5f+.5f*S(t1*4);
   float x=p.x*W+1.7f*S(t1*2.7f);
   float y=fract(p.y+t*.011f*p.speed+sq(p.z)*(.033f*t+.016f*S(3*t1)))*H;
   if(y<18||y>=H-24||x<18||x>W-20)continue;
   float u,v;cam.project(x,y,u,v);
   float vis=M(u,v)[2]/255.f;if(vis<.3f)continue;
   float r=1.2f+.92f*p.radius+2.6f*sq(p.z),ry=r*(1.14f+q*.62f);
   for(int b=int(y-ry);b<y+ry;b++)for(int i=int(x-r);i<=x+r;i++){
    float dx=(i-x)/r,dy=(b-y)/ry,d=dx*dx+dy*dy;if(d>=1)continue;
    float edge=ramp(.98f,.61f,d);
    P source=sample(u-10*dx,v-13*dy+6);
    auto k=frame+(b*W+i)*3;
    float hl=sq(sat(1-8*(sq(dx+.24f)+sq(dy-.48f))));
    P n=source*(.81f+.15f*edge)+P{.92f,1,1}*(hl*114+15*sq(sat(dy)));
    float f=.74f*vis*ramp(1,.79f,d);
    save(k,n*f+color(k)*(1-f));
   }
  }
 }
 if(stars||aurora||midnight){
  for(int a=0;a<1220;a++){
   auto p=drops[a];float u=p.x*W,v=p.y*H*.7f,xx,yy;cam.project(u,v,xx,yy);
   float f=M(xx,yy)[aurora?2:3]/255.f;
   if(midnight)f=ramp(.69f,.28f,v/H)*.65f;
   if(f<.1f)continue;
   float z=sq(.55f+.44f*S(t*p.speed*2.3f+p.phase));
   dot(u,v,(midnight?1.72f:1.1f)+p.z*1.45f,0,0,{230,244,255},z*f*(midnight?.41f:.91f));
  }
  if(stars&&t>1.13f&&t<2.13f){
   float u=t-1.13f;
   for(int i=0;i<86;i++){
    float x=230+410*u-i*2.1f,y=98+244*u-i*1.25f,a,b;cam.project(x,y,a,b);
    float c=M(a,b)[3]/255.f*sq(1-i/87.f)*sat(S(u*3.14159f));
    if(c>0)dot(x,y,2.3f,0,0,{233,248,255},c);
   }
  }
 }
 if(wheel){
  for(int i=0;i<64;i++){
    float a=tau*i/64.f,u=574+127*C(a),v=738+127*S(a);
    float x=u+(.048f*(u-540))-cam.pan,y=v+.048f*(v-960)-cam.tilt;
    float k=sq(sat(C(a*4-t*4.6f)))*.89f;
    dot(x,y,10,0,0,{255,191,121},k*.35f);dot(x,y,2.4f,0,0,{255,240,196},k);
  }
 }
 if(pond||steam||(ep==2&&scene==5)){
  float ox=ep==2?.514f:.52f,oy=ep==2?.695f:.59f;
  for(int j=0;j<120;j++){
   float q=fract(j/120.f+t*.35f);
   float x=ox*W+q*46*S(t*2.72f-7*q)+q*30;
   float y=(oy-.157f*q)*H;
   dot(x,y,9+41*q,0,0,{242,239,231},.015f*sq(S(3.14f*q)));
  }
 }
 if(!rain&&!snow)for(int a=0;a<86;a++){
   auto p=drops[a];float x=fract(p.x+.017f*S(p.phase+t)+t*.004f)*W,y=fract(p.y-t*.012f*p.speed)*H;
   float c=.28f*sq(.51f+.49f*S(2*t+p.phase));
   if(y/H<.23f)continue;
   dot(x,y,1.1f+p.radius,0,0,{252,233,199},c);
 }
}
int main(int argc,char**argv){
 if(argc!=6)return 1;
 ep=atoi(argv[1]);scene=atoi(argv[2]);weather=argv[3];seedval=atoi(argv[4])&0xffff;quality=atoi(argv[5]);
 if(!ifstream("i"+to_string(scene)+".rgb",ios::binary).read((char*)tex,sizeof(tex)))return 3;
 if(!ifstream("f"+to_string(scene)+".bin",ios::binary).read((char*)mask,sizeof(mask)))return 4;
 for(int i=0;i<65536;i++)lut[i]=sinf(i*tau/65536);
 prepare();
 int n=scene?cut[scene+1]-cut[scene]:88;
 for(int j=0;j<n;j+=quality){
   float t=(j+(scene==0?0:3))/30.f;timeS=t;float f=float(j)/n;
   Camera camera(f,t);
   #pragma omp parallel for schedule(static)
   for(int y=0;y<H;y++){
    byte_t *dest=frame+y*W*3;
    for(int x=0;x<W;x++,dest+=3){
     float u,v;camera.project(x,y,u,v);draw(u,v,x,y,dest);
    }
   }
   accents(camera,t);
   if(fwrite(frame,1,sizeof frame,stdout)!=sizeof(frame))return 5;
 }
 return 0;
}
