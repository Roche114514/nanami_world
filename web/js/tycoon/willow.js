/* Willow Bend. Pixel art is drawn at 16 px per tile and projected by the street camera. */
window.WillowArt = (() => {
"use strict";
const pics=["nature","valley","props","ui_icons"].map(id=>{
  const img=new Image();img.src="assets/atlas_"+id+".png";return img;
});
const ready=()=>pics.every(pic=>pic.complete&&pic.naturalWidth);
const make=(w,h)=>{const el=document.createElement("canvas");el.width=w;el.height=h;return el};
const rnd=Math.round, floor=Math.floor, sin=Math.sin, cos=Math.cos, T=Math.PI*2, clamp=(v,a,b)=>Math.max(a,Math.min(v,b));
let seed=936713;
function random(){seed=(seed*1664525+1013904223)>>>0;return seed/4294967296}
const ri=(m,n)=>floor(random()*(n-m+1))+m, pick=a=>a[ri(0,a.length-1)];
let c;
function focus(el){c=el.getContext("2d");c.imageSmoothingEnabled=false}
function rect(x,y,w,h,color){c.fillStyle=color;c.fillRect(rnd(x),rnd(y),rnd(w),rnd(h))}
function oval(x,y,w,h,color){c.fillStyle=color;for(let i=-h;i<=h;i++){const dx=rnd(w*Math.sqrt(1-i*i/(h*h)));c.fillRect(rnd(x)-dx,rnd(y)+i,dx*2+1,1)}}
function stroke(x,y,u,v,col,w=1){const t=Math.max(1,Math.abs(rnd(u-x)),Math.abs(rnd(v-y)));for(let i=0;i<=t;i++)rect(x+(u-x)*i/t,y+(v-y)*i/t,w,w,col)}
// The browser otherwise compiles new gradient shaders at the first reply,
// the first page turn and the first firefly. Share small raster tiles.
function paper(root){
  const tile=(name,stops,lined=false)=>{
    const w=lined?256:96,h=lined?28:24;
    const cv=make(w,h),ctx=cv.getContext("2d",{willReadFrequently:true});
    const tone=ctx.createLinearGradient(0,0,w,0);
    for(const [at,color] of stops)tone.addColorStop(at,color);
    ctx.fillStyle=tone;
    ctx.fillRect(0,0,w,h);
    if(lined){ctx.fillStyle="#94563113";ctx.fillRect(0,0,w,1);}
    root.style.setProperty("--willow-"+name,"url("+cv.toDataURL()+")");
  };
  tile("parch",[[0,"#ffe3ab"],[.20,"#fff2d1"],[.81,"#fff0c9"],[1,"#faddaa"]]);
  tile("left",[[0,"#f5d79d"],[.05,"#fff1c9"],[.92,"#ffefc4"],[1,"#c49b6a"]],true);
  tile("right",[[0,"#c99f6d"],[.08,"#ffedbf"],[.95,"#fff1c9"],[1,"#f5d79d"]],true);
  tile("single",[[0,"#ffdfa3"],[.05,"#fff1c9"],[.95,"#ffefc4"],[1,"#faf0cf"]],true);
}
const halos=new Map();
function halo(key,r,core,stops){
  const id=key+":"+r;
  if(!halos.has(id)){
    const half=Math.ceil(r),d=2*half,cv=make(d,d);
    const brush=cv.getContext("2d",{willReadFrequently:true});
    const g=brush.createRadialGradient(half,half,core,half,half,r);
    for(const [at,col] of stops)g.addColorStop(at,col);
    brush.fillStyle=g;brush.fillRect(0,0,d,d);
    halos.set(id,cv);
  }
  return halos.get(id);
}
function glow(x,y,r,col){
  const img=halo(col,r*3,0,[[0,col],[1,"transparent"]]);
  c.drawImage(img,rnd(x-r),rnd(y-r),2*r,2*r);
}
const cut={
 cherry:[0,2,2,44,46],oak:[0,48,2,44,46],pine:[0,94,2,38,46],planter:[0,134,2,32,22],azalea:[0,168,2,22,20],bush:[0,192,2,22,20],rock:[0,216,2,20,16],daisy:[0,2,50,18,16],daisy2:[0,22,50,18,16],
 house:[1,8,6,80,64],cottage:[1,376,6,80,64],truck:[1,84,248,24,24],lumber:[1,8,248,24,24],boxes:[1,122,248,24,24],birch:[1,46,150,32,40],pinky:[1,84,150,32,40],fir:[1,122,150,32,40],straw:[1,364,330,32,16],flower:[1,52,192,16,16],
 well:[2,2,2,32,34],lamp:[2,36,2,18,34],lit:[2,56,2,18,34],post:[2,120,2,22,24],bench:[2,144,2,32,22],rail:[2,178,2,16,16],
 book:[3,106,28,24,24],look:[3,184,2,24,24],boots:[3,28,28,24,24],map:[3,106,2,24,24],sun:[3,132,28,24,24],moon:[3,132,2,24,24],hammer:[3,54,2,24,24]
};
function sprite(id,x,y,s=1){const [k,l,t,w,h]=cut[id];c.drawImage(pics[k],l,t,w,h,rnd(x-w*s/2),rnd(y-h*s),rnd(w*s),rnd(h*s))}
function pix(rows,colors,x,y,s=1,flip=false){rows.forEach((line,j)=>[...line].forEach((z,i)=>{if(colors[z])rect(x+(flip?line.length-1-i:i)*s,y+j*s,s,s,colors[z])}))}
const outline="#3d2530";
function coin(){
 pix([".....dddddd.....","...ddLLLLLLdd...","..dLyyyyyyyymd..",".dLyywwwwyyyymd.",".dLyywyywwyyymd.","dLywywyyywyyymmd","dLyyywwwwwyyymmd","dLyymwyyywyyymmd","dLyymwyyywyyymmd","dmyymwwwwwyyommd","dmyymmmmmyyoommd",".dmyyyyyyyooomd.",".dmooooooooommd.","..dmmmmmmmmmmd..","...ddmmmmmmd....",".....dddddd....."],{d:"#442320",m:"#a75124",y:"#ffc52e",L:"#fff0a9",w:"#fff4bc",o:"#ea8a19"},0,0)
}
function wheat(x,y){for(let i=-1;i<=1;i++){
 const xx=x+8+i*6,yy=y+4+Math.abs(i)*3;
 stroke(xx,yy,x+8+i,y+18,"#80432c",2);stroke(xx,yy,x+8+i,y+17,"#ffd562");
 for(let j=0;j<4;j++){const u=xx-i*j,v=yy+j*2;rect(u-2,v-2,5,4,"#8d4b20");rect(u-1,v-2,3,3,"#ffbf31");rect(u-1,v-2,2,1,"#ffef93")}
}rect(x+4,y+12,9,3,"#b4462f");rect(x+5,y+12,7,1,"#f8944c")}
function soup(x,y){
 oval(x,y+1,9,4,"#562831");oval(x,y,8,5,"#bf4e36");rect(x-5,y+4,11,2,"#532932");oval(x,y-2,10,4,"#653337");oval(x,y-3,9,3,"#ffecc4");oval(x,y-3,7,2,"#edba6d");
 rect(x-3,y-4,3,2,"#fff3da");rect(x+2,y-3,2,2,"#66923e");rect(x-6,y,10,1,"#ffb456");stroke(x+3,y-4,x+9,y-10,"#b87946",2);
 for(let k=-1;k<=1;k++)for(let j=0;j<5;j++)rect(x+k*4+sin(j),y-7-j,1,1,"#fff1c7")
}
const palettes=[
 ["#843f2a","#b35b32","#e08942","#214446","#38837c","#6fc19a"],
 ["#374156","#4d6173","#7f9da7","#5e3026","#b14e37","#df9363"],
 ["#71362c","#8f4a3a","#c76e42","#293857","#566292","#9da9d8"],
 ["#583f34","#926133","#db984a","#184146","#25716c","#68aaa2"],
 ["#383041","#654460","#985a76","#472d37","#934340","#ffbc7a"],
 ["#49333a","#675046","#8e7054","#32402f","#687543","#b8b55f"],
 ["#41585b","#7f9597","#c2c7b0","#343252","#555473","#9196be"]
];
function variety(name){
 if(!name||name==="阿禾")return 0;
 return 1+[...name].reduce((n,ch)=>(31*n+ch.codePointAt(0))>>>0,0)%(palettes.length-1);
}
function portrait(happy,who){
 const d="#4a282b",s="#ffbd7c",l="#ffe3a6",p="#db734c",style=variety(who);
 const [h,m,a,t,v,g]=palettes[style];
 oval(24,25,21,21,"#ce9458");oval(24,24,20,20,"#ffe9ad");oval(23,25,19,19,"#ebb66a");
 if(!style)for(const k of [-1,1]){
  const x=24+16*k;
  oval(x,29,6,9,d);oval(x,29,5,8,h);oval(x,27,4,6,m);rect(x-2,24,3,2,a);
  oval(x-k*2,37,4,5,d);oval(x-k*2,36,3,4,h);rect(x-k*2-2,34,5,2,m);
  rect(x-3,32,7,3,d);rect(x-2,32,5,2,"#dd4a35");
 }else if(style%2===0){
  for(const k of [-1,1]){
   const x=24+14*k;
   oval(x,29,6,11,d);oval(x,28,5,11,h);oval(x,25,4,10,m);rect(x-1,31,1,3,a);
  }
 }else if(style===3){
  oval(35,13,8,8,d);oval(35,13,7,7,h);oval(34,11,5,5,m);rect(33,8,4,1,a);
 }
 oval(24,21,17,18,d);oval(24,21,16,17,h);
 oval(24,20,15,16,m);oval(22,17,13,12,a);
 oval(24,46,17,10,t);oval(24,46,15,9,v);
 rect(18,34,13,10,d);rect(19,34,11,9,p);rect(19,38,11,4,s);
 for(const k of [-1,1]){
  oval(24+14*k,25,3,4,d);oval(24+14*k,25,2,3,s);
  stroke(24+12*k,39,24+15*k,47,t,3);stroke(24+12*k,39,24+15*k,47,g);
  stroke(23+8*k,38,23+3*k,45,t,4);stroke(23+8*k,38,23+3*k,44,"#fff5d1",3);
 }
 oval(24,25,14,13,d);oval(24,24,13,13,p);oval(24,25,13,11,s);oval(24,26,12,10,l);
 for(const k of [-1,1]){
  const x=24+k*6;
  rect(x-2,21,4,1,h);
  if(happy){rect(x-2,25,5,1,d);rect(x-1,24,3,1,d);rect(x-3,26,1,1,h);rect(x+3,26,1,1,h)}
  else{rect(x-2,23,4,5,d);rect(x-3,23,6,1,d);rect(x-1,27,2,1,"#b4512c");rect(x-2,24,2,2,"#fffbea");rect(x+1,26,1,1,"#f8ae5c")}
  oval(24+8*k,29,3,1,"#fa9470");rect(24+5*k,29,1,1,"#ca6444")
 }
 rect(24,28,1,1,"#f8ab6f");rect(22,32,5,1,d);if(happy){rect(21,31,7,2,d);rect(22,33,5,1,"#ba5442")}else rect(26,31,2,1,d);
 for(let i=0;i<29;i++){
  const x=i+10,y=rnd(16+3*cos(i*.6+style)+6*((i<4||i>25)?1:0)+2*sin(i*.22+style));
  rect(x,10,1,y-7,d);rect(x,10,1,y-8,h);rect(x,10,1,y-10,m);rect(x,11,1,Math.max(0,y-14),a);
 }
 if(style){
  if(style===1||style===6){
   for(const x of [13,25]){
    rect(x,22,11,1,d);rect(x+1,29,9,1,d);
    for(const u of [x,x+10])rect(u,23,1,6,d);
    rect(x+1,23,2,1,"#fff9d4");rect(x+1,24,1,1,"#fff9d4");
   }
   rect(24,23,1,1,d);
  }
  if(style===2||style===4){
   const x=style===2?36:12;
   for(let n=0;n<5;n++)oval(x+3*cos(n*T/5),16+3*sin(n*T/5),2,2,n%2?"#ffe4bd":"#fff9dc");
   oval(x,16,2,2,"#e89d36");
  }
  if(style===5){
   oval(24,10,16,8,d);oval(24,10,15,7,v);rect(9,10,30,4,t);rect(10,10,28,2,g);
   rect(22,2,6,2,t);rect(26,1,3,1,t);
  }
  rect(20,42,9,2,g);rect(23,43,3,4,t);rect(24,44,1,2,"#ffcd66");
  return;
 }
 for(let i=-14;i<=14;i++){const y=4+rnd(i*i/34);rect(24+i,y,1,6,d);rect(24+i,y+1,1,4,"#c13f31");rect(24+i,y+1,1,1,"#ff8660");if(i%6===0)rect(24+i,y+2,2,2,"#ffdb96")}
 oval(35,8,5,4,d);oval(35,8,4,3,"#d9472e");oval(39,5,4,4,d);oval(39,5,3,3,"#e75935");rect(38,3,3,1,"#ff9461");
 for(const k of [-1,1]){stroke(24,44,24+k*4,47,"#b34130",2);stroke(24,41,24+k*4,43,"#e66039",2)}
 rect(23,42,4,3,d);rect(24,42,2,2,"#fbd668")
}
const hero=[
".......ooooo......",".....oohhhhhho....","....ohhllllhhho...","...ohllllllhhhho..","..ohhhrrrhhlhhho..","..oohrrrrrhllhho..",".ohhrllrrrrhhhlho.",".ohhhhsllhhsshhho.",".ohhsssshhsssshoo.",".ohssosssssosssho.",".ohssosssssosssho.",".oohspplllppsshho.","..ohhsssssasshho..","..oohoossssohhoo..","..ohhoottttoohho..","..orrottttttorro..","..oohotwtwttohho..","..ostotwtwtotsto..","..ossooooooosso...","...oottttttttoo...",".....oddddddo.....",".....oddooodo.....",".....oo...ooo.....","....ohao..ohao....","....oooo..oooo...."];
const profile=[
 "......ooooo.......","....oohhhhhoo.....","...ohhhllllhho....","..ohhllllllhhho...","..ohlllllhhhllho..",
 ".ohhlhhhhhhhhhho..",".ohhhhhhhlhhhsso..",".ohhhhhhhhlhssso..",".ohhhhhhosssssso..",".ohhhhhsossssoso..",
 ".ohhhhhhsssssosso.","..ohhhhhhsppssso..","..ohhhhhhsssssao..","...ohhhoossssoo...","....ohooottto.....",
 ".....ootwtttto....",".....ottowttoo....",".....otooswtoo....",".....oossooooo....","......ottttto.....",
 "......odddddo.....","......oddoooo.....","......odooddo.....","......ohaoohao....","......oooooooo...."];
const back=[
 ...hero.slice(0,7),".ohhhhlhhllhhhhho.",".ohhhhhllhhhhhhho.",".ohhhhhhhhhhhlhho.",
 ".ohhlhhhhhhlhhhho.",".ohhhhhhhhlhhhhho.","..ohhhhhhhhhhhho..","..ohhooohhooohho..","..oohottttttohho..",
 "..orotwttttwtoro..","..ohottwttwttoho..","..osotttwwtttoso..","..ossooooooosso...","...oottttttttoo...",
 ...hero.slice(20)];
function person(x,y,style,frame,dir,blink){
 const who=style>=0, side=dir==="left"||dir==="right",flip=dir==="left";
 const [h,m,a,t,v,g]=palettes[who?style:0];
 const pal={o:"#39252c",h:who?h:"#263746",l:who?a:"#466374",r:style===0?"#e04e33":who?m:"#385567",s:"#ffcd89",p:"#f68e64",a:"#b7543e",t:who?v:"#d57d36",w:who?style?g:"#ffedbb":"#ffe190",d:"#434151"};
 oval(x,y,10,3,"#3229444a");oval(x,y,6,2,"#34232e70");
 const arr=(side?profile:dir==="up"?back:hero).slice();
 if(style!==0&&!side){
   arr[14]=".....oottttoo.....";arr[15]="...oottttttttoo...";
   arr[16]="...ototwttwtoto...";arr[17]="...osotwttwtoso...";
 }
 if(frame){
   arr[23]=frame===1?"...ohao...oo......":".....oo....ohao...";
   arr[24]=frame===1?"...oooo...........":"...........oooo...";
   if(side){
     arr[21]=".....odddodddo....";arr[22]="....oddo...oddo...";
     arr[23]=frame===1?"...oohoo...oddoo..":"...oddoo...ohooo..";
     arr[24]="...ooooo...ooooo..";
   }
   y--;
 }
 pix(arr,pal,x-9,y-25,1,flip);
 if(blink&&dir!=="up"){
   for(const left of side?[flip?x-5:x+4]:[x-4,x+2]){
     rect(left,y-16,1,2,pal.s);rect(left-1,y-15,3,1,pal.o);
   }
 }
 if(style===0){
   const off=flip||dir==="up"?-11:0;
   rect(x+3+off,y-25,4,3,"#822b27");rect(x+4+off,y-27,4,4,"#592932");rect(x+5+off,y-26,2,2,"#ee5537");rect(x+2+off,y-23,4,2,"#f54332");
   if(dir==="down")rect(x-2,y-12,3,1,"#993524");
 }else if(who){
   if(style%2===0){
     const dx=flip?6:-6;
     oval(x+dx,y-12,2,4,pal.o);oval(x+dx,y-13,1,3,h);
     rect(x+dx-1,y-11,3,1,g);
   }
   if(style===3||style===6){
     oval(x,y-23,7,3,t);oval(x,y-23,6,2,v);rect(x-6,y-23,11,1,g);rect(x+(flip?-8:3),y-21,6,1,t);
   }
 }else{
   oval(x,y-21,8,4,"#3a2926");oval(x,y-21,7,3,"#da913d");rect(x-6,y-22,12,2,"#ffd263");rect(x-8,y-20,16,2,"#9c4931");oval(x,y-18,10,2,"#462c29");oval(x,y-19,10,1,"#ffdc74");
   rect(x-4,y-10,9,2,"#8d422c");rect(x-3,y-10,6,1,"#dd5530");
   if(dir==="up"||side){
     const bag=x+(side?flip?2:-9:-4);
     rect(bag,y-10,8,7,pal.o);rect(bag+1,y-9,6,5,"#995135");rect(bag+1,y-9,6,2,"#d99645");rect(bag+3,y-8,2,2,"#ffcf74");
   }
 }
}
function camp(x,y){
 const b="#52302b";
 oval(x+3,y,47,11,"#43312736");oval(x,y-2,38,6,"#36243566");
 for(let i=0;i<=48;i++){
  const lo=rnd(x-11-i*.53),hi=rnd(x+15+i*.42),m=rnd(x-11+i*.52);
  rect(lo,y-48+i,hi-lo+1,1,b);
  if(i>1&&i<47){
   rect(lo+2,y-48+i,hi-lo-3,1,i<10?"#ffe386":i<35?"#f3ab46":"#d27a34");
   rect(m+1,y-48+i,hi-m-2,1,i<10?"#f6a33b":i<34?"#de702c":"#b64f2a");
   rect(lo+1,y-48+i,2,1,"#ffeb9b");rect(m-1,y-48+i,2,1,"#9b4228");rect(m-3,y-48+i,2,1,"#ffc453");
   if(i>14){const a=rnd((i-14)*.39);rect(x-11-a,y-48+i,a*2+1,1,"#71352a");if(i>17){rect(x-10-a,y-48+i,a*2-1,1,"#402839");if(i>32)rect(x-9-a,y-48+i,a*2-3,1,"#593136")}}
   if(i>24&&i<36){const l=m+5;rect(l,y-48+i,10,1,b);if(i>25&&i<35){rect(l+1,y-48+i,8,1,"#ffcc72");rect(l+4,y-48+i,2,1,b);if(i===30)rect(l+1,y-48+i,8,1,b)}}
  }
 }
 rect(x-13,y-51,3,6,b);rect(x-13,y-59,2,12,b);rect(x-11,y-58,10,6,"#9f332b");rect(x-11,y-58,9,4,"#e95434");rect(x-10,y-57,3,1,"#ffcf75");
 for(const k of [-1,1]){stroke(x-11+k*8,y-34,x-11+k*31,y-1,b);stroke(x-11+k*7,y-34,x-11+k*30,y-1,"#ffecaa");rect(x-13+k*31,y-4,3,7,b)}
 rect(x-26,y-2,30,4,b);rect(x-25,y-2,28,3,"#af502f");rect(x-25,y,28,1,"#fba24a")
}
function clothes(x,y){
 for(const off of [0,44]){rect(x+off,y-21,3,22,"#583426");rect(x+off,y-21,2,20,"#c08746");rect(x+off,y-21,3,2,"#e5b269")}
 for(let i=0;i<=44;i++)rect(x+1+i,y-19+rnd(sin(i*.071)*3),1,1,"#5f392b");
 for(let i=0;i<3;i++){const l=x+6+i*12,t=y-17+(i===1?2:0);rect(l,t,9,11,["#ecdeaa","#3c7771","#b65136"][i]);rect(l,t,8,9,["#fff3c9","#65a896","#ee8852"][i]);rect(l+1,t-2,1,3,"#a06a36");rect(l+7,t-2,1,3,"#a06a36")}
}
function campfire(x,y,fire=true){
 oval(x,y,11,4,"#56342669");oval(x,y-1,9,4,"#693d2d");
 for(let k=0;k<10;k++){let a=k*T/10;oval(x+9*cos(a),y-1+4*sin(a),2,2,"#5c4641");oval(x+9*cos(a),y-2+4*sin(a),2,1,k%2?"#b99d79":"#af886e")}
 stroke(x-5,y-1,x+5,y-4,"#432729",2);stroke(x+5,y,x-5,y-5,"#392529",2);
 if(fire){oval(x,y-4,4,2,"#da5827");oval(x,y-5,2,2,"#ffd564")}
}
function field(x,y,progress=1){
 oval(x+3,y+12,24,4,"#46322344");
 rect(x-22,y-12,45,26,"#674428");rect(x-22,y-12,45,24,"#9a6233");
 for(let j=0;j<4;j++){
  rect(x-21,y-11+6*j,43,4,"#603f29");rect(x-19,y-11+6*j,40,3,"#7c4a2c");rect(x-20,y-7+6*j,41,1,"#ce8c47");
  for(let i=0;i<7;i++){
   const u=x-18+i*6,v=y-10+j*6;rect(u,v,2,1,"#4b2e20");
   if(progress>=(j*7+i+1)/28){rect(u-1,v-1,2,1,"#d49143");rect(u,v-1,2,1,"#f1c674")}
  }
 }
 if(progress>.7){
  rect(x-21,y-22,3,15,"#533729");rect(x-20,y-22,1,15,"#cc9353");
  rect(x-25,y-24,13,10,"#4a2f24");rect(x-24,y-23,11,8,"#f4c376");
  stroke(x-21,y-16,x-18,y-22,"#925022");rect(x-19,y-22,3,2,"#a96930");rect(x-21,y-20,3,2,"#a96930")
 }
}
function pot(x,y,progress,t){
 campfire(x,y+3,true);
 if(progress>.2){
  rect(x-11,y-14,2,18,"#552e1c");rect(x+10,y-14,2,18,"#552e1c");rect(x-13,y-15,27,2,"#50291c");rect(x-13,y-15,27,1,"#c0844a");rect(x,y-14,1,6,"#211c26");
  oval(x,y-4,7,6,"#27232e");oval(x-1,y-5,6,4,"#534049");oval(x,y-8,8,3,"#34232a");oval(x,y-9,7,2,"#c39573");oval(x,y-9,6,2,"#fcdf9c");rect(x-6,y-6,2,2,"#ab8763")
 }
 if(progress>.7){for(const k of [-1,1]){oval(x+k*12,y+5,3,2,"#983823");oval(x+k*12,y+4,3,1,"#fff3cf")}steam(x,y-9,t)}
}
function steam(x,y,t){for(let k=0;k<12;k++){const j=(t*10+k*2)%24;c.globalAlpha=.65*(1-j/24);rect(x+3*sin(j*.59)-j*.21+k%3,y-j,2,2,"#fff3c7")}c.globalAlpha=1}

// Cache a hand-coloured repeating ground texture. Preserve real tile boundaries
// at cliffs, shop fronts and bridges; soften the edges of earth paths.
let lawn, sand;
function textures() {
  const prior=c;
  const W=512,H=512;
  seed=2713;
  lawn=make(W,H);
  focus(lawn);
  rect(0,0,W,H,"#85b450");
  for(let j=0;j<1450;j++){
    const x=ri(0,W),y=ri(0,H),w=ri(3,26),h=ri(2,16);
    const color=pick(["#b6c75831","#b3c74537","#bcd56436","#74ad532b","#47925429","#588b4924"]);
    oval(x,y,w,h,color);
    if(x<w||x+w>=W)oval(x<W/2?x+W:x-W,y,w,h,color);
    if(y<h||y+h>=H)oval(x,y<H/2?y+H:y-H,w,h,color);
  }
  for(let i=0;i<21300;i++){
    const x=ri(0,W),y=ri(0,H),color=pick(["#578d45a3","#599c44a1","#c9dc6c99","#d1dd6b8c","#69a2529b","#c1d66573"]);
    rect(x,y,ri(1,2),1,color);
    if(random()<.18){rect(x-1,y-1,1,1,color);rect(x+2,y-1,1,ri(1,2),color)}
  }
  for(let i=0;i<103;i++){
    const x=ri(12,W-12),y=ri(12,H-12);
    for(let k=0;k<16;k++){
      const px=x+ri(-17,17),py=y+ri(-9,9);
      rect(px,py,1,2,"#437c36");rect(px+1,py+1,1,1,"#e9ee91");
      if(k%3===0)rect(px,py-1,2,2,pick(["#fff1b9","#ffc45b","#ffeade","#ed8a8a"]));
    }
  }
  sand=make(128,128);focus(sand);
  rect(0,0,128,128,"#eabe75");
  for(let j=0;j<5400;j++)rect(ri(0,127),ri(0,127),1,1,pick(["#dfac64","#dfac64","#d59652","#f4c980","#f4c980","#ffda8e"]));
  for(let j=0;j<130;j++){const x=ri(1,122),y=ri(1,125);rect(x,y,ri(2,3),1,"#be874d");rect(x,y-1,2,1,"#f7da98")}
  c=prior;
}
const wild=sp=>!!state.snap?.tycoon?.village && state.snap.tycoon.realm_id===sp.space_id;
const tx=x=>x*16+8;
const ty=(sp,x,y)=>rnd(tileTopY(sp,x,y)/3)+16;
// Recolour the tiny source sprites only once. Keep the trunk and the outline
// intact. A date change never has to read back the full street canvas.
const seasons=new Map();
function seasonal(what,season){
  const key=what+season;
  if(seasons.has(key))return seasons.get(key);
  const [source,l,t,w,h]=what==="lawn"?[lawn,0,0,512,512]:cut[what];
  const result=make(w,h),brush=result.getContext("2d");
  brush.drawImage(what==="lawn"?source:pics[source],l,t,w,h,0,0,w,h);
  if(season&&season!=="春"){
    const pixels=brush.getImageData(0,0,w,h),d=pixels.data;
    for(let i=0;i<d.length;i+=4){
      const r=d[i],g=d[i+1],b=d[i+2];
      if(!d[i+3]||g<46||g<r*.81||b>g*1.12)continue;
      if(season==="夏"){
        d[i]=r*.81;d[i+1]=g*.98;d[i+2]=b*1.12;
      }else if(season==="秋"){
        d[i]=g*1.14+r*.1;d[i+1]=g*(what==="lawn" ? .91 : .73);d[i+2]=b*.84;
      }else{
        const ice=what==="lawn" ? .79 : Math.max(0,Math.min(.92,(g-73)/122));
        d[i]=r+(226-r)*ice;d[i+1]=g+(244-g)*ice;d[i+2]=b+(250-b)*ice;
      }
    }
    brush.putImageData(pixels,0,0);
  }
  seasons.set(key,result);
  return result;
}
function verge(sp,season){
  // Small roadside flowers are part of the lawn, never collision footprints.
  for(let y=29;y<64;y++)for(let x=30;x<97;x++){
    const tile=(u,v)=>sp.tiles[u+","+v];
    if(!["grass","flower_grass"].includes(tile(x,y)))continue;
    if(tile(x,y+1)!=="cobble"&&tile(x-1,y)!=="cobble"&&tile(x+1,y)!=="cobble"&&tile(x,y-1)!=="cobble")continue;
    if((x*13+y*7)%19>7)continue;
    seed=(sp.valley_seed^Math.imul(x+1,19349663)^Math.imul(y+1,73856093))>>>0;
    const X=tx(x),Y=ty(sp,x,y)-4;
    if((x*5+y*11)%7===2){
      sprite(season==="冬"?"bush":(x+y)%2?"daisy":"daisy2",X,Y,.9);
    }else for(let j=0;j<12;j++){
      const u=X+ri(-7,7),v=Y+ri(-9,3);
      rect(u,v-1,1,2,season==="冬"?"#8eacac":"#4f7f3e");rect(u-1,v-2,2,1,season==="冬"?"#fcfff2":j%3?"#fff5af":"#f49964");
    }
  }
  const turn=sp.valley_seed%2;
  for(const [u,y,id] of [[61,52,"azalea"],[66,52,"azalea"],
    [62,44,"bush"],[65,44,"bush"],[62,52,"daisy"],[65,52,"daisy"],[58,45,"daisy"],[69,45,"daisy"]]){
    const x=turn?sp.width-1-u:u;
    if(["grass","flower_grass"].includes(sp.tiles[x+","+y]))sprite(id,tx(x),ty(sp,x,y),.94);
  }
}
function commons(sp,season){
  // Keep only soft cover here. Street furniture and fences are projected
  // by props() so moved lots and doors always agree with collision.
  const flip=sp.valley_seed%2!==0;
  const pos=x=>flip?sp.width-1-x:x;
  const lawn=(x,y)=>["grass","flower_grass"].includes(sp.tiles[x+","+y]);
  const stamp=(id,u,y,s=1,dx=0,dy=0)=>{
    const x=pos(u);
    if(lawn(x,y))sprite(id,tx(x)+(flip?-dx:dx),ty(sp,x,y)+dy,s);
  };
  for(const [x,y,n] of [[45,52,5],[53,56,5],[60,39,7],[73,40,6],[73,55,5],[62,55,4],[79,52,4]]){
    for(let i=0;i<n;i++){
      if(i===0||i===n-1)stamp((x+i)%2?"bush":"azalea",x+i,y,1,1,4);
      else if(i%3===1)stamp("daisy",x+i,y,.88,0,4);
    }
  }
  for(const [u,v,n,kind] of [[50,55,4,1],[45,50,3,0],[64,53,3,0],[76,52,4,1],
    [82,44,3,0],[64,41,4,1],[76,42,3,0],[46,63,3,0],[67,62,3,1],[80,57,2,0]]){
    for(let i=0;i<95;i++){
      const angle=random()*T,r=Math.sqrt(random())*n;
      const X=tx(pos(u))+rnd(cos(angle)*16*r),Y=ty(sp,pos(u),v)-8+rnd(sin(angle)*8*r);
      const x=floor(X/16),y=v+Math.round((Y+8-ty(sp,pos(u),v))/16);
      const white=season==="冬",color=white?"#fffdf2":kind?pick(["#ffa6a3","#fa856b","#fff2a9"]):pick(["#fff9dc","#fff4a4","#e9ed9b"]);
      if(!lawn(x,y)||!lawn(x,y+1))continue;
      rect(X,Y,1,3,white?"#aabad0":"#5e8c36");rect(X-1,Y,3,1,color);rect(X,Y-1,1,2,color);
      if(i%4===0)rect(X,Y,1,1,white?"#f1eeff":"#d9742e");
    }
  }
  for(const row of [
    ["bush",43,45],["azalea",43,46],["bush",57,44],
    ["bush",60,44,1.18],["azalea",66,44],["bush",67,44,1.16],
    ["bush",69,43],["daisy2",70,40,.8],
    ["bush",71,45],["daisy",70,45],["bush",79,45],["azalea",80,45],
    ["daisy2",52,51],["bush",55,52],["azalea",55,51],
    ["bush",56,56,1.13],["bush",60,55],["bush",67,54],["daisy2",66,54],
    ["bush",70,50],["azalea",71,50],["bush",82,52],
    ["bush",43,55],["daisy",44,56],["bush",74,55],["azalea",82,56],
    ["daisy2",57,41],["daisy",71,42,.8],["flower",56,43]
  ])stamp(...row);
}
function isCamp(b,sp,snap=state.snap){
  if(!b)return false;
  const kind=snap?.street_view?.rooms?.[b.interior_space_id]?.kind;
  if(kind)return kind==="camp";
  if(snap?.tycoon?.development?.start==="wilderness"){
    const rid=sp?.space_id||snap?.tycoon?.realm_id||"";
    if(rid&&b.interior_space_id===rid+"_home")return true;
  }
  return b.name==="拓荒营地";
}
// On construction, paving or relocation the server replaces a few tiles.
// Repaint the changed lots and the decorations that can overhang their edges.
// A whole new terrain or season still gets a clean layer.
function changedLots(old,sp){
  if(!old || old.space_id!==sp.space_id || old.width!==sp.width || old.height!==sp.height)return null;
  for(const k of ["elevations","stairs","cliff_styles","stair_styles"])
    if(old[k]!==sp[k] && JSON.stringify(old[k])!==JSON.stringify(sp[k]))return null;
  const areas=[];
  // Keep distant ends of a move separate. Expand small connected components as
  // cells arrive in scan order, then merge their overlapping margins.
  function mark(x,y,w=1,h=1){
    let x0=x-2,x1=x+w+2,y0=y-4,y1=y+h+2;
    for(let i=areas.length-1;i>=0;i--){
      const r=areas[i];
      if(x1<r.x0||r.x1<x0||y1<r.y0||r.y1<y0)continue;
      x0=Math.min(x0,r.x0);y0=Math.min(y0,r.y0);
      x1=Math.max(x1,r.x1);y1=Math.max(y1,r.y1);
      areas.splice(i,1);
    }
    areas.push({x0:Math.max(0,x0),y0:Math.max(0,y0),x1:Math.min(sp.width,x1),y1:Math.min(sp.height,y1)});
  }
  const clearing=s=>s.buildings.length<4 && s.buildings.some(b=>isCamp(b,s));
  const plaza=clearing(old)!==clearing(sp);
  const tiles=sp.tiles;
  for(let y=0;y<sp.height;y++)for(let x=0;x<sp.width;x++){
    const k=x+","+y;
    if(tiles[k]!==old.tiles[k] || (plaza&&tiles[k]==="stone_tile"))mark(x,y);
  }
  // Include the old and new footprints even if both use the same wall tile.
  for(const [s,other] of [[sp,old],[old,sp]])for(const b of s.buildings)
    if(!other.buildings.some(a=>a.interior_space_id===b.interior_space_id &&
        a.x===b.x && a.y===b.y && a.w===b.w && a.h===b.h))mark(b.x,b.y,b.w,b.h);
  return areas;
}

// Keep just the current town's ground. Windows, roofs, people, weather and
// interiors are drawn above it. No rendering state is written to the save.
function street(previous,sp,pal,key,geometry,width,height,topPad){
  const last=previous?.ground;
  const match=last?.key===key && last.canvas.width===width && last.canvas.height===height;
  if(match && previous.geometryKey===geometry)return last;
  const patches=match?changedLots(previous.space,sp):null;
  // A fresh art identity invalidates the viewport's cached grass particles.
  const layer=patches?{...last,ambientArt:{...last.ambientArt}}:{canvas:make(width,height),ambientArt:AmbientFX.art(),key};
  const {canvas,ambientArt}=layer;
  const brush=canvas.getContext("2d");
  brush.imageSmoothingEnabled=false;
  const bounds=(x0,y0,x1,y1)=>({x0:Math.max(0,x0),y0:Math.max(0,y0),x1:Math.min(sp.width,x1),y1:Math.min(sp.height,y1)});
  for(const r of patches||[bounds(0,0,sp.width,sp.height)]){
    // Draw a wider source area into the clipped destination so tall trees,
    // elevated tiles, and bridge rails crossing an edge remain intact.
    const area=patches ? bounds(r.x0-3,r.y0-2,r.x1+3,r.y1+6) : r;
    brush.save();
    brush.scale(1/PHASE_SCALE,1/PHASE_SCALE);
    brush.translate(0,topPad);
    if(patches){
      const top=r.y0?r.y0*TILE:-topPad;
      const rect=[r.x0*TILE,top,(r.x1-r.x0)*TILE,r.y1*TILE-top];
      brush.beginPath();brush.rect(...rect);brush.clip();brush.clearRect(...rect);
      for(const rows of [ambientArt.grass,ambientArt.rows])for(let y=area.y0;y<area.y1;y++)
        if(rows[y])rows[y]=rows[y].filter(t=>t.x<area.x0||t.x>=area.x1);
    }
    drawProjectedTerrain(brush,sp,pal,ambientArt,null,area);
    window.ValleyArt.landscape(brush,sp,TILE,area,ground);
    brush.restore();
    if(patches)for(const rows of [ambientArt.grass,ambientArt.rows])for(let y=area.y0;y<area.y1;y++)
      rows[y]?.sort((a,b)=>a.x-b.x);
  }
  return layer;
}
function ground(ctx,sp,area=null){
  if(!wild(sp)||!ready())return;
  if(!lawn)textures();
  const seed0=sp.valley_seed|0;
  seed=seed0+281;
  c=ctx;c.save();c.scale(3,3);
  const tile=(x,y)=>sp.tiles[x+","+y];
  const dirt=t=>["cobble","wood_floor","stone_tile"].includes(t);
  const assets=state.snap.tycoon.village.camp?.points;
  const season=state.snap.tycoon.outings?.season,grass=seasonal("lawn",season);
  const tent=assets&&sp.buildings.find(b=>isCamp(b,sp));
  const {x0,y0,x1,y1}=area||{x0:0,y0:0,x1:sp.width,y1:sp.height};
  for(let y=y0;y<y1;y++)for(let x=x0;x<x1;x++){
    const t=tile(x,y),X=x*16,Y=ty(sp,x,y)-16;
    if(tent&&x>=tent.x&&y>=tent.y&&x<tent.x+tent.w&&y<tent.y+tent.h){
      c.drawImage(grass,x%32*16,y%32*16,16,16,X,Y,16,16);
      continue;
    }
    if(!["grass","flower_grass","cobble","sand"].includes(t)||sp.stairs?.[x+","+y])continue;
    if(t==="sand"&&!assets)continue;
    c.drawImage(grass,(x%32)*16,(y%32)*16,16,16,X,Y,16,16);
    if(t==="flower_grass"&&season!=="冬")sprite("flower",X+8,Y+16,.82);
    if(t==="sand"){
      c.globalAlpha=.6;c.drawImage(sand,(x%8)*16,(y%8)*16,16,16,X,Y,16,16);c.globalAlpha=1;
    }
    if(t!=="cobble")continue;
    seed=(seed0^Math.imul(x+1,73856093)^Math.imul(y+1,19349663))>>>0;
    const inset=(x,y)=>dirt(tile(x,y))?0:1;
    const l=inset(x-1,y),r=inset(x+1,y),u=inset(x,y-1),b=inset(x,y+1);
    const a=l*ri(1,3),z=r*ri(1,3),h=u*ri(1,3),k=b*ri(1,3);
    c.drawImage(sand,x%8*16+a,y%8*16+h,16-a-z,16-h-k,X+a,Y+h,16-a-z,16-h-k);
    if(l||r||u||b)for(let j=0;j<17;j++){
      let v=ri(0,15),q=ri(-1,2);
      const color=pick(["#dfac64","#baad58","#eabe75","#deb574"]);
      if(l)rect(X+a-q,Y+v,2,1,color);
      if(r)rect(X+14-z+q,Y+v,2,1,color);
      if(u)rect(X+v,Y+h-q,1,2,color);
      if(b)rect(X+v,Y+14-k+q,1,2,color);
    }
  }
  verge(sp,season);
  seed=seed0+281;
  if(assets)riverside(sp,assets);
  else commons(sp,season);
  c.restore();
}
function riverside(sp,p){
  const flip=sp.valley_seed%2!==0;
  const pos=x=>flip?sp.width-1-x:x;
  const occupied=(x,y)=>sp.buildings.some(b=>x>=b.x&&x<b.x+b.w&&y>=b.y&&y<b.y+b.h);
  const stamp=(id,x,y,s=1,dx=0,dy=0)=>{
    const u=pos(x);
    if(!occupied(u,y))sprite(id,tx(u)+(flip?-dx:dx),ty(sp,u,y)+dy,s);
  };
  const row=y=>{
    const water=[];
    for(let x=16;x<=33;x++)if(sp.tiles[pos(x)+","+y]==="water")water.push(pos(x));
    return water.length?[Math.min(...water)*16,Math.max(...water)*16+16]:null;
  };
  for(let y=25;y<72;y++){
    const bounds=row(y);
    if(!bounds)continue;
    const above=row(y-1)||bounds,below=row(y+1)||bounds;
    for(let i=0;i<16;i++){
      const edge=j=>rnd(bounds[j]+((i<8?above:below)[j]-bounds[j])*Math.abs(i-7.5)/16+cos((y*16+i)*.23)*1.5);
      const left=edge(0),right=edge(1),Y=ty(sp,pos(26),y)-16+i;
      for(const [e,col] of [[7,"#758e3f"],[5,"#d5b160"],[3,"#b97e48"],[1,"#765a3f"],[-1,"#a1d9af"],[-3,"#63b7a6"],[-6,"#4da5a6"],[-9,"#3d91a0"],[-14,"#378296"]]){
        if(right-left+2*e>0)rect(left-e,Y,right-left+2*e,1,col);
      }
      for(let j=0;j<6;j++)rect(ri(left+3,right-3),Y,ri(1,4),1,pick(["#a4e2c752","#4c8ca584","#347fa67a"]));
      if(ri(0,12)===0){
        const a=ri(0,1)?left+4:right-4;
        oval(a,Y,3,1,"#2c7770");oval(a,Y-1,3,1,"#71aa51");rect(a-2,Y-2,2,1,"#c3cc62");
        if(ri(0,5)===0)rect(a,Y-3,2,2,"#ffb8ae");
      }
    }
    if(Math.abs(y-48)>2&&ri(0,2))for(const i of [-1,1]){
      sprite(pick(["flower","daisy","bush","azalea","daisy2"]),bounds[i===1?1:0]+i*ri(9,16),ty(sp,pos(26),y),ri(6,11)/10);
    }
  }
  const planks=[];
  for(let x=16;x<34;x++)if(sp.tiles[pos(x)+",47"]==="wood_floor")planks.push(pos(x));
  if(planks.length){
    const left=Math.min(...planks)*16-3,right=(Math.max(...planks)+1)*16+3,Y=ty(sp,pos(26),47)-16;
    for(let x=left;x<right;x+=6){
      rect(x,Y-1,6,37,"#4f302b");rect(x,Y,5,32,pick(["#c0783d","#b36835","#be8044"]));
      rect(x,Y,1,32,"#e3a95f");rect(x,Y+32,5,2,"#84462e");
      for(let j=0;j<5;j++)rect(x+ri(1,4),Y+ri(2,25),1,3,"#97552f");
    }
    for(const y of [Y-1,Y+31]){
      rect(left,y-2,right-left,4,"#5c3327");rect(left,y-2,right-left,2,"#e2a24b");
      for(let x=left;x<right;x+=21){rect(x,y-6,5,13,"#5b3527");rect(x+1,y-6,3,12,"#ae6338");rect(x,y-6,5,2,"#ffd478")}
    }
  }
  // Only soft ground cover lives in this bitmap. Interactive objects
  // come from the very same spatial records used for WASD and E.
  for(const row of [
    ["bush",33,41],["azalea",32,44,1.25],["bush",35,51,1.1],["daisy",34,51],
    ["bush",31,45],["azalea",30,51],["bush",31,50],["azalea",44,54,1.4],["bush",44,53],
    ["bush",45,41],["azalea",46,41],["bush",49,41],["daisy2",48,42],["azalea",49,44],
    ["flower",38,51],["daisy",45,52],["flower",42,43],["daisy",43,41],["bush",39,42],
    ["flower",37,42],["azalea",51,53],["bush",49,54],["daisy2",34,54],["daisy2",39,51],
    ["bush",49,45],["daisy",50,45],["bush",32,52],["bush",43,56],
  ])stamp(...row);
  const home=sp.buildings.find(b=>isCamp(b,sp));
  if(home)clothes(home.x*16+26,ty(sp,home.x,home.y)-3);
}


const small = new Map();
const motion = matchMedia("(prefers-reduced-motion: reduce)");
// A little print for the inside cover. Its landmarks change with the chosen start.
function postcard(el,start,evening){
  if(!ready()){
    Promise.all(pics.map(im=>im.decode())).then(()=>{
      if(el.isConnected)postcard(el,start,evening);
    }).catch(()=>{});
    return;
  }
  const prior=c,priorSeed=seed;
  if(!lawn)textures();
  focus(el);seed=47;
  const campStart=start==="wilderness",city=start==="grown",sunset=city||campStart&&evening;
  c.drawImage(lawn,0,0);
  for(let i=0;i<115;i++){
    const j=rnd(28+4*sin(i*.099)+i*.035);
    rect(j-16,i,35,1,"#af8846");rect(j-15,i,32,1,"#ebd089");
    rect(j-13,i,28,1,"#87d5c1");rect(j-11,i,24,1,"#46929c");
    rect(j+ri(-10,6),i,ri(1,5),1,"#90dcc8");
  }
  for(let i=0;i<20;i++)c.drawImage(sand,0,i,128,1,40,68+i,150,1);
  for(let i=0;i<12;i++){
    const x=3+i*4;
    rect(x,67,4,24,"#743f31");rect(x,67,3,22,i%3?"#b57743":"#dd9754");
  }
  for(const y of [65,86]){
    rect(1,y,51,4,"#60382b");rect(1,y,51,2,"#edb361");
    for(let x=3;x<55;x+=16){rect(x,y-5,4,10,"#623225");rect(x+1,y-4,2,8,"#d48d4e")}
  }
  for(let i=0;i<13;i++)sprite(pick(["oak","cherry","birch","fir"]),16*i-3,ri(17,32),1.27);
  for(let x=59;x<182;x+=16)sprite("rail",x,34);
  if(campStart){
    clothes(116,42);camp(93,65);
    sprite("lumber",63,68);sprite("boxes",121,65,.76);
    campfire(95,86);steam(95,79,.9);
  }else{
    sprite(city?"house":"cottage",87,68,1.03);
    if(city)sprite("cottage",158,68,.92);else field(147,53);
    sprite("bench",76,104);sprite("lamp",52,70);
    sprite("post",122,72);
  }
  sprite("birch",1,69,1.48);sprite("cherry",164,61,1.35);
  sprite(sunset?"lit":"lamp",142,91,1.17);
  sprite("azalea",156,89);sprite("daisy2",70,102);
  sprite("cherry",51,131,1.4);sprite("oak",169,130,1.4);
  sprite("bush",9,105,1.42);
  if(sunset){
    rect(0,0,180,114,city?"#43295163":"#ee884023");
    glow(143,61,28,"#ffc2699c");
    if(campStart)glow(95,80,24,"#ffe166ab");
    else for(const x of [71,103,163])glow(x,49,13,"#ffc858d2");
  }
  for(let j=0;j<24;j++)rect(ri(0,180),ri(0,112),2,1,"#ffd9c0");
  seed=priorSeed;c=prior;
}
function icon(el,what,happy=false,personId=""){
  if(!el)return;
  if(!ready()){
    if(!el.dataset.waiting){
      el.dataset.waiting="1";
      Promise.all(pics.map(im=>im.decode())).then(()=>{if(el.isConnected)icon(el,what,happy,personId)}).catch(()=>{});
    }
    return;
  }
  focus(el);c.clearRect(0,0,el.width,el.height);
  if(what==="coin")coin();
  else if(what==="portrait")portrait(happy,personId);
  else if(["rain","snow","cloudy"].includes(what)){
    if(what==="cloudy")sprite("sun",10,17,.62);
    const col=what==="rain"?"#74a5be":"#e2e5cd";
    for(const [x,y,w,h] of [[8,12,5,3],[12,9,4,5],[17,12,4,3]]){
      oval(x,y,w+1,h+1,"#383648");oval(x,y,w,h,col);
    }
    rect(6,10,13,5,col);rect(10,6,4,1,"#fffbe5");rect(5,10,4,1,"#fffbe5");
    for(let x=6;x<21;x+=6){
      if(what==="rain")stroke(x,17,x-1,20,"#8ad8ff");
      if(what==="snow"){rect(x,17,1,4,"#f6ffff");rect(x-1,18,3,1,"#f6ffff");}
    }
  }else if(what==="soup")soup(12,15);
  else if(what==="wheat")wheat(4,3);
  else if(what==="bread"){
    for(let k=0;k<3;k++){const x=5+k*6,y=15-k*2;oval(x,y,5,6,"#683427");oval(x,y-1,4,5,"#dc8638");stroke(x-2,y-4,x+1,y-1,"#fff3a9",2)}
  }else if(what==="note"){
    rect(8,5,3,13,"#704538");rect(10,4,10,4,"#965137");rect(18,4,3,12,"#704538");
    for(const [x,y] of [[6,18],[16,16]]){oval(x,y,5,4,"#593039");oval(x,y-1,4,3,"#f9bc58");rect(x-2,y-2,3,1,"#fff0a4")}
  }else if(cut[what])sprite(what,el.width/2,el.height,el.width/Math.max(...cut[what].slice(3)));
}
function roof(ctx,b,sp,lighting) {
  if(!wild(sp)||!ready())return false;
  const key=b.interior_space_id.slice(sp.space_id.length+1);
  if(["mill","sawmill","bakery","furniture"].includes(key)){
    TownArt.exterior(ctx,key,b,sp,lighting,TILE);return true;
  }
  // Guy ropes, poles and the slanting canvas extend beyond the 5x5
  // footprint. Composite the entire tent in scene(), never into the street.
  return isCamp(b,sp);
}
let tentFront;
function drawTent(b,sp){
  if(!tentFront){
    const dst=c;
    tentFront=make(126,100);focus(tentFront);
    c.save();c.translate(51,84);c.scale(1.23,1.33);camp(0,0);c.restore();
    c=dst;
  }
  c.drawImage(tentFront,tx(b.door_x)-38,ty(sp,b.door_x,b.door_y)-92);
}
// The soil, stalks and water are a projection of the same cells used by E.
// Each furrow lines up with a tile, including on the mirrored riverbank.
function cropBed(sp,b,key,minute,t){
  const X=b.x*16,Y=ty(sp,b.x,b.y)-16,W=b.w*16,H=b.h*16;
  const oldSeed=seed;seed=X*1291+Y;
  // A low, uneven earthen berm and loose clods, with a grass cover
  // until the hoe has turned this particular square.
  rect(X-1,Y-1,W+2,H+3,"#69432c");rect(X,Y-1,W,H+1,"#b78043");
  for(let j=0;j<W;j+=3){
    rect(X+j,Y-2,ri(1,4),2,pick(["#975a32","#d3a059","#ac673b"]));
    rect(X+j,Y+H,ri(1,4),ri(1,3),pick(["#74462b","#99623c","#b87942"]));
  }
  for(let j=0;j<H;j+=3)for(const u of [X-2,X+W-1])
    rect(u,Y+j,ri(2,3),ri(1,4),pick(["#95582f","#b67a45","#77512e"]));
  for(let i=0;i<b.cells.length;i++){
    const cell=b.cells[i],stage=cell.stage,wet=stage==="wet",ripe=wet&&cell.ripe<=minute;
    const x=X+i%b.w*16,y=Y+floor(i/b.w)*16;
    if(stage==="grass"){
      rect(x,y,16,16,"#946236");
      for(let j=0;j<23;j++){
        const u=x+ri(0,12),v=y+ri(0,14);
        rect(u,v,ri(1,4),ri(1,2),pick(["#76622e","#ac7941","#b9894d","#865631","#c59857"]));
      }
      for(let j=0;j<3;j++){
        const u=x+ri(3,12),v=y+ri(3,14);
        rect(u-2,v,5,1,"#745031");rect(u,v-3,1,4,"#5f6a28");
        rect(u-1,v-2,3,2,"#768331");rect(u+1,v-3,2,1,"#bec64e");rect(u-2,v-3,1,2,"#a6b645");
      }
      continue;
    }
    rect(x,y,16,16,wet?"#51352b":"#834728");
    for(let j=0;j<3;j++){
      const v=y+1+j*5;
      rect(x,v+1,16,3,wet?"#714437":"#b46737");
      rect(x+1,v,14,2,wet?"#855242":"#cc8043");
      for(let k=0;k<4;k++){
        rect(x+ri(0,13),v+ri(1,3),ri(1,3),1,wet?"#5e3933":"#a0542e");
        rect(x+ri(0,13),v,ri(1,3),1,wet?"#9a6951":"#e39951");
      }
      if(wet&&j===1&&!ripe)rect(x+3+i%5,v+4,4,1,"#9ba291");
      if(stage==="sown"||stage==="cut"||wet){
        for(let k=0;k<3;k++){
          const u=x+3+k*5+(i+j)%2,base=v+3;
          if(stage==="cut"){rect(u,base-2,1,3,"#d49a4f");rect(u+1,base-1,1,2,"#f1c660");continue;}
          if(!wet){rect(u-1,base-1,3,2,"#70402c");rect(u,base-1,2,1,"#ffdb81");continue;}
          const age=120-cell.ripe+minute;
          const h=ripe?8+(k+i)%3:age<32?2:age<80?4:6;
          const sway=ripe?rnd(sin(t*2+j*.3+i*.6)):0;
          rect(u-1,base,3,1,"#4c392a");
          stroke(u,base,u+sway,base-h,ripe?"#986229":"#42622b");
          rect(u-1,base-h+1,1,2,ripe?"#e59922":"#82aa3d");
          rect(u+1,base-h,1,2,ripe?"#ffce39":"#b4d757");
          if(h>=6){
            rect(u+sway-1,base-h-2,3,4,ripe?"#d3891a":"#8eae37");
            rect(u+sway-1,base-h-2,2,3,ripe?"#ffd844":"#bbce4d");
            rect(u+sway,base-h-3,1,2,ripe?"#fff595":"#e0ed7d");
          }
        }
      }
    }
  }
  if(key!=="garden"){
    rect(X-5,Y-1,4,H+2,"#62452c");rect(X-4,Y-1,2,H+2,"#459da0");
    for(let v=3;v<H;v+=9)rect(X-4,Y+(v+floor(t*4))%H,2,1,"#a8ece0");
  }
  for(const u of [X-1,X+W-1])for(const v of [Y,Y+H]){
    rect(u-1,v-6,4,7,"#563125");rect(u,v-4,2,4,"#a65e2d");rect(u-1,v-6,3,2,"#f5cd75");
  }
  if(key!=="south"){
    const u=X+W+1,v=Y+2;
    rect(u-1,v-10,3,12,"#603520");rect(u,v-9,1,10,"#de994c");
    rect(u-5,v-14,11,10,"#522d22");rect(u-4,v-13,9,8,"#a96132");
    rect(u-4,v-13,9,1,"#ffcb71");rect(u,v-11,1,6,"#ffb727");
    for(const off of [-2,1])for(let j=0;j<2;j++)rect(u+off,v-11+j*2,2,1,"#ffe98a");
  }
  seed=oldSeed;
}
function trunk(x,y,small){
  oval(x,y,9,3,"#32262355");rect(x-6,y-6,12,6,"#5f3927");rect(x-5,y-6,3,6,"#ac5a2b");
  rect(x+1,y-5,2,6,"#8e452a");oval(x,y-6,6,3,"#603224");oval(x,y-6,5,2,"#e9a955");
  oval(x,y-6,3,1,"#c17c39");rect(x-1,y-6,2,1,"#ffcf74");
  if(small){rect(x,y-16,1,10,"#4c7432");oval(x-2,y-12,3,2,"#54782c");oval(x+2,y-16,3,2,"#577b2d");rect(x+1,y-17,3,2,"#bad34a");}
}
const stoneArt=["......ooooo.......","....oollllhoo.....","...ollhhhllhmmo...","..olhhllllhhmmso..",
  ".ollllhhhhmmsmso..",".ohhhlhhhmmmssmso.","olhmmhhhmhmssmmso.","ohmmhmmhmmssmmsso.",
  "ohmhmmmmmssmmsssoo","ommmsmmmsmmssssdoo",".osmmssmmsssssdoo.",".oodssssdssddoo...","...oooooooooo....."];
const stoneInk={o:"#45343c",d:"#51424d",s:"#645967",m:"#837986",h:"#a5999a",l:"#d2c6ae"};
let slateTile;
function slate(x,y,s=1,reverse=false){
  if(!slateTile){
    const ctx=c;slateTile=make(18,13);focus(slateTile);pix(stoneArt,stoneInk,0,0);c=ctx;
  }
  const w=rnd(18*s),h=rnd(13*s);
  c.save();c.translate(rnd(x),rnd(y));if(reverse)c.scale(-1,1);
  c.drawImage(slateTile,-floor(w/2),-h,w,h);c.restore();
}
function resource(sp,node,id,x,y,t,minute,canopy){
  const kind=node.kind,pulse=TownLabor.pulse(),hit=pulse?.id===id&&!motion.matches;
  const elapsed=hit?performance.now()-pulse.start:1e6;
  const strength=clamp(1-elapsed/320,0,1);
  const tree=["tree","timber","pine"].includes(kind);
  if(node.due){
    if(tree)trunk(x,y,node.due-minute<=1440);
    if(elapsed>470||!pulse.finish)return;
  }
  c.save();c.translate(x+rnd(sin(elapsed*.046)*strength*2),y);
  if(node.due){
    const q=clamp(elapsed/465,0,1);c.globalAlpha*=1-q*q;
    if(tree)c.rotate(-q*q*1.35);else c.scale(1+q*.14,1-q*.72);
  }
  if(tree){
    const image=canopy?.image||seasonal(kind==="pine"?"pine":"oak",state.snap.tycoon.outings.season);
    const s=canopy?.scale||(kind==="timber"?1.36:1);
    if(state.snap.actors.some(a=>a.space_id===sp.space_id&&Math.abs(a.x-node.x)<2*s&&
        a.y<=node.y&&a.y>node.y-3*s))c.globalAlpha*=.43;
    oval(3,0,rnd(13*s),4,"#28332955");
    c.drawImage(image,rnd(-image.width*s/2),rnd(-image.height*s),rnd(image.width*s),rnd(image.height*s));
    if(node.cut){rect(-4,-9,node.cut+2,2,"#55312b");rect(-3,-8,node.cut+1,1,"#ffda86");}
  }else if(kind==="branch"){
    oval(0,0,7,2,"#3b2d213f");stroke(-6,-3,4,-8,"#5b3024",3);stroke(-6,-3,4,-8,"#cd8950",1);
    stroke(0,-5,0,-10,"#573922",2);rect(-6,-2,2,2,"#ffe7a4");rect(1,-11,3,2,"#c4d85a");
  }else{
    const large=kind==="boulder";
    const small=kind==="pebble",flip=(node.x*13+node.y)%2;
    oval(1,0,large?16:small?7:11,large?5:3,"#33284255");
    if(large)slate(2,-5,1.47,true);
    slate(large?-3:0,1,large?1.36:small?.54:1.07,flip);
    if(large||small)slate(large?9:5,1,large?.73:.34,!flip);
    if(!small){
      rect(-8,-5,3,1,"#b7ab93");rect(4,-7,3,2,"#777b53");
      rect(6,-8,2,1,"#b7c671");rect(-6,-9,3,1,"#f5ebce");
    }
    for(let j=0;j<node.cut;j++){
      const u=[-3,2,-5][j],v=[-13,-10,-7][j],a=j%2?-1:1;
      stroke(u,v,u+3*a,v+3,"#463646");stroke(u+3*a,v+3,u+a,v+6,"#3e3342");rect(u+a+1,v+4,1,2,"#c3c4be");
    }
  }
  if(strength>0)for(let i=0;i<9;i++){
    const q=1-strength;
    rect(sin(i*31)*15*q,-6-(i%3+2)*4*q+14*q*q,2,2,tree?i%2?"#ffe39a":"#d48341":i%2?"#ffffd9":"#a19fab");
  }
  c.restore();
}
function cart(x,y,stone=false){
  const d="#46292a";
  for(const u of [-9,7]){
    oval(x+u,y,4,4,d);oval(x+u,y,3,3,"#a05c31");rect(x+u-1,y-1,3,3,"#4f4044");rect(x+u,y,1,1,"#f9d592");
  }
  rect(x-12,y-11,24,10,d);rect(x-11,y-10,22,7,"#aa5d31");rect(x-11,y-10,22,2,"#e49945");
  rect(x-11,y-6,22,1,"#763c2b");for(const u of [-9,7])rect(x+u,y-11,2,9,"#69535a");
  if(stone){slate(x-4,y-8,.73);slate(x+5,y-8,.65,true);rect(x-11,y-10,22,2,"#e49945");}
  else {rect(x+11,y-5,10,2,d);rect(x+14,y-6,7,1,"#e89c49");}
}
function pile(x,y,row,t){
  oval(x,y,9,3,"#32273766");
  if(row.item==="grain")wheat(x-7,y-16);
  else if(row.item==="stone")slate(x,y,row.heavy?1.25:.8);
  else sprite(row.item==="wood"?"lumber":"boxes",x,y,row.heavy?1.14:.82);
  const v=y-19+rnd(sin(t*3));
  rect(x-1,v-2,3,5,"#653723");rect(x-2,v-1,5,3,"#653723");
  rect(x,v-2,1,5,row.collect?"#8be5db":"#ffee88");rect(x-1,v,3,1,"#fff6c7");
}
function yardFloor(sp,yard,stone){
  const x=yard.x*16,y=ty(sp,yard.x,yard.y)-16,w=yard.w*16,h=yard.h*16;
  const prev=seed;seed=yard.x*107+yard.y*83;
  for(let j=0;j<h;j+=2){
    const m=ri(0,4)+(j<4||h-j<6?4:0);
    rect(x+m,y+j,w-m-ri(1,5),3,stone?"#a48b72":"#ad824b");
    rect(x+m+1,y+j,w-m-ri(4,7),2,stone?"#b29d83":"#bc945b");
  }
  for(let i=0;i<146;i++){
    rect(x+ri(3,w-5),y+ri(2,h-1),ri(1,3),1,pick(stone?["#766257","#d5c1a2","#927164"]:["#d7b36e","#826039","#977245"]));
  }
  if(stone)for(let j=0;j<10;j++)rect(x+w/2-13,y+18+j*5,27,3,"#76503a");
  if(stone)for(const dx of [-9,8]){
    rect(x+w/2+dx,y+14,4,h-12,"#48404d");rect(x+w/2+dx,y+14,2,h-12,"#b8b7a3");
  }
  seed=prev;
}
function yard(sp,key,b,t){
  const stone=key==="stone",d="#472932",wood="#ad5930",top="#eda852",edge="#655058";
  const X=b.x*16,Y=ty(sp,b.x,b.y)-16;
  const post=(x,y,h)=>{rect(x-2,y-h,5,h,d);rect(x-1,y-h,3,h-1,wood);rect(x-1,y-h,1,h-2,top);rect(x-2,y-h,5,2,"#ffcf75");};
  const beam=(x,y,u,v)=>{
    stroke(x,y,u,v,d,4);stroke(x+1,y,u+1,v,wood,2);stroke(x+1,y,u+1,v,top,1);
  };
  c.save();c.translate(X,Y);c.scale(b.w/6,b.h/4);
  if(stone){
    // Three broken shelves of slate, with bright upper edges and seams.
    const rock=["#493b4c","#665661","#82737a","#a39490","#c3b6a1","#e0c899"];
    for(let j=0;j<3;j++)for(let i=0;i<8;i++){
      const x=i*12-2+j%2*3,y=j*10-16+(i*3+j*5)%7+Math.abs(4-i)*2;
      if(j===2&&i>=3&&i<=4)continue;
      const w=13+(i*5)%3,h=12+(i+j*3)%4;
      rect(x,y+3,w+1,h,rock[0]);rect(x+1,y+2,w-1,h-1,rock[1]);
      rect(x+1,y+3,w-3,h-4,rock[2]);rect(x+2,y+4,3,h-5,rock[3]);rect(x+3,y,w-3,5,rock[4]);
      rect(x+1,y+2,w-1,2,rock[3]);rect(x+3,y,w-4,1,rock[5]);
      rect(x+5,y+5,5,1,rock[4]);rect(x+7,y+7,2,1,rock[1]);
    }
    rect(34,2,26,24,"#392a38");rect(37,6,20,21,"#241c2c");
    post(33,29,31);post(61,29,31);beam(29,-3,62,-3);beam(33,7,40,0);beam(52,0,58,7);
    for(const x of [34,60]){rect(x-3,9,5,6,d);rect(x-2,10,3,3,"#f4be57");rect(x-1,10,2,2,"#fff8ac");}
    for(const x of [7,19,79,90])slate(x,27+x%8,x%2?1:.85,x%3===1);
    post(82,39,54);beam(61,-16,86,-16);beam(68,-13,81,1);
    oval(65,-13,4,4,d);oval(65,-13,3,3,"#98999d");rect(64,-14,2,2,edge);
    const q=12+rnd(sin(t)*2);
    stroke(65,-10,65,q,d);rect(62,q,7,4,edge);rect(63,q,6,2,"#c1bab1");
    cart(48,40,true);
    if(b.level>1){cart(18,48,true);sprite("boxes",79,48,.9);}
  }else{
    // A cedar shelter with an open log bay, sawhorse and tool rack.
    oval(37,27,32,6,"#40242460");
    rect(9,1,47,26,d);rect(11,3,42,23,"#6b3726");
    for(let j=0;j<5;j++){rect(11,3+j*4,43,2,"#925036");rect(11,4+j*4,43,1,"#ad6640");}
    rect(15,8,23,17,"#40272a");
    for(const x of [9,41,56])post(x,30,33);
    for(let j=0;j<17;j++){
      const dx=floor(j*.65),u=13-dx,v=-15+j;
      rect(u,v,42+2*dx,1,d);
      rect(u+2,v,38+2*dx,1,["#334d41","#66985d","#557d53","#426348"][j%4]);
      for(let k=u+5+floor(j/4)%2*4;k<u+40+dx*2;k+=9)rect(k,v,1,1,"#354e40");
    }
    beam(3,1,14,-15);beam(52,-15,63,1);
    rect(2,2,62,4,d);rect(3,2,60,2,top);rect(11,-16,46,3,d);rect(13,-16,42,1,"#e88c40");
    for(let j=0;j<2;j++)for(let i=0;i<3-j;i++){
      const x=18+i*7+j*4,y=23-j*7;
      oval(x,y,4,4,d);oval(x,y,3,3,"#d88b38");oval(x,y,2,2,"#ffcf72");rect(x,y-1,1,2,"#a35124");
    }
    for(const x of [68,88])post(x,26,24);
    beam(64,6,89,6);beam(64,16,89,16);
    for(const x of [69,77,85]){
      stroke(x,5,x-3,21,d,2);stroke(x,5,x-3,21,top);
      rect(x-3,2,7,5,d);rect(x-2,3,5,3,"#94a3a9");rect(x+2,3,1,4,"#e2e2d4");
    }
    sprite("lumber",14,38,.92);sprite("lumber",25,43,.91);
    for(const x of [37,56]){beam(x,32,x+6,44);beam(x+6,32,x,44);}
    rect(33,31,35,6,d);rect(34,32,33,3,"#ac5d29");rect(35,32,30,1,top);oval(65,34,3,3,"#e29648");
    for(let i=0;i<3;i++){
      const x=74+i*8;
      rect(x-4,41,8,4,"#764427");sprite("pine",x,41,.39);
    }
    if(b.level>1){cart(17,50);sprite("lumber",16,47,.85);sprite("boxes",79,54,.73);}
  }
  // The sign and gold front strip mark the usable end of the yard.
  post(68,57,18);rect(60,35,18,12,d);rect(61,36,16,9,"#eab060");rect(62,37,14,7,"#7f4729");
  if(stone)slate(69,44,.55);else sprite("lumber",69,45,.5);
  for(let i=0;i<3;i++){rect(44,51+i*4,19,3,"#72412b");rect(45,51+i*4,16,1,"#efbc6a");}
  c.restore();
}
function tree(ctx,ent,dx,dy,dw,dh,snap) {
  if(!snap.tycoon?.village||!ready()||ent._floor||!ent.tags?.includes("tree"))return false;
  c=ctx;c.save();c.scale(3,3);
  const x=(dx+dw/2)/3,y=(dy+dh)/3;
  const live=window.CafeUI?.current()||snap.tycoon,n=live.outdoors?.nodes[ent.entity_id];
  const season=snap.tycoon.outings?.season;
  const which=ent.name.includes("樱")&&season==="春"?"cherry":ent.name.includes("松")?"pine":(ent.x+ent.y)%3?"oak":"birch";
  const base=1.3+((ent.x*7+ent.y*13)%9)/24;
  const byRoof=snap.space.buildings.some(b=>x/16>=b.x-1&&x/16<=b.x+b.w+1&&ent.y>=b.y+b.h&&ent.y<b.y+b.h+2);
  const s=window.ValleyPlan?.active() ? .88 : byRoof ? .98 : base;
  const img=seasonal(which,season);
  if(n?.due){
    resource(snap.space,n,ent.entity_id,x,y,0,live.clock.minute,{image:img,scale:s});
    c.restore();return true;
  }
  const hit=TownLabor.pulse();
  if(hit?.id===ent.entity_id&&!motion.matches){
    const age=performance.now()-hit.start;
    if(age<350)c.translate(rnd(sin(age*.055)*3*(1-age/350)),0);
  }
  const near=snap.actors.some(a=>a.space_id===snap.space.space_id&&Math.abs(a.x*16+8-x)<26&&
    ty(snap.space,Math.round(a.x),Math.round(a.y))<=y&&ty(snap.space,Math.round(a.x),Math.round(a.y))>y-52);
  oval(x+6,y,Math.round(16*s),rnd(6*s),"#1e4d463e");oval(x+3,y,15,6,"#28443247");oval(x+1,y,9,3,"#3c433086");
  if(near)c.globalAlpha=.48;
  c.drawImage(img,rnd(x-img.width*s/2),rnd(y-img.height*s),rnd(img.width*s),rnd(img.height*s));
  if(n?.cut){rect(x-6,y-10,n.cut+4,3,"#4d2820");rect(x-5,y-9,n.cut+2,2,"#ffcf81");}
  if(which==="cherry"){
    for(let i=0;i<18;i++)rect(x+sin(i*31)*18,y+cos(i*17)*6,i%2?1:2,1,i%3?"#ffcaba":"#e89386");
  }
  c.restore();return true;
}
function character(ctx,snap,act,st,x,y,now) {
  if(!snap.tycoon?.village||!ready()||act.posture!=="standing"||act.holding_id||act.actor_status!=="active")return false;
  if(act.is_player&&window.TownLife?.restPose())return true;
  const r=snap.tycoon.residents[act.actor_id];
  const mayor=act.is_player&&!act.appearance?.custom_frames?.down?.length;
  if(!mayor && (!r||r.source!=="local"||act.appearance?.custom_frames?.down?.length))return false;
  const style=mayor?-1:variety(r.name);
  const frame=st.moving&&!motion.matches?[0,1,0,2][floor(now/104)%4]:0;
  const dir=st.dir||act.facing||"down",blink=!motion.matches&&!st.moving&&((now+(style+1)*671)%4190<118);
  const key=[style,frame,dir,blink].join("/");
  if(!small.has(key)){
    const img=make(24,34);focus(img);person(12,30,style,frame,dir,blink);
    small.set(key,img);
  }
  const scale=state.zoom<.44?3.3:state.zoom>.82?2.8:3.35;
  ctx.drawImage(small.get(key),rnd(x-12*scale),rnd(y-30*scale),rnd(24*scale),rnd(34*scale));
  return true;
}
function flowerArbor(sp,info,t){
  const park=info.village.park;
  if(!park)return;
  const season=info.outings.season,m=info.clock.minute%1440;
  const late=m<375||m>=1060;
  const y=park.side==="north"?45:50;
  const palette=({"春":["#4c632a","#719339","#a9bb55","#b47eb0","#ffd0ef"],
      "夏":["#245337","#43804b","#81b455","#6f70b9","#c2b4ef"],
      "秋":["#733922","#b7511a","#df9130","#c98126","#ffda7a"],
      "冬":["#657282","#bdcfe1","#f4feff","#a7bbdc","#ecfdff"]})[season];
  if(!palette)return;
  for(const x of [60,66]){
    const X=x*16,Y=ty(sp,x,y);
    oval(X+16,Y,21,4,"#5030234c");
    for(const dx of [-1,31]){
      rect(X+dx-1,Y-32,5,31,"#633524");rect(X+dx,Y-29,3,28,"#ae5f33");
      rect(X+dx,Y-28,1,24,"#ffc473");rect(X+dx-2,Y-6,7,5,"#70524c");
      rect(X+dx-1,Y-5,5,3,"#ac8971");
    }
    rect(X-5,Y-32,43,5,"#522b27");rect(X-4,Y-31,41,2,"#e28a4c");
    for(let j=0;j<8;j++){
      const i=X-3+5*j,h=Y-31-(j*7+x)%4;
      oval(i,h,5,5,palette[0]);oval(i,h-2,5,4,palette[1]);oval(i-1,h-5,3,2,palette[2]);
      const size=4+(x*3+j*5)%8;
      for(let k=0;k<size;k+=2){
        const u=i+sin(t*1.9+j)*k*.13;
        rect(u,h+3+k,3,3,palette[3]);rect(u,h+4+k,2,1,palette[4]);
      }
    }
    for(const dx of [2,27]){
      rect(X+dx,Y-22,5,7,"#783b20");rect(X+dx+1,Y-21,3,4,late?"#fff8bc":"#ffba62");
      if(late)glow(X+dx+2,Y-19,15,"#ffb432a8");
    }
  }
}
const scales={cart:1.52,well:1.27,lumber:1.15,boxes:1.12,post:1,bench:1.04,planter:.82,rail:1.06};
function props(drawList,snap){
  const spots=snap.street_view?.roam?.spots||[];
  for(const item of spots){
    if(item.use in scales||item.use==="lantern"||item.use==="resource"||item.use==="pile")
      drawList.push({kind:"landmark",point:item,yBottom:item.y+1});
  }
  // A depleted stone leaves the interaction list immediately. Finish its
  // crumbling animation without keeping a hidden obstacle on the street.
  const hit=TownLabor.pulse();
  if(hit?.finish&&hit.job==="stone"&&!motion.matches&&performance.now()-hit.start<470&&
     !spots.some(p=>p.target_id===hit.id)){
    drawList.push({kind:"landmark",point:{use:"resource",target_id:hit.id,x:hit.x,y:hit.y,footprint:[1,1]},
                   yBottom:hit.y+1});
  }
  for(const [key,b] of Object.entries(snap.tycoon.outdoors?.yards||{}))
    drawList.push({kind:"landmark",point:{...b,footprint:[b.w,b.h],use:"yard",key},yBottom:b.y+b.h-.7});
}
function prop(ctx,sp,point){
  const live=window.CafeUI?.current()||state.snap.tycoon, camp=live.village.camp;
  const {x,y,use,target_id}=point;
  const X=(x+point.footprint[0]*.5)*16,Y=ty(sp,x,y);
  c=ctx;c.save();c.scale(3,3);
  const now=motion.matches?0:performance.now()/1000;
  if(use==="yard")yard(sp,point.key,point,now);
  else if(use==="resource"){
    const n=live.outdoors?.nodes[target_id];
    if(n&&(!n.edge||n.due))resource(sp,n,target_id,X,Y,now,live.clock.minute);
  }else if(use==="pile"){
    const load=live.outdoors?.piles[target_id];
    if(load)pile(X,Y,load,now);
  }else if(use==="lantern"){
    const m=live.clock.minute%1440,lit=camp.lights?.[target_id]??(m<365||m>=1060);
    oval(X,Y,6,2,"#472c2844");sprite(lit?"lit":"lamp",X,Y,1.04);
    if(lit)glow(X,Y-26,22,"#ffcc65be");
  }else{
    sprite(use==="cart"?"truck":use,X,Y,scales[use]);
    if(use==="planter"&&camp.flowers?.[target_id]===live.today.day)
      for(const i of [-5,0,4]){rect(X+i,Y-15-i%3,2,2,"#d5fafa");rect(X+i,Y-16-i%3,1,1,"#eefeff");}
    if(use==="well"&&camp.bucket) {
      rect(X-10,Y-6,7,6,"#593828");rect(X-9,Y-5,5,4,"#aa6634");rect(X-9,Y-5,5,2,"#7ee4e1");
    }
  }
  c.restore();
}
function scene(ctx,snap,now) {
  const info=snap.tycoon;
  if(!info?.village||!ready()||snap.space.space_id!==info.realm_id)return;
  const sp=snap.space,t=motion.matches?1:now/1000;
  const v=info.village, pts=v.camp?.points;
  const current=window.CafeUI?.current();
  const live=current?.realm_id===info.realm_id&&current.village?current:info;
  const a=live.village.camp;
  c=ctx;c.save();c.scale(3,3);
  flowerArbor(sp,live,t);
  if(live.outdoors){
    for(const [key,b] of Object.entries(live.outdoors.beds))cropBed(sp,b,key,live.clock.minute,t);
    for(const [key,b] of Object.entries(live.outdoors.yards))yardFloor(sp,b,key==="stone");
  }
  if(pts){
    const [x,y]=pts.fire, fx=tx(x),fy=ty(sp,x,y)-2;
    if(a.task?.key==="soup"||a.choice==="soup"&&a.plot==="empty"&&live.today.day===1)
      pot(fx,fy-1,a.task?.key==="soup"?a.task.spent/10:1,t);
    else{
      campfire(fx,fy,true);
      for(let j=0;j<6;j++){const xx=fx+sin(j*16+t*5)*3,h=sin(t*6+j)*2+4;rect(xx,fy-3-h,2,h,"#f67a2a");rect(xx,fy-2-h,2,h-1,"#ffdc53")}
      steam(fx,fy-9,t*.57);
    }
    const [gx,gy]=pts.garden,sx=tx(gx),sy=ty(sp,gx,gy)-7;
    if(!live.outdoors&&a.plot==="empty"&&a.choice&&a.task?.key!=="sow"){
      // Mark the empty plot without painting a full crop before sowing.
      for(const i of [-1,1])for(const j of [-1,1]){
        const X=sx+i*18,Y=sy+j*14;
        rect(X-1,Y-5,3,6,"#683d24");rect(X,Y-4,1,5,"#e6ab68");rect(X-1,Y-5,3,2,"#ffe09a");
      }
    }
    if(!live.outdoors&&a.plot!=="empty"||a.task?.key==="sow"){
      field(sx,sy,a.task?.key==="sow"?a.task.spent/14:a.plot==="harvested"?0:1);
      if(a.plot==="watered"){
        const ripe=live.clock.minute>=a.ripe;
        for(let j=0;j<4;j++)for(let k=0;k<7;k++){
          const X=sx-18+k*6,Y=sy-10+j*6;
          rect(X,Y-4,1,5,"#3e6931");rect(X-1,Y-3,3,2,ripe?"#ffd45d":"#a9c64a");rect(X+1,Y-4,1,1,"#f8e99e");
          if(ripe){rect(X,Y-7,1,5,"#f9d868");rect(X-1,Y-6,3,2,"#efac3d")}
        }
      }
    }
    const riverX=sp.valley_seed%2?101:26;

    for(let i=0;i<108;i++){
      const y=(i*47+t*2.5)%400+36*16,x=riverX*16+sin(i*3.2)*16;
      if(sin(i+t*2)<-.3||sp.tiles[floor(x/16)+","+floor(y/16)]!=="water")continue;
      rect(x,y-ELEV_LIFT_PX/3,2+sin(i+t*2)*2,1,"#c4fde9bd");
    }
  }
  for(const b of sp.buildings){
    const key=b.interior_space_id.slice(sp.space_id.length+1);
    const x=(b.x+b.w/2)*16, y=ty(sp,b.x,b.y);
    if(isCamp(b,sp,snap)&&!snap.opened?.has(b.interior_space_id))drawTent(b,sp);
    if(key==="mill"&&!snap.opened?.has(b.interior_space_id)){
      c.save();c.translate(x,y+8);c.rotate(t*.45);
      for(let i=0;i<4;i++){
        rect(-2,-32,4,32,"#643326");rect(-2,-32,9,20,"#593632");rect(0,-31,6,19,"#fff3b7");
        for(let j=0;j<4;j++)rect(0,-30+j*5,6,1,"#c68647");c.rotate(T/4);
      }
      oval(0,0,4,4,"#643326");oval(0,0,2,2,"#eca458");c.restore();
    }
    if((["bakery","kitchen","home"].includes(key)||key.startsWith("hut"))&&!isCamp(b,sp,snap)&&!snap.opened?.has(b.interior_space_id))
      steam(x+.28*b.w*16,y,t*.54);
  }
  c.restore();
}
function target(snap,info){
  const {camp:a,chores}=info.village, d=info.development;
  let point,progress;
  if(d.manual_step){
    point=d.target;
    if(d.manual_step.duration)progress=d.manual_step.spent/d.manual_step.duration;
  }
  else if(a.task?.key){
    const [node,minutes]=chores[a.task.key], [x,y]=a.points[node];
    point={x,y,space_id:info.realm_id};
    progress=Math.min(1,a.task.spent/minutes);
  }else if(d.manual && d.target && (d.mayor||d.tasks[d.player])) point=d.target;
  else point=TownLabor.goal();
  if(!point)return;
  const playerInside=state.uiMode==="roam" && state.windowSpaceId!==info.realm_id;
  if(playerInside && state.windowSpaceId!==point.space_id){
    const exit=snap.entities.find(e=>e._floor===state.windowSpaceId&&e.traits?.portal?.target_space_id===info.realm_id);
    if(exit)return {x:exit.x,y:exit.y};
  }
  const pos=TownRooms.goal(snap,point);
  if(pos)return {x:pos.x,y:pos.y,progress};
  const lot=snap.space.buildings.find(b=>b.interior_space_id===point.space_id);
  if(lot)return {x:lot.door_x,y:lot.door_y};
}
function pointer(sp,point,t){
  if(!point)return;
  const {x,y,progress}=point,X=tx(x),Y=ty(sp,x,y)-38+rnd(sin(t*4)*2);
  if(progress!==undefined){
    rect(X-15,Y-10,30,6,"#4a2b25");rect(X-14,Y-9,28,4,"#826044");
    rect(X-14,Y-9,28*progress,4,"#f1a540");rect(X-14,Y-9,28*progress,2,"#ffe596");
  }
  for(let j=0;j<7;j++)rect(X-6+j,Y-1+j,13-j*2,2,"#4b2824");
  for(let j=0;j<5;j++)rect(X-4+j,Y+j,9-2*j,1,j<2?"#fff795":"#fbb837");
}
function tools(job,x,y,t,working,flip){
  const u=working?sin(t*8):0;
  const edge="#4f3028",wood="#d6883a",iron="#a1c9c5";
  c.save();c.translate(rnd(x),rnd(y));if(flip)c.scale(-1,1);
  const handle=(a,b,h,k)=>{
    stroke(a,b,h,k,edge,3);stroke(a+1,b+1,h+1,k+1,wood);
  };
  if(job==="mill"){
    const a=11+3*u;
    rect(a-7,-10,15,5,edge);rect(a-6,-9,13,3,"#cb813b");
    oval(a,-10,7,3,edge);oval(a,-10,6,2,"#f0b461");oval(a,-10,5,1,"#fff0bc");
    if(working)for(let i=0;i<6;i++)rect(a-4+i*2,-5+(t*19+i*3)%6,1,1,"#fff4d4");
  }else if(job==="bakery"){
    oval(12,-5,8,3,edge);oval(12,-6,7,2,"#f6ce89");oval(11,-7,5,1,"#ffefc5");
    const b=-10+2*u;
    rect(3,b,19,3,edge);rect(4,b+1,17,1,wood);
    rect(6,b-2,13,6,edge);rect(7,b-1,11,4,"#ba6831");rect(7,b-1,11,1,"#ffbc66");
  }else if(job==="sawmill"){
    rect(7,-7,14,6,edge);rect(8,-6,12,4,"#b56631");rect(8,-6,12,1,"#f1b65a");
    const a=9+3*u;
    rect(a,-12,14,5,edge);rect(a+1,-11,12,3,iron);rect(a+1,-11,12,1,"#e9f4dd");
    for(let i=1;i<14;i+=2)rect(a+i,-8,1,2,"#dfebcf");
    rect(a-4,-14,6,7,edge);rect(a-3,-13,4,5,wood);rect(a-2,-12,2,3,edge);
  }else if(job==="soup"||job==="kitchen"){
    const a=10+u*3,b=-5+u;
    handle(6,-14,a,b);
    oval(a+1,b,4,2,edge);oval(a+1,b-1,3,1,iron);rect(a,b-2,2,1,"#fff0b8");
    if(working)steam(14,-9,t);
  }else if(job==="draw"||job==="water"){
    c.save();c.translate(11,-9+u*2);if(job==="water"&&working)c.rotate(.43+u*.12);
    oval(-3,-1,5,4,edge);oval(-3,-1,3,3,iron);
    if(job==="water"){
      stroke(2,0,8,-4,edge,3);stroke(3,1,9,-3,iron);rect(8,-5,3,4,edge);
    }
    rect(-5,-3,10,9,edge);rect(-4,-2,8,7,"#457886");rect(-3,-1,2,5,"#90dcd9");
    rect(-4,-2,8,1,"#e4f2dd");rect(-4,3,8,1,"#a8cec2");c.restore();
    if(working){
      for(let i=0;i<6;i++)rect(job==="water"?19+i%4:12+i%2,-8+(t*20+i*6)%11,1,2,i%2?"#faffec":"#78d9ff");
    }
  }else if(job==="sow"||job==="replant"){
    oval(8,-7,5,5,edge);oval(8,-7,4,4,"#bb7345");
    rect(5,-11,7,2,"#704027");rect(6,-11,5,1,"#ffe197");
    if(working)for(let i=0;i<6;i++){
      const q=(t*2.35+i*.17)%1;
      const a=10+q*(10+i),b=-9-7*sin(q*3.14)+9*q;
      rect(a,b,2,2,edge);rect(a,b,1,1,job==="replant"?"#95db55":"#ffe177");
    }
  }else if(["till","farm","wood","stone","harvest","build","furniture"].includes(job)){
    const a=11+u*3,b=-12+u*6;
    handle(6,-7,a,b);
    if(job==="harvest"){
      for(let j=0;j<8;j++)rect(a+j,b+3*sin(j*.64),2,2,iron);
    }else if(job==="wood"){
      rect(a-1,b-3,6,6,edge);rect(a+1,b-2,4,4,iron);rect(a+4,b-3,2,6,"#e4e9d0");
    }else if(job==="stone"){
      for(let j=-7;j<=7;j++){
        const h=b-3+rnd(j*j*.09);
        rect(a+j,h,2,4,edge);rect(a+j,h+1,1,2,iron);rect(a+j,h+1,1,1,"#ebf6dc");
      }
    }else{
      rect(a-3,b-2,9,5,edge);rect(a-2,b-1,7,3,iron);rect(a-2,b-1,7,1,"#fdf2cc");
      if(job==="till"||job==="farm"){rect(a+3,b,3,7,edge);rect(a+4,b,2,6,iron);}
    }
    if(working&&u>.24){
      const soil=job==="till"||job==="farm";
      for(let i=0;i<5;i++)rect(14+sin(i*21)*8,-3-(t*22+i*14)%9,2,2,soil?"#a96731":i%2?"#fff6b0":job==="stone"?"#a4afbd":"#d99033");
    }
  }else if(working)sprite("hammer",11,-8+3*u,.63);
  c.restore();
}
function finish(ctx,snap,now,drawList) {
  if(!snap.tycoon?.village||!ready())return;
  const info=window.CafeUI?.current()||snap.tycoon, sp=snap.space;
  if(!info.village||sp.space_id!==info.realm_id)return;
  const min=info.clock.minute%1440, t=motion.matches?1:now/1000;
  const fade=clamp(min>720?(min-1010)/110:(405-min)/100,0,1);
  const cols=sp.width*16,rows=sp.height*16;
  c=ctx;c.save();c.scale(3,3);
  const p=info.village.camp?.points;
  const season=info.outings?.season;
  if(p&&season!=="夏"){
    for(let k=0;k<50;k++){
      const x=(k*37+t*6+sin(t*.87+k)*6)%720-360+tx(p.mayor[0]);
      const y=(k*67+t*7+sin(t+k)*3)%422+532;
      if(snap.roomLayers?.some(({b})=>x>=b.x*16&&x<(b.x+b.w)*16&&y>=b.y*16&&y<(b.y+b.h)*16))continue;
      const fall=season==="秋",snow=season==="冬";
      rect(x,y,k%3?2:1,1,snow?"#fff":fall?(k%3?"#ffbe52":"#dc6736"):k%3?"#ffdad0":"#ffc0b6");
      if(k%3===1)rect(x,y+1,1,1,snow?"#dbedff":fall?"#e26532":"#ff9fa5");
    }
  }
  if(fade>0){
    c.globalAlpha=fade;
    rect(0,0,cols,rows,"#412f5b32");
    for(const b of sp.buildings){
      if(snap.opened?.has(b.interior_space_id))continue;
      const x=tx(b.door_x),y=ty(sp,b.door_x,b.door_y)-9;
      glow(x,y,32,"#ffa14788");glow(x,y,14,"#ffda7c80");
    }
    if(p){
      const [x,y]=p.fire;
      glow(tx(x),ty(sp,x,y)-8,49,"#ffab499e");
      const [cx,cy]=p.cart;
      glow(tx(cx),ty(sp,cx,cy)-9,32,"#ffbd538a");
      for(let i=0;i<25;i++){
        const u=tx(p.mayor[0])-234+i*19+3*cos(i+t),w=ty(sp,x,y)+sin(i*1.46+t*.2)*122;
        glow(u,w,5,"#f2fc7b83");rect(u,w,1,1,"#feffae");
      }
    }
  }
  c.globalAlpha=1;
  if(state.uiMode==="roam" && snap.opened?.size){
    const lot=snap.roomLayers.find(l=>l.b.interior_space_id===state.windowSpaceId);
    if(lot){
      const {b,plan}=lot,x=b.x*16,y=ty(sp,b.x,b.y)-16,W=b.w*16,H=b.h*16;
      // A calm exterior makes the real room and the nearest item legible.
      const pad=plan.kind==="camp"?5:1;
      c.beginPath();c.rect(0,-128,cols,rows+128);c.rect(x-pad,y-pad,W+pad*2,H+pad*2);
      c.fillStyle="#24182d62";c.fill("evenodd");
      if(plan.kind==="camp"){
        const lamp=snap.entities.find(e=>e._floor===b.interior_space_id&&e._fixture?.design==="lamp");
        if(lamp?.traits?.switchable?.is_on)glow(tx(lamp.x),ty(sp,lamp.x,lamp.y)-9,38,"#ffbe526b");
      }
    }
  }
  const at=window.TownLife?.restPose();
  if(at){
    const body=snap.actors.find(a=>a.is_player);
    const place=snap.entities.find(e=>e.entity_id===at.target_id)||at;
    if(body&&place.footprint){
      const [w,h]=place.footprint, cx=(place.x+w*.5)*16, cy=ty(sp,place.x,place.y)+(h-1)*16;
      const bed=at.use==="sleep",phase=motion.matches?0:rnd(sin(t*4));
      c.save();c.translate(cx,cy-h*8);
      if(bed)c.rotate((place._fixture?.turns||0)*T/4);
      if(body.appearance?.custom_frames?.down?.length){
        const img=pdSprite(body.appearance,"down",0,"",bed?"lying":"sit");
        const k=Math.min(26/img.width,27/img.height);
        c.drawImage(img,rnd(-img.width*k/2),rnd(-img.height*k/2),rnd(img.width*k),rnd(img.height*k));
      }else if(bed){
        // Sleeping head on the pillow, blanket tucked up to the chin.
        c.save();c.beginPath();c.rect(-12,-15,24,17+phase);c.clip();
        const pal={o:"#39252c",h:"#263746",l:"#466374",r:"#385567",s:"#ffcd89",p:"#f68e64",a:"#b7543e"};
        pix(hero.slice(0,14),pal,-9,-13+phase,1);
        for(const i of [-4,2]){rect(i,-4+phase,1,2,pal.s);rect(i-1,-3+phase,3,1,pal.o);}
        c.restore();
        rect(-12,1+phase,24,4,"#9e593b");rect(-12,2+phase,24,2,"#ffdda6");
      }else{
        person(0,3,-1,0,"down",true);
        for(const i of [-5,1]){rect(i,1,5,5,outline);rect(i+1,1,3,4,"#87422b");}
      }
      c.restore();
      if(bed)for(let j=0;j<2;j++){
        const lx=cx+9+j*4,ly=cy-25-j*7+phase;
        rect(lx-1,ly-1,7,7,"#5430409c");rect(lx,ly,5,1,"#fff7c8");rect(lx,ly+4,5,1,"#fff7c8");
        stroke(lx+4,ly,lx,ly+4,"#fff7c8");
      }
    }
  }
  const chore=info.village.camp?.task;
  for(const row of drawList){
    const actor=row.act;
    if(!actor||actor.actor_status!=="active"||snap.opened?.size&&state.uiMode==="roam"&&!actor._local)continue;
    const aid=actor.actor_id, task=info.development.tasks[aid]||{};
    const pulse=actor.is_player&&TownLabor.pulse();
    const hit=pulse&&performance.now()-pulse.start<395;
    const key=chore?.actor===aid?chore.key:"",job=hit?(pulse.job==="fill"?"draw":pulse.job):key||task.verb||task.job;
    const gx=row.st?.cx??actor.x,gy=row.st?.cy??actor.y;
    const x=tx(gx),y=(gy+1)*16-rnd(sampleSmoothElev(sp,gx,gy)*ELEV_LIFT_PX/3);
    if(actor.is_player&&info.outdoors){
      const o=info.outdoors;
      if(o.heavy.item)sprite(o.heavy.item==="stone"?"rock":"lumber",x,y-22,1.18);
      else if(o.cart&&o.weight&& !actor._local){
        const u=x+(actor.facing==="left"?17:-17);cart(u,y-2,o.pack.stone>0);
        if(o.pack.wood)sprite("lumber",u,y-10,.78);
      }
    }
    if(!job)continue;
    if(hit){
      const tick=motion.matches?0:(performance.now()-pulse.start)/1000;
      tools(job,x,y,tick,true,pulse.x<gx);
      continue;
    }
    const activity=actor.is_player?info.development.activity:info.residents[aid]?.activity;
    const to=key&&p[info.village.chores[key][0]];
    const close=to&&!actor._local&&Math.max(Math.abs(to[0]-gx),Math.abs(to[1]-gy))<=1.3;
    const working=key?close:!row.st?.moving && activity && !activity.includes("·") &&
        (task.spent>0||task.last_work>=info.clock.minute-1||job==="build"&&activity.includes("施工"));
    if(task.item&&(!working||task.phase==="return"||task.phase==="carry")){
      const id=task.item==="grain"?"wheat":task.item==="wood"?"lumber":task.item==="stone"?"rock":"boxes";
      if(id==="wheat")wheat(x-7,y-44);else sprite(id,x,y-27,.65);
    }else if(working||key)tools(job,x,y,t,working&&info.clock.speed&&!info.clock.reading,
      to?to[0]<gx:actor.facing==="left");
    const recipe=info.development.recipes[job];
    if(task.phase==="make"||task.phase==="cook"){
      const duration=recipe?.[4]||15,progress=clamp(task.spent/duration,0,1);
      if(working){
        if(["kitchen","bakery"].includes(job))steam(x+10,y-25,t);
        else for(let i=0;i<8;i++)rect(x+sin(i+t*7)*9,y-7-(t*21+i*4)%13,2,1,job==="mill"?"#fff6ca":"#edac5d");
        if(!actor.is_player||!info.development.manual_step){
          rect(x-13,y-38,26,5,"#462932");rect(x-12,y-37,24,3,"#735443");rect(x-12,y-37,24*progress,3,"#ffda63");
        }
      }
    }
  }
  if(!window.ValleyPlan?.active())pointer(sp,target(snap,info),t);
  c.restore();
}
return {icon,paper,halo,postcard,ground,street,roof,tree,character,scene,finish,target,ready,props,prop};
})();
