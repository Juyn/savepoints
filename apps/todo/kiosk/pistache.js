// Pistache V3 — coordonnées en unités de la scène orthographique 1024 × 1024.
const {sin,cos,PI,exp}=Math, tau=2*PI
const clip=(x,l=0,h=1)=>Math.min(h,Math.max(l,x))
const smooth=x=>clip(x)**2*(3-2*clip(x))
const random=(a,b)=>a+Math.random()*(b-a)
// Géométrie paramétrique de Pistache V3. Les longueurs sont exprimées en rayons.
function makeScene(T,canvas){
 const renderer=new T.WebGLRenderer({canvas,alpha:true,antialias:true,powerPreference:'low-power'})
 let failure=false
 renderer.debug.onShaderError=(gl,p,v,f)=>{failure=true;console.error(gl.getShaderInfoLog(v),gl.getShaderInfoLog(f))}
 const scene=new T.Scene(),camera=new T.OrthographicCamera(-1.78,1.78,1.78,-1.78,.1,18)
 camera.position.z=6
 function group(parent){const o=new T.Group();parent.add(o);return o}
 const pivot=group(scene),body=group(pivot),head=group(body)
 const sphere=new T.SphereGeometry(1,24,16),plane=new T.PlaneGeometry(2,2)
 const U=v=>({value:v}),tone=U(new T.Vector3()),wind=U(new T.Vector3()),look=U(new T.Vector2())
 const vertex=`
 varying vec3 N,P;
 void main(){P=position;N=normalMatrix*normal;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`
 function shader(code,uniforms={},transparent=false){
  return new T.ShaderMaterial({vertexShader:vertex,fragmentShader:`
  varying vec3 N,P; uniform vec3 tone;
  void main(){vec3 n=normalize(N);float l=dot(n,vec3(-.44,.71,.55));float rim=pow(1.-abs(n.z),2.);
  ${code}}`,uniforms:{tone,...uniforms},transparent,depthWrite:!transparent})
 }
 function mesh(parent,geo,mat,x,y,z,w=1,h=1,d=1){
  const o=new T.Mesh(geo,mat);parent.add(o);o.position.set(x,y,z);o.scale.set(w,h,d);return o
 }
 const ball=(p,m,...a)=>mesh(p,sphere,m,...a)
 const dark=shader('gl_FragColor=vec4(.135,.082,.21,1.);')
 const rose=shader('gl_FragColor=vec4(vec3(1.,.508,.588)+.116*n.y+.038*l,1.);')
 const green=shader(`
 float vein=1.-smoothstep(.01,.08,abs(P.x)-.01);
 vec3 c=mix(vec3(.24,.62,.045),vec3(.76,1.,.22),.5+.45*l+.18*P.y);
 gl_FragColor=vec4(c+vein*(1.-smoothstep(.2,.87,P.y))*.18+.14*rim,1.);`)
 const coat=shader(`
 vec3 c=mix(tone*(.874+.15*l)+vec3(.042,.093,.092),vec3(.95,1.,.985),.48*smoothstep(-.31,.51,P.y-.25*P.x));
 gl_FragColor=vec4(c,1.);`)
 const pad=shader('gl_FragColor=vec4(tone*(.593+.207*l)+vec3(.024,.047,.098)+rim*.058,1.);')
 ball(body,coat,0,0,0,1,.96,.87)
 // Un ruban courbé par poil. Les seules données modifiées par image sont les uniformes.
 let seed=311
 const rand=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296)
 function fluff(parent,count,radii,length,mask){
  const geo=new T.BufferGeometry()
  const roots=new Float32Array(count*12),points=new Float32Array(count*9)
  for(let i=0;i<count;i++){
   const y=1-2*(i+rand())/count,a=2.39996323*i+rand()*.63,r=Math.sqrt(1-y*y)
   const v=[r*cos(a),y,r*sin(a),rand()]
   for(let j=0;j<3;j++)roots.set(v,12*i+4*j)
   points.set([-1,0,0,1,0,0,0,1,0],i*9)
  }
  geo.setAttribute('position',new T.BufferAttribute(points,3))
  geo.setAttribute('root',new T.BufferAttribute(roots,4))
  const material=new T.ShaderMaterial({side:T.DoubleSide,uniforms:{tone,wind,radii:U(new T.Vector3(...radii)),len:U(length),mask:U(mask)},vertexShader:`
  attribute vec4 root;
  uniform vec3 tone,wind,radii;
  uniform float len,mask;
  varying vec3 color;
  void main(){
   vec3 n=root.xyz;
   float t=position.y,grain=root.w;
   float edge=length(vec2(n.x,(n.y+.04)*1.31));
   float faceMask=mask*step(0.,n.z)*(1.-smoothstep(.545,.795,edge));
   float curl=sin(n.x*21.+n.y*15.+sin(n.z*27.)*1.6);
   float lengthScale=len*(.55+.51*grain+.24*curl)*(1.-.985*faceMask);
   vec3 comb=vec3(.42*curl+.48*(grain-.5),-.79,-.06)+wind*(.77+.23*curl);
   comb-=n*dot(n,comb);
   vec3 dir=n+comb*(.31+.51*t);
   vec3 p=radii*n+dir*t*lengthScale;
   vec4 view=modelViewMatrix*vec4(p,1.);
   vec3 vn=normalize(normalMatrix*n);
   vec2 axis=(mat3(modelViewMatrix)*dir).xy;
   vec2 across=normalize(vec2(-axis.y,axis.x)+vec2(.0001));
   view.xy+=across*position.x*len*(.077+.061*grain);
   gl_Position=projectionMatrix*view;
   float light=dot(vn,vec3(-.46,.75,.47));
   float rim=pow(1.-abs(vn.z),2.);
   float spec=pow(max(0.,dot(vn,vec3(.62,.67,-.4))),3.);
   float velvet=smoothstep(-.44,1.,light+.12*curl);
   float value=(.64+.28*velvet+.13*grain+.045*curl)*(.81+.26*t);
   vec3 base=tone*value+vec3(.018,.055,.118);
   base=mix(base,vec3(.92,1.,.986),.42*velvet*velvet+.13*rim+.19*spec+.067*t);
   vec3 face=tone*(.874+.15*light)+vec3(.042,.093,.092);
   face=mix(face,vec3(.95,1.,.985),.48*smoothstep(-.31,.51,n.y-.25*n.x));
   color=mix(base,face,faceMask*faceMask);
  }`,fragmentShader:'varying vec3 color; void main(){gl_FragColor=vec4(color,1.);}'})
  const o=mesh(parent,geo,material,0,0,0);o.frustumCulled=false
 }
 fluff(body,23700,[1,.96,.87],.125,1)
 const iris=shader(`
 vec2 v=P.xy;
 vec2 q=v-look*vec2(.24,.21);
 float r=length(q),a=atan(q.y,q.x);
 float rays=.09*sin(a*44.+sin(a*16.)+r*8.)+.055*sin(a*89.-r*14.);
 vec3 ink=vec3(.095,.045,.155);
 vec3 c=mix(vec3(.32,.16,.51),vec3(.78,.63,1.),clamp(.36-.53*q.y+rays,0.,1.));
 c=mix(ink,c,1.-smoothstep(.70,.80,r));
 c=mix(vec3(.067,.029,.119),c,smoothstep(.53,.56,r));
 c=mix(c,vec3(.14,.075,.22),smoothstep(.90,.98,length(v)));
 c+=vec3(.24,.23,.33)*pow(max(0.,dot(n,normalize(vec3(-.37,.64,.74)))),8.);
 c=mix(c,vec3(1.),1.-smoothstep(.202,.225,length(v-vec2(-.28,.39)-look*.09)));
 c=mix(c,vec3(.91,.96,1.),1.-smoothstep(.084,.105,length(v-vec2(.31,-.27)-look*.08)));
 gl_FragColor=vec4(c,1.);`,{look})
 iris.fragmentShader='uniform vec2 look;\n'+iris.fragmentShader
 const lips=U(new T.Vector2())
 const mouthMat=shader(`
 float x=clamp(P.x,-.77,.77);
 float y=P.y+lips.x*(.31-x*x);
 float d=length(vec2((P.x-x)*1.28,max(0.,abs(y)-lips.y*sqrt(max(0.,1.-x*x/.593)))))-.145;
 vec3 c=mix(vec3(.14,.07,.21),vec3(1.,.35,.49),smoothstep(.19,.235,-y-x*x*.45)*smoothstep(.24,.46,lips.y));
 gl_FragColor=vec4(c,1.-smoothstep(-.028,.028,d));`,{lips},true)
 mouthMat.fragmentShader='uniform vec2 lips;\n'+mouthMat.fragmentShader
 const mouth=mesh(head,plane,mouthMat,0,-.135,.91,.16,.17,1)
 const lidMat=shader(`
 float x=clamp(P.x,-.78,.78);
 float d=length(vec2(P.x-x,P.y*.6+.22-.55*x*x));
 gl_FragColor=vec4(.15,.075,.22,1.-smoothstep(.145,.185,d));`,{},true)
 const gold=shader('gl_FragColor=vec4(1.,.72+.2*l,.13+.14*l,1.);')
 const sides=[]
 for(const j of [-1,1]){
  const arm=group(body),hand=group(arm)
  hand.position.y=-.145
  ball(hand,pad,0,0,0,.178,.232,.18)
  
  const foot=ball(pivot,pad,j*.426,-.972,.22,.242,.145,.31)
  const leaf=group(body);leaf.position.y=.963
  const blade=ball(leaf,green,0,.256,0,.148,j>0?.318:.254,.102)
  const eye=ball(head,iris,j*.363,.093,.822,.206,.238,.138)
  const lid=mesh(head,plane,lidMat,j*.363,.093,.89,.189,.128,1)
  const brow=ball(head,dark,j*.366,.439,.811,.119,.027,.028)
  const cheek=ball(head,rose,j*.591,-.114,.716,.148,.069,.054)
  cheek.rotation.y=j*.48
  const star=group(scene)
  ball(star,gold,0,0,0,.044,.155,.04)
  ball(star,gold,0,0,0,.117,.041,.04)
  sides.push({j,arm,foot,leaf,eye,lid,brow,cheek,star})
 }
 const shadow=mesh(scene,plane,shader('gl_FragColor=vec4(.105,.058,.21,.32*pow(max(0.,1.-dot(P.xy,P.xy)),3.));',{},true),0,-1.388,-1.46,1.51,.202,1)
 shadow.renderOrder=-2
 let cachedHue=-1
 function paint(h){
  h=((h%360)+360)%360
  if(h===cachedHue)return
  cachedHue=h
  function channel(k){const n=(k+h/60)%6;return .82-.697*clip(Math.min(n,4-n))}
  tone.value.set(channel(5),channel(3),channel(1))
 }
 function draw(){
  renderer.render(scene,camera)
  if(failure)throw Error('Échec des shaders de Pistache')
 }
 function dispose(){
  const resources=new Set()
  scene.traverse(o=>{if(o.isMesh){resources.add(o.geometry);resources.add(o.material)}})
  for(const item of resources)item.dispose()
  renderer.dispose();renderer.forceContextLoss()
 }
 return {renderer,pivot,body,head,shadow,sides,look:look.value,wind:wind.value,lips:lips.value,mouth,paint,draw,dispose}
}
// période, affaissement, inclinaison, feuilles, sourire, bouche, paupières,
// regard X/Y, bras G/D, main au menton, sourcils, éclats, hauteur du visage
const poses={
 neutral:[3.8,0,0,1,.44,0,0,0,0,0,0,0,0,0,0],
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
 const canvas=document.createElement('canvas')
 canvas.style.cssText='display:block;width:100%;height:auto;aspect-ratio:1;touch-action:none'
 canvas.setAttribute('aria-label','Pistache');canvas.setAttribute('role','img')
 const T=await import(vendor.replace(/\/$/,'')+'/three/three.module.js')
 if(!canvas.getContext('webgl2',{alpha:true,antialias:true,powerPreference:'low-power'}))throw Error('WebGL 2 indisponible')
 const gpu=makeScene(T,canvas)
 let oldTurn=0,prevLift=0,velocity=0
 const reduced=matchMedia('(prefers-reduced-motion: reduce)'),events=new AbortController(),opt={signal:events.signal}
 let frame=0,dead=false,lost=false,prev=0,t=0,phase=0,mood='neutral',energy=0,p=target(mood,0),from=p,to=p,change=-1
 let last='',next=4,action='',start=0,g=gesture('',0),residue=g,fade=-1
 let blink=random(2,6),second=false,gaze=1,rx=0,ry=0,x=0,y=0,tx=0,ty=0,until=-1,drag=false,lag=1
 const schedule=()=>{next=t+random(...intervals[mood])}
 // Déplacements horizontaux dans une zone libre. Le canevas reste dans le flux.
 let idle=false,bounds=null,earliest=Infinity,leg=null,offset=0,homeAt=Infinity,side=1
 let yaw=0,stride=0,stepUp=0,drive=0,oldOffset=0
 const stance=[{x:0,h:0},{x:0,h:0}]
 function pauseWalk(delay=1.8){
  leg=null
  homeAt=offset?t+delay:Infinity
  earliest=t+random(18,38)
 }
 function setIdle(enabled,zone=null){
  if(dead)return
  if(bounds&&bounds!==container)observer.unobserve(bounds)
  idle=!!enabled;bounds=zone
  if(bounds)observer.observe(bounds)
  if(!idle)pauseWalk(0)
  else if(!leg)earliest=t+.65
 }
 function room(){
  const r=canvas.getBoundingClientRect()
  const z=bounds?.getBoundingClientRect()||{left:0,right:document.documentElement.clientWidth}
  return {lo:Math.min(0,z.left-r.left+oldOffset),hi:Math.max(0,z.right-r.right+oldOffset),unit:r.width/3.56}
 }
 function startLeg(goal,unit){
  const distance=goal-offset
  if(!unit||Math.abs(distance)<1){offset=goal;return}
  const steps=Math.max(2,Math.round(Math.abs(distance)/(.66*unit))+1)
  leg={start:t,origin:offset,goal,dir:Math.sign(distance),steps,unit,period:random(.315,.39)}
 }
 function walk(dt,quiet){
  const allowed=idle&&(mood==='neutral'||mood==='content')
  if(quiet){
   leg=null;offset=0;homeAt=Infinity;earliest=t+16
  }else if(!leg&&!action&&!drag&&t>until){
   if(offset&&t>=homeAt){
    startLeg(0,room().unit)
   }else if(!offset&&allowed&&t>=earliest){
    const {lo,hi,unit}=room()
    if((side>0?hi:-lo)<unit*1.1)side=-side
    const available=side>0?hi:-lo
    if(available>unit*.65&&unit>0){
     startLeg(side*Math.min(available,unit*4.8)*random(.76,.97),unit)
     side=-side
    }
    earliest=t+random(18,38)
   }
  }
  let aim=0,rock=0,push=0,pace=0
  const settle=quiet?1:1-exp(-dt*14)
  if(leg){
   const {origin,goal,dir,steps,unit,start,period}=leg
   const age=t-start
   const phase=clip((age-.56)/period,0,steps)
   const k=Math.min(steps-1,Math.floor(phase)),f=phase-k
   const ramp=smooth(age/.37)
   aim=dir*ramp
   // Les appuis alternent. Chaque pied posé garde sa coordonnée écran.
   const length=(goal-origin)/(steps-1)
   const progress=k===0?.5*f*f:k===steps-1?steps-1-.5*(1-f)**2:k-.5+f
   offset=origin+length*progress
   for(let i=0;i<2;i++){
    const swing=(k+(dir>0?1:0))%2===i
    const at=swing?Math.max(0,k-1)+(Math.min(steps-1,k+1)-Math.max(0,k-1))*smooth(f):k
    stance[i].x=(at-progress)*length/unit
    stance[i].h=swing?sin(PI*f)**2:0
   }
   rock=dir*sin(PI*phase)*ramp
   push=sin(PI*f)**2*ramp
   pace=dir*cos(PI*phase)*smooth(phase)*smooth(steps-phase)
   if(phase===steps){
    offset=goal;leg=null;homeAt=t+random(2.4,4.2);earliest=t+random(18,38)
    next=t+random(2.2,4.1)
    if(goal&&allowed)play(Math.random()<.58?'look':'tilt',true)
   }
  }else for(const a of stance){a.x*=1-settle;a.h*=1-settle}
  yaw+=(aim-yaw)*(quiet?1:1-exp(-dt*(leg?14:7)))
  stride+=(rock-stride)*settle;stepUp+=(push-stepUp)*settle;drive+=(pace-drive)*settle
  if(offset!==oldOffset){
   canvas.style.translate=offset?offset+'px 0':'none'
   oldOffset=offset
  }
 }

 function play(n,arrival=false){
  if(!arrival&&n)pauseWalk(duration[n]+.4)
  if(dead)return
  residue={...g,turn:Math.atan2(sin(g.turn),cos(g.turn))}
  fade=t;action=reduced.matches?'':n;start=t;schedule()
 }
 function setMood(m,e=0){
  if(!Object.hasOwn(poses,m))throw RangeError('Humeur inconnue')
  e=clip(Number(e)||0)
  if(m===mood&&energy===e)return
  if(m!==mood)pauseWalk(.5)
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
 window.addEventListener('pointerdown',e=>{drag=true;pauseWalk();track(e)},{...opt,capture:true})
 window.addEventListener('pointermove',e=>{if(drag)track(e)},opt)
 for(const n of ['pointerup','pointercancel'])window.addEventListener(n,e=>{if(drag)track(e);drag=false},opt)
 const poke=()=>play('tickle')
 canvas.addEventListener('pointerdown',poke,opt)
 function resize(){
  const size=clip(Math.round(container.clientWidth*(devicePixelRatio||1)),256,1024)
  if(canvas.width!==size)gpu.renderer.setSize(size,size,false)
 }
 const observer=new ResizeObserver(()=>{
  resize()
  if(offset){
   const {lo,hi}=room()
   if(offset<lo||offset>hi){offset=clip(offset,lo,hi);pauseWalk(0)}
  }
 })
 window.addEventListener('resize',()=>{if(leg||offset)pauseWalk(0)},opt)
 function animate(dt){
  t+=dt
  const quiet=reduced.matches
  const mix=smooth((t-change)/.62)
  p=to.map((v,i)=>from[i]+(v-from[i])*mix)
  phase+=dt*tau/p[0]
  if(quiet){action='';fade=-1;lag=p[3]}
  if(action&&t-start>=duration[action])action=''
  walk(dt,quiet)
  if(!quiet&&!action&&!leg&&!offset&&t>=next){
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
  x+=((active?tx:clip(p[7]+rx+g.x+.71*yaw,-1,1))-x)*rate
  y+=((active?ty:clip(p[8]+ry+g.y,-1,1))-y)*rate
  const b=sin(phase),life=quiet?0:1,slow=mood==='sleep'?.24:1
  const sway=life*slow*(.032*sin(.61*phase)+.013*sin(phase*1.13))
  const tilt=p[2]+sway+g.lean+.081*stride,drop=p[1]+g.squash+.016*b-.062*stepUp-.042*Math.abs(yaw)
   // Masse souple et amortissement des feuilles, indépendants du taux de rafraîchissement.
  const {pivot,body,head,shadow,sides,look,wind,lips,mouth,paint,draw}=gpu
  const lift=g.lift/278
  const speed=dt?Math.atan2(sin(g.turn-oldTurn),cos(g.turn-oldTurn))/dt:0
  oldTurn=g.turn
  const bounce=life*clip((lift-prevLift)/Math.max(dt,.001),-2,2)
  prevLift=lift
  const goal=p[3]+g.leaf-.13*stepUp+life*(.075*sin(phase-.65)+.13*bounce+.014*speed)
  for(let left=dt;left>0;left-=.008){
   const h=Math.min(.008,left)
   velocity+=((goal-lag)*135-14*velocity)*h;lag+=velocity*h
  }
  if(quiet){lag=p[3];velocity=0}
  const blend=1-exp(-dt*9)
  wind.x+=(-.046*speed-.32*tilt-.25*yaw+.046*sin(phase*1.7)-wind.x)*blend
  wind.y+=(-.26*bounce-wind.y)*blend
  wind.z=.043*cos(phase*.92)
  if(quiet)wind.set(0,0,0)
  pivot.position.set(0,-.268+lift,0)
  pivot.rotation.y=g.turn+1.38*yaw
  body.position.set(.32*tilt,-drop*.99,0)
  body.rotation.set(.067*Math.abs(yaw)+.087*y+.002*g.face,.158*x-.51*yaw,-tilt,'YXZ')
  body.scale.set(1+.47*drop,1-drop,1+.38*drop)
  head.rotation.x=(p[14]+g.face)/255
  look.set(x,-y)
  shadow.scale.x=1.51-.97*lift
  shadow.scale.y=.20-.22*lift
  const close=clip(Math.max(lid,p[6],g.close)*(1-g.happy))
  const brow=clip(p[12]+g.brow,-1,1)*(1-g.happy)
  const smile=clip(p[4]+g.smile+g.happy,-1,1),open=clip(p[5]+g.open+.8*g.happy,0,.79)
  lips.set(smile*(1-open),open)
  mouth.scale.x=(49+35*Math.abs(smile)+32*open)/543
  for(const s of sides){
   const {j,arm,foot,leaf,eye,lid:line,brow:arch,star}=s
   const chin=j>0?clip(p[11]+g.chin)*(1-g.happy):0
   const up=clip((j>0?p[10]+g.arm:p[9]+g.left)+life*.038*sin(phase-.56+j)+
    (mood==='encourage'&&j>0?life*.092*sin(phase)*mix:0))
   arm.position.set(j*(.948+.045*up-.49*chin),-.245+.355*up+.047*chin,.424+.505*chin)
   arm.rotation.z=j*(.34+2.01*up-.89*chin)+(j>0?g.wrist:0)
   const footPose=stance[j>0?1:0]
   foot.position.set(j*.426,-.972+.145*footPose.h,.22-.16*Math.abs(yaw)+footPose.x*Math.sign(yaw||1)/Math.max(.94,Math.abs(sin(1.38*yaw))))
   foot.rotation.z=j*lift*.67
   foot.rotation.x=-.31*footPose.h
   arm.rotation.x=-j*.72*drive
   arm.position.y+=.045*stepUp
   arm.position.z+=j*.19*drive
   leaf.rotation.z=-j*(lag+j*(p[11]*.32+life*.053*sin(phase*.72)))
   leaf.rotation.x=.25*wind.x+.063*j
   eye.scale.y=.238*Math.max(.001,1-close)
   eye.visible=close<.935
   line.visible=close>.72
   line.scale.y=.128*smooth((close-.72)/.28)
   arch.rotation.z=brow>0?-j*.42:-.34
   arch.scale.set(.119*Math.abs(brow),.027*Math.abs(brow),.028)
   arch.visible=Math.abs(brow)>.01
   const glint=clip(p[13]+g.star)
   star.visible=glint>.16
   star.position.set(j*1.31,.445+j*.164+.054*life*sin(phase+j)+.45*lift,.92)
   star.scale.setScalar(glint*(1+.11*life*sin(phase*1.44+j)))
   star.rotation.z=life*.19*sin(phase+j)
  }
  paint(hue);draw()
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
 canvas.addEventListener('webglcontextrestored',()=>{lost=false;resume()},opt)
 document.addEventListener('visibilitychange',resume,opt)
 function dispose(){
  if(dead)return
  dead=true;events.abort();observer.disconnect();cancelAnimationFrame(frame);gpu.dispose();canvas.remove()
 }
 try{resize();animate(0);container.append(canvas);observer.observe(container);resume()}catch(e){dispose();throw e}
 return {setIdle,setMood,celebrate(big=false){play(big?'big':'small')},react(event){
  if(!['bonus','undo','slot-start'].includes(event))throw RangeError('Réaction inconnue')
  play(event)
 },poke,setHue(deg){if(Number.isFinite(deg))hue=(deg%360+360)%360},dispose}
}
