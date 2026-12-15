// Pistache V3 — coordonnées en unités de la scène orthographique 1024 × 1024.
const {sin,cos,PI,exp}=Math, tau=2*PI
const clip=(x,l=0,h=1)=>Math.min(h,Math.max(l,x))
const smooth=x=>clip(x)**2*(3-2*clip(x))
const random=(a,b)=>a+Math.random()*(b-a)
const vs=`#version 300 es
uniform vec4 box;
uniform float angle;
out vec2 uv;
void main(){
 uv=vec2(gl_VertexID&1,gl_VertexID>>1);
 float c=cos(angle),s=sin(angle);
 vec2 p=box.xy+mat2(c,s,-s,c)*((uv-.5)*box.zw);
 gl_Position=vec4(p.x/512.-1.,1.-p.y/512.,0.,1.);
}`
const fs=`#version 300 es
precision highp float;
in vec2 uv;
uniform sampler2D tex;
uniform vec4 rect,params;
uniform float hue,opacity;
out vec4 color;
vec3 tint(vec3 rgb){
 vec4 K=vec4(0.,-1./3.,2./3.,-1.);
 vec4 p=mix(vec4(rgb.bg,K.wz),vec4(rgb.gb,K.xy),step(rgb.b,rgb.g));
 vec4 q=mix(vec4(p.xyw,rgb.r),vec4(rgb.r,p.yzx),step(p.x,rgb.r));
 float d=q.x-min(q.w,q.y);
 float h=abs(q.z+(q.w-q.y)/(6.*d+1e-8))+hue;
 return q.x-d+d*clamp(abs(fract(h+vec3(0.,2./3.,1./3.))*6.-3.)-1.,0.,1.);
}
void main(){
 vec2 v=uv*2.-1.;
 float mode=params.x;
 if(mode<2.){
  vec2 st=(rect.xy+uv*rect.zw)/vec2(textureSize(tex,0));
  if(mode<0.) st-=params.yz*.087*max(0.,1.-dot(v,v))*rect.zw/vec2(textureSize(tex,0));
  color=texture(tex,st);
  if(mode==1.&&(params.z!=0.||params.w!=0.))color=mix(color,texture(tex,st+params.zw/vec2(textureSize(tex,0))),params.y);
  if(mode==1.)color.rgb=tint(color.rgb);
 }else if(mode==2.){
  color=vec4(.12,.08,.23,.26*pow(max(0.,1.-dot(v,v)),3.));
 }else{
  float x=clamp(v.x,-.77,.77);
  float y=v.y-params.y*(.32-x*x);
  float open=params.z;
  float d=length(vec2((v.x-x)*1.46,max(0.,abs(y)-open*sqrt(max(0.,1.-x*x/.593)))))-.165;
  color=vec4(mix(vec3(.15,.10,.245),vec3(1.,.34,.46),smoothstep(.26,.32,y)*smoothstep(.24,.5,open)),1.-smoothstep(-.04,.04,d));
 }
 color.a*=opacity;
 color.rgb*=color.a;
}`
function renderer(canvas,img){
 const gl=canvas.getContext('webgl2',{alpha:true,antialias:false,depth:false})
 if(!gl)throw Error('WebGL 2 indisponible')
 const prog=gl.createProgram()
 for(const [kind,src] of [[gl.VERTEX_SHADER,vs],[gl.FRAGMENT_SHADER,fs]]){
  const shader=gl.createShader(kind)
  gl.shaderSource(shader,src);gl.compileShader(shader)
  if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(shader))
  gl.attachShader(prog,shader);gl.deleteShader(shader)
 }
 gl.linkProgram(prog)
 if(!gl.getProgramParameter(prog,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(prog))
 gl.useProgram(prog)
 const tex=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,tex)
 gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,img)
 gl.generateMipmap(gl.TEXTURE_2D)
 gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR)
 gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA)
 if(gl.isContextLost()||gl.getError())throw Error('Texture WebGL indisponible')
 const U=Object.fromEntries(['box','rect','params','angle','hue','opacity'].map(k=>[k,gl.getUniformLocation(prog,k)]))
 return {
 begin(h){gl.viewport(0,0,canvas.width,canvas.height);gl.clear(gl.COLOR_BUFFER_BIT);gl.uniform1f(U.hue,(h-174)/360)},
 draw(id,x,y,w,h,a=0,alpha=1,mode=0,b=0,c=0,d=0){
  if(alpha<=.001||!w||!h)return
  gl.uniform4f(U.box,x,y,w,h);gl.uniform1f(U.angle,a);gl.uniform1f(U.opacity,alpha)
  gl.uniform4fv(U.rect,rects[id]||rects.eye);gl.uniform4f(U.params,mode,b,c,d)
  gl.drawArrays(gl.TRIANGLE_STRIP,0,4)
 },
 dispose(){gl.deleteTexture(tex);gl.deleteProgram(prog);gl.getExtension('WEBGL_lose_context')?.loseContext()}
 }
}
// période, affaissement, inclinaison, feuilles, sourire, bouche, paupières,
// regard X/Y, bras G/D, main au menton, sourcils, éclats, hauteur du visage
const poses={
 neutral:[3.8,0,0,1,.34,0,0,0,0,0,0,0,0,0,0],
 encourage:[2.9,0,.065,.88,.76,.19,0,.8,-.08,.24,.71,0,0,0,-6],
 content:[4.1,.015,-.055,.86,1,0,0,0,0,.3,.3,0,0,0,0],
 joy:[2.55,0,0,.61,.8,.79,0,0,-.08,.95,.95,0,0,1,-10],
 pensive:[4.8,.035,-.16,1.08,0,.29,0,.51,-.78,0,0,1,-1,0,4],
 sad:[5.3,.105,.055,1.39,-.56,0,0,0,.66,0,0,0,1,0,29],
 sleep:[6,.14,-.12,1.49,-.13,.08,1,0,0,0,0,0,0,0,35]
}
const duration={look:1.9,tilt:1.65,hop:.88,shake:.93,wave:1.6,yawn:2.55,point:1.8,think:2.2,sigh:2.35,sniff:1.15,
 small:1.65,big:2.85,bonus:1.75,undo:1.15,tickle:1.22,'slot-start':1.48,relief:1.6,doze:2.2,wake:2.05}
const pool={neutral:'look tilt wave yawn sniff',encourage:'point wave tilt look hop',content:'look tilt wave shake sniff',joy:'wave tilt hop shake look',pensive:'think sigh look tilt sniff',sad:'sigh sniff tilt think',sleep:'sigh tilt'}
const intervals={neutral:[3,7],encourage:[2,5],joy:[2,5],content:[3,7],sad:[5,8],pensive:[4,8],sleep:[6,8]}
function target(m,e){
 const p=poses[m].slice()
 if(m==='encourage'){p[0]-=.64*e;p[3]-=.22*e;p[5]+=.49*e;p[9]+=.54*e;p[10]+=.26*e;p[13]=e**3}
 return p
}
// Les gestes sont des offsets continus, nuls aux deux extrémités.
function gesture(name,u){
 const a=sin(PI*u)**2,v=sin(tau*u),w=sin(2*tau*u)
 const g={lean:0,lift:0,squash:0,turn:0,arm:0,left:0,wrist:0,x:0,y:0,smile:0,open:0,close:0,star:0,chin:0,brow:0,leaf:0,face:0,happy:0}
 switch(name){
 case 'look':g.x=1.36*v;g.y=-.32*a;g.lean=.073*v;break
 case 'tilt':g.lean=.19*a;g.leaf=.18*a;break
 case 'hop':g.lift=39*a*a;g.squash=.072*(v*v-a*.44);break
 case 'shake':g.lean=.13*a*w;g.leaf=.29*a*v;break
 case 'wave':g.arm=a;g.wrist=.63*w*a;g.smile=a;break
 case 'yawn':g.open=.81*a;g.close=a;g.face=-24*a;g.left=g.arm=.66*a;break
 case 'point':g.arm=.68*a;g.wrist=-.35*a;g.x=a;g.lean=.09*a;break
 case 'think':g.chin=a;g.x=-.69*a;g.y=-.86*a;g.lean=-.11*a;break
 case 'sigh':g.squash=-.052*v;g.open=.35*a;g.face=15*a;g.leaf=.15*a;break
 case 'sniff':g.face=-10*w*a;g.squash=.023*w*a;g.close=.38*a;break
 case 'small':case 'big':{
  const big=name==='big'
  g.turn=tau*smooth((u-.045)/(big?.405:.565))
  g.lift=(big?69:46)*sin(PI*clip(u/(big?.64:.84)))**2
  g.happy=g.star=smooth(u*5)*smooth((1-u)*5)
  g.left=g.arm=g.happy;g.wrist=big?.36*w*a:0;g.lean=big?.105*a*w:0
  g.leaf=-.23*a;break
 }
 case 'bonus':g.face=-31*a;g.left=.64*a;g.arm=.44*a;g.star=a;g.lean=-.13*a;g.smile=a;g.squash=-.05*a;break
 case 'undo':g.brow=a;g.face=29*a;g.squash=.083*a;g.smile=-1.5*a;g.open=-.8*a;g.leaf=.37*a;break
 case 'tickle':g.lean=.14*w*a;g.close=a;g.left=g.arm=.64*a;g.open=.74*a;g.squash=.046*w*a;break
 case 'slot-start':g.arm=a;g.wrist=.55*w*a;g.x=a;g.leaf=-.42*a;g.open=.47*a;break
 case 'relief':g.lift=54*a*a;g.squash=.05*v*v;g.left=g.arm=.86*a;g.happy=a;break
 case 'doze':g.lean=.12*a;g.open=.61*a;g.face=14*a;g.leaf=.12*a;break
 case 'wake':g.squash=-.088*a;g.left=g.arm=a;g.close=.76*a;g.leaf=-.24*a;g.open=.48*a;break
 }
 return g
}
export async function createMascot(container,{hue=270,vendor='/vendor'}={}){
 const canvas=document.createElement('canvas'),img=new Image()
 canvas.style.cssText='display:block;width:100%;height:auto;aspect-ratio:1;touch-action:none'
 canvas.setAttribute('aria-label','Pistache');canvas.setAttribute('role','img')
 img.src=atlas;await img.decode()
 let gpu=renderer(canvas,img)
 const reduced=matchMedia('(prefers-reduced-motion: reduce)'),events=new AbortController(),opt={signal:events.signal}
 let frame=0,dead=false,lost=false,prev=0,t=0,phase=0,mood='neutral',energy=0,p=target(mood,0),from=p,to=p,change=-1
 let last='',next=4,action='',start=0,g=gesture('',0),residue=g,fade=-1
 let blink=random(2,6),second=false,gaze=1,rx=0,ry=0,x=0,y=0,tx=0,ty=0,until=-1,drag=false,lag=1
 const schedule=()=>{next=t+random(...intervals[mood])}
 function play(n){
  if(dead)return
  residue={...g,turn:Math.atan2(sin(g.turn),cos(g.turn))}
  fade=t;action=reduced.matches?'':n;start=t;schedule()
 }
 function setMood(m,e=0){
  if(!Object.hasOwn(poses,m))throw RangeError('Humeur inconnue')
  e=clip(Number(e)||0)
  if(m===mood&&energy===e)return
  const old=mood;mood=m;energy=e;from=p.slice();to=target(m,e);change=t
  if(old===m)return
  if(m==='sleep')play('doze')
  else if(old==='sleep')play('wake')
  else if(['sad','pensive'].includes(old)&&['content','joy'].includes(m))play('relief')
  else if(!(['small','big'].includes(action)&&['joy','content','encourage'].includes(m)))play('')
  if(m==='sad')blink=Math.min(blink,t+3)
 }
 function track(e){
  const r=canvas.getBoundingClientRect()
  tx=clip((e.clientX-r.left)/r.width*2-1,-1,1);ty=clip((e.clientY-r.top)/r.height*2-1,-1,1)
  until=t+2.5
 }
 window.addEventListener('pointerdown',e=>{drag=true;track(e)},{...opt,capture:true})
 window.addEventListener('pointermove',e=>{if(drag)track(e)},opt)
 for(const n of ['pointerup','pointercancel'])window.addEventListener(n,e=>{if(drag)track(e);drag=false},opt)
 const poke=()=>play('tickle')
 canvas.addEventListener('pointerdown',poke,opt)
 function resize(){
  const size=clip(Math.round(container.clientWidth*(devicePixelRatio||1)),256,1024)
  if(canvas.width!==size)canvas.width=canvas.height=size
 }
 const observer=new ResizeObserver(resize)
 function animate(dt){
  t+=dt
  const quiet=reduced.matches
  const mix=smooth((t-change)/.62)
  p=to.map((v,i)=>from[i]+(v-from[i])*mix)
  phase+=dt*tau/p[0]
  if(quiet){action='';fade=-1;lag=p[3]}
  if(action&&t-start>=duration[action])action=''
  if(!quiet&&!action&&t>=next){
   const list=pool[mood].split(' ').filter(n=>n!==last)
   last=list[Math.floor(Math.random()*list.length)];play(last)
  }
  g=gesture(action,action?clip((t-start)/duration[action]):0)
  if(mood==="sleep"&&action==="tilt")g.lean*=.24
  const tail=1-smooth((t-fade)/.32)
  if(tail)for(const k in g)g[k]+=residue[k]*tail
  const party=action==='small'||action==='big'
  if(party)blink=Math.max(blink,t+.23)
  if(t>blink+.18){
   second=!second&&Math.random()<.19
   blink=t+(second?.13:random(2,mood==='sad'?3.45:6)-.18)
  }
  const lid=sin(PI*clip((t-blink)/.18))**2
  if(t>=gaze){rx=random(-.24,.24);ry=random(-.16,.16);gaze=t+random(.9,2.7)}
  const active=drag||t<until,rate=1-exp(-dt*(active?16:6))
  x+=((active?tx:clip(p[7]+rx+g.x,-1,1))-x)*rate
  y+=((active?ty:clip(p[8]+ry+g.y,-1,1))-y)*rate
  const b=sin(phase),life=quiet?0:1,slow=mood==='sleep'?.24:1
  const sway=life*slow*(.032*sin(.61*phase)+.013*sin(phase*1.13))
  const tilt=p[2]+sway+g.lean,drop=p[1]+g.squash+.016*b
  const turn=g.turn,ct=cos(turn),st=sin(turn),front=smooth(ct*3)
  const height=1-drop,width=1+drop*.44
  const cx=512+tilt*97,cy=580+322*drop-g.lift
  const co=cos(tilt),si=sin(tilt)
  const draw=gpu.draw
  gpu.begin(hue)
  draw('',512,908,814-g.lift*2,111,0,1-g.lift*.006,2)
  function local(id,X,Y,W,H,A=0,O=1,M=0,B=0,C=0,D=0){
   X*=width;Y*=height
   draw(id,cx+co*X-si*Y,cy+si*X+co*Y,W*width,H*height,A+tilt,O,M,B,C,D)
  }
  lag+=(p[3]+g.leaf+.072*life*sin(phase-.65)-lag)*(1-exp(-dt*8))
  for(const j of [-1,1]){
   draw('shoe',512+j*123*ct,864-g.lift,141*(.76+.24*Math.abs(ct)),86,0,1,1)
   const angle=j*(lag+j*(p[11]*.32+life*.053*sin(phase*.72)))
   local(j<0?'leaf0':'leaf1',67*sin(angle)*ct,-267-67*cos(angle),82*(.5+.5*Math.abs(ct)),j<0?141:173,angle*ct)
  }
  function arm(j,opacity){
   const chin=j>0?clip(p[11]+g.chin)*(1-g.happy):0
   const up=clip((j>0?p[10]+g.arm:p[9]+g.left)+life*.038*sin(phase-.56+j)+
    (mood==='encourage'&&j>0?life*.092*sin(phase)*mix:0))
   const a=j*(-.37+up*2.7)+(j>0?g.wrist:0)
   local('hand',j*(270+up*35-187*chin)*ct+(100+190*chin)*st,106-201*up-19*chin,102,139,(a-.32*chin)*ct,opacity,1)
  }
  for(const j of [-1,1])arm(j,1-smooth(.5+(100*ct-j*270*st)/160))
  const index=((turn/tau%1+1)%1)*12,i=Math.floor(index)%12
  const id='turn'+i,R=rects[id],S=rects['turn'+((i+1)%12)]
  local(id,0,0,696,696,0,1,1,index%1,S[0]-R[0],S[1]-R[1])
  if(front>0){
   const fx=211*st+24*x,fy=p[14]+g.face+17*y
   const closed=clip(Math.max(lid,p[6],g.close)*(1-g.happy))
   const brow=clip(p[12]+g.brow,-1,1)*(1-g.happy)
   for(const j of [-1,1]){
    const X=fx+j*103*ct+9*x,Y=fy-17+6*y
    local('blush',fx+j*167*ct,fy+39,80*ct,45,0,front)
    local('eye',X,Y,114*ct,132*(1-closed),0,front*(1-smooth((closed-.68)*4)),-1,x,y)
    local('',X,Y,88*ct,58,0,front*smooth((closed-.61)*3),3,.8)
    local('',X,fy-103,67*ct,77,brow>0?j*.42:.34,front*Math.abs(brow),3)
    const glint=clip(p[13]+g.star)
    local('star',j*357,-178-j*55,64*glint,88*glint,life*.14*sin(phase+j),glint*front)
   }
   const smile=clip(p[4]+g.smile+g.happy,-1,1),open=clip(p[5]+g.open+.8*g.happy,0,.79)
   local('',fx,fy+50,(54+36*Math.abs(smile)+43*open)*ct,96,0,front,3,smile*(1-open),open)
  }
  for(const j of [-1,1])arm(j,smooth(.5+(100*ct-j*270*st)/160))
 }
 function tick(now){
  frame=0
  if(dead||lost||document.hidden)return
  animate(prev?Math.min(.08,(now-prev)/1000):0);prev=now
  frame=requestAnimationFrame(tick)
 }
 function resume(){
  cancelAnimationFrame(frame);prev=0;drag=false
  if(!dead&&!lost&&!document.hidden)frame=requestAnimationFrame(tick)
 }
 canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();lost=true;resume()},opt)
 canvas.addEventListener('webglcontextrestored',()=>{gpu=renderer(canvas,img);lost=false;resume()},opt)
 document.addEventListener('visibilitychange',resume,opt)
 function dispose(){
  if(dead)return
  dead=true;events.abort();observer.disconnect();cancelAnimationFrame(frame);gpu.dispose();canvas.remove();img.removeAttribute('src')
 }
 try{resize();animate(0);container.append(canvas);observer.observe(container);resume()}catch(e){dispose();throw e}
 return {setMood,celebrate(big=false){play(big?'big':'small')},react(event){
  if(!['bonus','undo','slot-start'].includes(event))throw RangeError('Réaction inconnue')
  play(event)
 },poke,setHue(deg){if(Number.isFinite(deg))hue=(deg%360+360)%360},dispose}
}
