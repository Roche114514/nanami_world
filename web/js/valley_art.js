/* Original valley pixel art. Sprites use a 16 px world grid at either render scale. */
window.ValleyArt = (() => {
  const cache = new Map();
  function sprite(id, w, h, draw) {
    if (!cache.has(id)) {
      const canvas = document.createElement("canvas");
      canvas.width = w;
      canvas.height = h;
      const g = canvas.getContext("2d");
      const box = (ink,x,y,a=1,b=1) => {
        g.fillStyle = ink;
        g.fillRect(Math.round(x),Math.round(y),a,b);
      };
      const oval = (ink,x,y,rx,ry) => {
        for (let j=-ry; j<=ry; j++) {
          const span = Math.floor(rx*Math.sqrt(1-j*j/((ry+.2)**2)));
          box(ink,x-span,y+j,span*2+1);
        }
      };
      if (!window.PixelAtlas?.drawSprite(g, "valley", id, 0, 0, w, h)) draw(box, oval, g);
      cache.set(id,canvas);
    }
    return cache.get(id);
  }
  const greens = [
    ["#193d39","#205446","#30705a","#54894c","#7eb452","#a9ce69"],
    ["#213f35","#265440","#427448","#739d41","#9cbc50","#d4df78"],
    ["#493346","#893f57","#bd5f72","#ed8792","#ffb2a6","#ffe1c2"],
    ["#193b37","#235143","#2c6855","#3f8764","#68a75c","#9dcb6a"]
  ];
  function tree(kind) {
    return sprite(["oak","lime","blossom","fir"][kind],32,40,(r,o) => {
      const c = greens[kind];
      o("#173a354d",16,36,13,3);
      r("#412e30",13,25,6,12); r("#714334",14,25,4,11); r("#a36d48",14,29,1,6);
      r("#412e30",11,36,10); r("#694732",12,35,8);
      if (kind === 3) {
        for (let tier=0;tier<4;tier++) {
          const y=31-tier*6, w=13-2*tier;
          for (let j=0;j<=10;j++) {
            const v=Math.floor(w*(1-j/11));
            r(c[0],16-v,y-j,2*v+1);
            if (j>0) r(c[1],17-v,y-j,Math.max(1,2*v-1));
            if (j>2) r(c[2],17-v,y-j,v+2);
            if (j>3) r(c[3],17-v,y-j,v);
            if (j>6) r(c[4],17-v,y-j,2);
          }
          for(let j=-w+2;j<w-1;j+=4) r(c[0],16+j,y,2,2);
        }
        return;
      }
      const tufts=[[8,24,7],[21,25,8],[15,26,6],[7,17,7],[24,18,7],
        [16,19,8],[11,11,7],[21,11,6],[16,7,6]];
      for(const [x,y,w] of tufts) o(c[0],x,y,w,6);
      for(const [x,y,w] of tufts) {
        o(c[1],x,y,w-1,5); o(c[2],x-1,y-1,w-2,4);
        o(c[3],x-1,y-2,w-2,3); o(c[4],x-2,y-3,3,2);
        r(c[3],x+1,y+1,3,2); r(c[2],x-3,y+1,2,2);
        r(c[5],x-3,y-4,3); r(c[4],x+2,y-3,2); r(c[4],x-4,y,2);
        r(c[1],x+3,y+2,2); r(c[5],x-1,y-2);
      }
    });
  }

  function wildflowers(type) {
    return sprite("flowers_"+type,16,16,r=>{
      const petals=["#ffce7d","#fff2cb","#ffaaa4","#cfc4ff"][type];
      for(const [x,y] of [[3,9],[10,6],[12,13]]) {
        r("#3b734a",x,y,1,4); r("#3b734a",x-1,y+2,3);
        r("#a6c755",x+1,y+1); r("#749b46",x-2,y+1);
        r(petals,x-1,y,3); r(petals,x,y-1,1,3); r("#f39748",x,y);
      }
    });
  }

  function stone(type) {
    return sprite(type?"moss":"rock",16,16,(r,o)=>{
      o("#3657498c",8,12,7,2);
      o("#475655",7,9,6,4); o("#78867a",7,8,5,4);
      o("#b1b093",6,7,4,2); r("#dfcb9e",4,6,4);
      r("#525f58",9,9,2,3); r("#66765c",8,10,2);
      if (type) { r("#4b7743",3,5,5,2); r("#99b24d",4,5,3); }
      r("#394d45",11,11,4,3); r("#9da289",11,11,3,2);
    });
  }

  function bridge() {
    return sprite("bridge",16,32,r=>{
      r("#4a3531",0,0,16,32);
      for(let x=0;x<16;x+=4) {
        r("#aa6840",x,2,3,28); r("#e3ad6b",x,3,1,26);
        r("#804e37",x+1,9+x,1,5); r("#724a36",x+1,4); r("#724a36",x+1,27);
      }
      for(const y of [1,26]) {
        r("#56392f",0,y,16,4);r("#c48552",0,y,16,2);r("#f2bb72",0,y,16);
        r("#4a3531",5,y-1,6,6); r("#a56944",6,y,4,4);r("#ffcf89",6,y,4,2);
      }
    });
  }

  function crest(role) {
    return sprite(role+"_sign",20,16,(r,o)=>{
      r("#392433",1,1,18,15); r("#392433",0,2,20,12);
      r("#ffd478",1,2,18,12); r("#48303a",2,3,16,10);
      if (role==="cafe") {
        r("#ffdfb1",5,7,9,4);r("#ffd697",6,11,7);r("#ffdfb1",14,7,2,3);
        r("#8f4939",14,8);r("#ffb76a",7,4,1,2);r("#ffb76a",10,4,1,2);
      } else if (role==="arcade") {
        r("#8cf4df",5,6,10,4);r("#8cf4df",4,8,3,3);r("#8cf4df",13,8,3,3);
        r("#423051",6,8,3);r("#423051",7,7,1,3);r("#ed5887",12,8,2);
      } else {
        for(let i=0;i<5;i++) r("#efac67",9-i,4+i,2+i*2);
        r("#fff3cd",6,8,8,4);r("#51847d",9,9,2,3);
      }
    });
  }

  // The elevation-facing front wall and the actual map entrance are distinct on rotated shops.
  function house(role,w,h,side,night) {
    const id=w===80 && h===64 && side==="south" ? role+(night?"_night":"_day") : [role,w,h,side,night].join("-");
    return sprite(id,w,h,(r,o,g)=>{
      const line="#432c32", home=role==="home", arcade=role==="arcade";
      const c = home ? ["#244349","#30605e","#438174","#6ea482","#aed69c"] :
        arcade ? ["#332e52","#454571","#6067a5","#8c86be","#afabd1"] :
        ["#6e3832","#974933","#be5e41","#de8053","#ffc170"];
      const wall = arcade ? "#a4a7c4" : "#f7d8a5", timber = arcade ? "#454363" : "#874a36";
      const eave = h-25;
      r(line,0,2,w,h-2);r(timber,2,4,w-4,h-6);r(wall,4,eave,w-8,21);
      for(let y=eave;y<h-4;y+=4) r(arcade?"#8985a4":"#edb982",4,y,w-8);
      for(let x=4;x<w-5;x+=16) {r(timber,x,eave,2,22);r(line,x,eave,1,22);}
      r(line,0,h-4,w,4);r("#927a68",2,h-3,w-4,2);
      for(let x=3;x<w-5;x+=6) r("#c7ab85",x,h-3,4);
      // Rounded, staggered courses of ceramic tiles.
      r(c[0],0,1,w,eave+3);
      for(let y=3;y<eave-1;y+=5) {
        r(c[1],1,y,w-2,4);
        for(let x=1+(y%2)*3;x<w-5;x+=6) {
          r(c[2],x,y,5,4);r(c[3],x+1,y,3,3);
          r(c[4],x+1,y,2); r(c[0],x+1,y+4,4);
          if ((x*3+y)%7===1) r(c[1],x+1,y+1,3);
        }
      }
      r(line,1,0,w-2);r(c[4],2,1,w-4);r(c[3],2,2,w-4);
      r(line,0,eave-2,w,4);r(c[3],1,eave-2,w-2);r(c[1],1,eave-1,w-2);
      // Chimney, attic window, window boxes.
      r(line,w-17,1,9,14);r("#bd7450",w-16,2,7,12);
      for(let j=4;j<14;j+=3) r("#e79b64",w-15,j,5);
      r(line,w-18,0,11,4);r("#edb988",w-17,1,9,2);
      const windowAt=(x,y)=>{
        r(line,x,y,12,13);r(timber,x+1,y+1,10,11);
        r(night?"#ffc46c":"#60858a",x+2,y+2,8,9);
        r(night?"#fff1ab":"#acd3cb",x+2,y+2,7,4);
        r(line,x+5,y+1,1,10);r(line,x+2,y+6,8);
        r("#ffe8be",x+3,y+3,1,2);r("#ffe8be",x+7,y+7,1,2);
        r(line,x-1,y+12,14,2);r("#be7350",x,y+12,12);
      };
      for (const x of [10,w-22]) {
        windowAt(x,eave+6);
        r("#554237",x,eave+20,12,3);r("#b7734d",x+1,eave+20,10,2);
        for(let i=0;i<11;i+=2){r("#578741",x+i,eave+18,2,2);r(i%4?"#ff93a0":"#fff79e",x+i,eave+17+i%3);}
      }
      if (home) {
        for(const x of [15,w-30]) {
          r(line,x,14,15,13);r(wall,x+1,15,13,11);
          windowAt(x+2,14);
          for(let i=0;i<10;i++){r(line,x+7-i,5+i,2*i+1);if(i>1)r(c[3],x+8-i,5+i,2*i-1);}
        }
      }
      const mid = w/2;
      if(side!=="south") windowAt(mid-6,h-18);
      else {
        r(line,mid-7,h-19,14,19); r("#eabd84",mid-6,h-18,12,17);
        r(line,mid-5,h-17,10,17); r(timber,mid-4,h-16,8,16);
        r(night?"#ffc771":"#7aadb0",mid-3,h-15,6,6);
        r(line,mid-3,h-12,6);r(line,mid-1,h-15,1,6);r("#ffe187",mid+2,h-7,2,2);
      }
      if(!home) {
        for (let x=5;x<w-6;x+=5) {
          const color = (x/5)%2 ? (arcade?"#61dfd3":"#c7593c") : (arcade?"#75569d":"#fff2c8");
          r(line,x,eave+1,5,6);r(color,x,eave,5,5);r("#fff1c6",x,eave,5);
          r(color,x+1,eave+5,3);
        }
      }
      if (arcade) {
        // A raised marquee with paired neon tubes and chase bulbs.
        r("#35273e",mid-21,eave-21,42,22); r("#3a335d",mid-19,eave-20,38,20);
        r("#9befda",mid-19,eave-19,38);r("#ed72a2",mid-19,eave-3,38);
        for(const offset of [-19,10]){
          for(let i=0;i<3;i++){
            r(i===1?"#ed72a2":"#92e2dc",mid+offset,eave-15+i*4,9,2);
            r("#ffe698",mid+offset+(offset<0?-3:11),eave-15+i*4,2,2);
          }
        }
        r("#382743",3,4,w-6,5);r("#85e3db",4,4,w-8,1);
        for(let x=5;x<w-5;x+=4) r(x%8===1?"#e379a7":"#fef3a2",x,6,2,2);
      } else if (!home) {
        // Café dormer and little amber shop lights.
        r(line,mid-14,eave-17,28,15);r("#f6d7a3",mid-13,eave-16,26,14);
        for(let i=0;i<16;i++){
          r(line,mid-i-1,eave-32+i,2*i+2);
          if(i>1)r("#ffdeaa",mid-i+1,eave-32+i,2*i-2);
          if(i>4)r("#bc623c",mid-i+4,eave-32+i,2*i-8);
        }
        for(let i=0;i<3;i++) r("#5f3933",mid-4,eave-25+i*2,8);
        for(const x of [5,w-9]){
          r(line,x,eave+8,4,9); r("#f59943",x+1,eave+9,2,7); r("#ffeb97",x+1,eave+9,2,4);
        }
      }
      g.drawImage(crest(role),mid-10,eave-17);
      for (const x of [mid-13,mid+10]) {
        r(line,x,eave+8,4,7);r("#ffb947",x+1,eave+9,2,5);r("#fff1a2",x+1,eave+9,2,3);
      }
    });
  }

  const projects=["camp","hut","farm","warehouse","kitchen","market","studio","hall"];
  function premises(role,w,h,side,night) {
    const id=w===80&&h===64&&side==="south"?role+(night?"_night":"_day"):[role,w,h,side,night].join("-");
    return sprite(id,w,h,(r,o)=>{
      const ink="#3c2a2c",beam="#855139",sun="#f8cb80",mid=w/2;
      const crate=(x,y)=>{
        r(ink,x,y,11,10);r("#ae633c",x+1,y+1,9,8);
        for(let i=0;i<8;i++)r("#e89c56",x+1+i,y+8-i,2);
        r(sun,x+1,y+1,9);r("#d5834b",x+1,y+8,9);
      };
      const windowAt=(x,y)=>{
        r(ink,x,y,10,12);r(night?"#ffb45e":"#6ba1ac",x+1,y+1,8,10);
        r(night?"#fff18c":"#b1dfd4",x+1,y+1,7,4);
        r(beam,x+4,y+1,2,10);r(beam,x+1,y+5,8);r(ink,x-1,y+11,12,2);
      };
      o("#30362e65",mid,h-6,mid-1,5);
      if(role==="camp"){
        r("#659049",0,0,w,h);
        for(let i=0;i<98;i++)r(i%3===0?"#83ab55":"#568542",(i*37)%w,(i*i*3+i)%h,2);
        o("#b78c55",mid,h-8,mid-3,7);o("#daa86b",mid,h-8,mid-4,5);
        const floor=h-6;
        for(let i=0;i<42;i++){
          const b=Math.floor(i*.53),y=floor-42+i;
          r(ink,23-b,y,26+2*b);
          if(i>1){r("#966040",24-b,y,24+2*b);r("#bf6f40",26+b,y,20+b);
            r("#f6a54d",27+b,y,17);
            if(i%8===0)r("#d78642",26+b,y,19);
            r("#fbc367",44+b,y,2);
            if(i>20 && i<34){r(ink,30+b,y,11);if(i>21&&i<33)r(night?"#ffcc66":"#635145",31+b,y,9);}
            r(i%6?"#ffcd71":"#f7b564",24-b,y,b*2);
            if(i>13)r(ink,23-Math.floor((i-13)*.34),y,Math.floor((i-13)*.68)+1);
            r("#ffecac",23-b,y,2);r(ink,23+b,y,2);}
        }
        r(ink,20,floor-46,2,9);r(ink,25,floor-46,2,9);r("#b94837",30,floor-44,13,4);
        for(const x of [3,46,68]){r(ink,x,floor-5,3,7);r(sun,x,floor-5,2);}
        crate(w-23,h-14);crate(w-13,h-17);crate(w-18,h-23);
        r(beam,w-11,h-38,2,21);r(ink,w-16,h-37,7,10);r("#f7aa41",w-15,h-35,5,6);r("#fff7a5",w-14,h-34,3,4);
        return;
      }
      const farm=role==="farm",store=role==="warehouse",food=role==="kitchen",market=role==="market";
      const palette={farm:["#67342c","#af4b35","#dd7543","#ffb855"],
        warehouse:["#293b47","#466474","#70919b","#a2c1ba"],
        kitchen:["#61402d","#b57836","#dc9944","#ffdc87"],
        market:["#293e4c","#2a717c","#429f98","#8fd1ae"],
        hall:["#471e42","#833e67","#b15579","#ef97a3"],
        studio:["#203b55","#355f7d","#508eae","#8fd4ca"],
        hut:["#52362c","#8b5035","#ae6841","#dd985c"]}[role];
      const [edge,shade,tile,glint]=palette;
      const base=h-(farm?17:3),eave=base-22;
      r(ink,3,eave,w-6,base-eave+2);r(beam,5,eave,w-10,22);
      for(let y=eave+1;y<base;y+=4)r(farm?"#b55439":store?"#ac8560":role==="hut"?"#d78952":"#f4ce91",6,y,w-12,3);
      for(const x of [6,mid-12,mid+10,w-8])r(ink,x,eave,2,22);
      for(const x of [10,w-20])windowAt(x,base-16);
      if(side==="south"){
        const dw=store||farm?10:6;
        r(ink,mid-dw-1,base-18,dw*2+2,20);r("#754436",mid-dw,base-17,dw*2,18);
        for(let x=mid-dw;x<mid+dw;x+=4)r("#ab7148",x,base-16,2,16);
        if(store||farm){
          for(let j=0;j<16;j++){r(sun,mid-9+j,base-16+j,2);r(sun,mid+7-j,base-16+j,2);}
          r(ink,mid-1,base-17,2,18);
        }else r(sun,mid+3,base-8,2,2);
      } else windowAt(mid-5,base-16);
      for(let y=5;y<=eave+1;y++){
        const b=Math.floor((eave+1-y)*.27);
        r(edge,b,y,w-2*b);r(y%5===0?shade:tile,b+2,y,w-2*b-4);
        if(y%5===1)r(glint,b+2,y,w-2*b-4);
        if(y%5>1)for(let x=b+4;x<w-b-4;x+=8)r(shade,x,y);
      }
      r(ink,0,eave,w,3);r(glint,1,eave,w-2);
      if(role==="hut"||food){
        r(ink,w-19,0,10,16);r("#a55242",w-18,1,8,14);r(ink,w-20,0,12,4);
        for(let i=1;i<14;i+=4)r("#ffa969",w-18,i,7);
      }
      if(food||market){
        for(let x=4;x<w-5;x+=6){
          const color=x%12===4?(food?"#c34b32":"#256074"):"#fff0bc";
          r(ink,x,eave,6,7);r(color,x,eave,6,5);r(color,x+1,eave+5,4);
        }
        if(market){r(ink,mid,0,2,13);r("#df5843",mid+2,0,12,6);r("#fec669",mid+2,2,10,2);crate(2,h-12);crate(w-12,h-12);}
      }
      r(ink,mid-12,eave-17,24,16);r("#6f4534",mid-11,eave-16,22,14);
      r(glint,mid-10,eave-15,20);r(glint,mid-10,eave-4,20);
      if(food){
        o("#fff4c8",mid,eave-9,7,3);r("#e87e49",mid-6,eave-8,12,2);
        for(let x=-4;x<=4;x+=4)r(sun,mid+x,eave-13,1,3);
      }else if(farm){
        for(let j=0;j<4;j++){r("#ffe981",mid-4,eave-13+j*2,3,2);r(sun,mid+1,eave-12+j*2,3,2);}
        r(sun,mid,eave-12,1,8);
      }else if(store){crate(mid-6,eave-14);crate(1,h-12);crate(w-12,h-12);crate(3,h-21);}
      else if(market){o("#f5a947",mid,eave-9,5,5);o("#fff3a2",mid,eave-9,3,3);r(beam,mid-1,eave-10,3,3);}
      else if(role==="hall"||role==="studio"){
        r(ink,mid-9,eave-17,19,15);r("#f8ce73",mid-8,eave-16,17,13);r(edge,mid-7,eave-15,15,11);
        if(role==="studio"){r("#99e9e6",mid-5,eave-13,10,7);r(edge,mid-3,eave-12,6,5);r("#ff6b68",mid-1,eave-11,2,3);}
        else {r("#ffe4a1",mid-3,eave-13,7,2);for(const x of [mid-3,mid+3]){r("#ffe4a1",x,eave-13,1,7);o("#ffe4a1",x-1,eave-7,2,1);}}
      }
      else windowAt(mid-5,eave-15);
      if(farm){
        for(const x of [1,mid+7]){
          r("#693f31",x,h-15,mid-8,14);
          for(let j=0;j<3;j++)for(let i=2;i<mid-9;i+=4){
            const a=x+i,b=h-17+j*5+(i%3);
            r("#70823a",a,b,1,5);r("#efa536",a-1,b,3,3);r("#fff198",a-1,b,2);
          }
        }
      }
    });
  }

  function resource(key) {
    return sprite("site_"+key,24,24,(r,o)=>{
      const ink="#452d2a", wood="#a96139",hi="#f0ba6b";
      o("#2c251853",12,21,11,2);
      if(key==="wood"){
        for(const [x,y] of [[10,16],[16,18],[13,12]]){
          r(ink,x-9,y-4,10,8);r(wood,x-8,y-3,9,5);r(hi,x-8,y-3,9);
          o(ink,x,y,4,4);o(hi,x,y,3,3);o(wood,x,y,1,1);
        }
      }else if(key==="stone"){
        for(const [x,y] of [[8,13],[15,15],[7,17]]){
          o("#414155",x,y,6,5);o("#818799",x,y-1,5,4);
          r("#cbced0",x-3,y-4,6,2);r("#5a6174",x+1,y,4,3);
        }
      }else{
        for(const x of [2,11]){
          r(ink,x,9,10,11);r(wood,x+1,10,8,9);r(hi,x+1,11,8,2);r(hi,x+1,16,8);
          if(key==="trade"){o(ink,x+3,20,3,3);o(hi,x+3,20,1,1);}
        }
        if(key==="trade")for(let x=1;x<22;x+=4)r(x%8===1?"#c84835":"#fff4d6",x,4,4,5);
        else {r(ink,6,3,11,9);r(wood,7,4,9,7);r(hi,7,5,9);}
      }
    });
  }

  function scaffold(stage) {
    return sprite("scaffold_"+stage,80,64,(r,o)=>{
      const beam="#754935",ink="#492f28",edge="#ffc678";
      for(let i=0;i<80;i+=4) {r(edge,i,8,3);r(edge,i,62,3);}
      for(const x of [2,37,73]){r(ink,x,5,4,56);r("#bd773e",x+1,6,2,53);}
      for(const y of [11,31,53]){r(ink,1,y,78,4);r(edge,2,y,76,2);}
      for(let y=0;y<20;y++) for(const x of [4,40])r(beam,x+1+Math.floor(y*1.6),52-y,4,2);
      for(let i=0;i<stage*3;i++)r(i%2?beam:"#b57346",6,49-i*4,67,4);
      r(ink,30,30,19,14);r("#ffbe4d",31,31,17,12);r(ink,38,32,3,6);r(ink,38,40,3,2);
    });
  }
  function drawSite(ctx,item,sp,size) {
    const {x,y,key}=item,top=tileTopY(sp,x,y);
    if(key==="scaffold")ctx.drawImage(scaffold(Math.min(2,Math.floor(item.progress*3))),x*size,top,item.w*size,item.h*size);
    else ctx.drawImage(resource(key),(x-.25)*size,top-size*.5,size*1.5,size*1.5);
  }
  const decorSizes={linen:[32,32],bench:[32,32],coffee:[16,16],bar:[32,16],
    lunch:[32,16],dining:[32,16],sacks:[32,16],stock:[32,16],mat:[48,32],runner:[32,48]};
  function decor(id){
    const [w,h]=decorSizes[id];
    return sprite("room_"+id,w,h,(r,o)=>{
      const ink="#3a2425",wood="#905238",light="#eab76e",white="#fff2c9",green="#4a866f";
      if(id==="mat"||id==="runner"){
        const rug=id==="mat"?"#a34f3c":"#336156",accent=id==="mat"?"#e99b59":"#a9c588";
        for(let i=2;i<w-1;i+=2){r("#d5ad7e",i,0,1,2);r("#d5ad7e",i,h-2,1,2);}
        for(const [i,c] of [ink,rug,accent,rug,rug,accent,rug].entries())r(c,i,1+i,w-i*2,h-2-i*2);
        for(let i=0;i<5;i++){
          for(const y of [h/2-i,h/2+i]){
            r(accent,w/2-5+i,y,10-2*i,1);
            if(i<3)r(rug,w/2-3+i,y,6-2*i,1);
          }
        }
        for(const x of [8,w-10])for(const y of [9,h-11])r(accent,x,y,2,2);
        return;
      }
      if(id==="linen"){
        r(ink,1,2,30,29);r(wood,2,3,28,26);r(light,2,3,28);
        r(ink,3,6,26,21);r("#efd8a3",4,7,24,18);
        for(const x of [6,17]){r("#ba8c79",x,6,10,7);r(white,x,6,9,6);r("#eecfa3",x+1,11,8);}
        r("#b34b41",4,13,24,13);
        for(let x=5;x<28;x+=6)for(let y=14;y<26;y+=6){
          r("#d47650",x,y,4,4);r("#efb669",x+1,y+1,2,2);
        }
        r("#ffe4aa",4,13,24,3);r("#f6bb7a",4,24,24,2);
        for(const x of [1,28]){r(ink,x,23,3,8);r(light,x+1,24,1,5);}
        return;
      }
      if(id==="bench"){
        r(ink,2,10,28,20);r(wood,3,11,26,16);r(light,3,10,26);
        for(const x of [4,16]){
          r("#315045",x,12,12,14);r(green,x,12,11,9);r("#94b074",x,12,11,2);
          r("#79aa85",x,21,11,4);r("#c3cf85",x,21,11);
        }
        for(const x of [1,27]){
          r(ink,x,18,4,11);r(wood,x+1,19,2,8);r(light,x+1,19,2,2);
        }
        r("#b3503b",6,16,7,7);r("#eb945e",7,16,5,6);r(white,8,18,3,2);
        return;
      }
      if(id==="coffee"){
        r(ink,1,2,14,13);r("#813736",2,3,12,9);r("#d26946",2,3,12,3);
        r(light,2,3,11);r("#26242b",3,7,10,6);r("#c0b99f",7,6,2,3);
        r(white,6,10,4,3);r(white,10,10,1,2);r("#f3c96d",3,5,2);
        r("#9ec579",11,5,2);r("#c39f77",2,13,12);
        return;
      }
      r(ink,0,4,32,11);r(wood,1,6,30,8);r("#cc8249",1,10,30,3);
      r("#eaac60",1,4,30,4);r(white,1,4,30);r(ink,1,8,30);
      for(let i=4;i<31;i+=6)r(wood,i,10,1,4);
      if(id==="lunch"||id==="dining"){
        for(const x of id==="lunch"?[6,16,26]:[8,23]){
          o(ink,x,5,4,3);o(white,x,5,4,2);
          if(id==="lunch"){o("#d97531",x,4,3,1);r(green,x-1,3,2,1);r(white,x+1,1,1,2);}
          else {r("#bf5441",x+5,2,2,4);r(white,x+5,2,2);}
        }
      }else if(id==="bar"){
        r(ink,4,0,10,8);r("#647c6e",5,1,8,5);r("#acdb9d",6,2,5,2);r(white,6,6,6);
        r(white,20,3,5,4);r("#603830",20,3,5);r(white,25,4,2,2);r(light,18,7,11);
      }else if(id==="stock"){
        for(const x of [3,13,22]){r(ink,x,0,8,8);r("#ad6134",x+1,1,6,6);r(light,x+1,2,6);r(light,x+1,5,6);}
      }else{
        for(const x of [7,16,25]){o(ink,x,4,4,4);o("#ce9857",x,4,3,4);o("#ffdf80",x,2,3,1);r(wood,x-2,5,5);}
      }
    });
  }
  function inside(ctx,snap,size) {
    const sp=snap.space, town=snap.tycoon;
    if(!town?.development || sp.parent_space_id!==town.realm_id)return "";
    const k=sp.space_id.slice(town.realm_id.length+1);
    const rug=(type,x,y)=>{
      const img=decor(type);
      ctx.drawImage(img,x*size,y*size,img.width*size/16,img.height*size/16);
    };
    if(k==="home" && sp.width===15){
      for(const z of sp.zones)rug("mat",z.x+1,z.y+1.95);
      rug("runner",6.5,4);
    }else{
      rug("mat",sp.width/2-1.5,sp.height-3);
      if(k==="cafe" || k==="arcade" || k==="kitchen") {
        for(const x of [1,8])rug("mat",x,5.25);
      }
    }
    return k;
  }
  function furnishing(ctx,room,ent,x,y,w,h){
    if(!room || ent.z!==0) return false;
    const bp=ent.blueprint_id;
    const id=bp==="default_desk"?(room==="kitchen"?(ent.y===3?"lunch":"dining"):room==="farm"?"sacks":
      room==="warehouse"?"stock":"bar"):bp==="default_sofa"?"bench":bp==="default_bed"?"linen":
      bp==="default_coffee_maker"?"coffee":"";
    if(!id || (bp==="default_desk" && (room==="home"||room.startsWith("hut"))))return false;
    ctx.drawImage(decor(id),x,y,w,h);
    return true;
  }
  function thumbnail(canvas,key) {
    const img=(projects.includes(key)?premises:house)(key,80,64,"south",false);
    canvas.getContext("2d").drawImage(img,0,0);
  }

  function building(ctx, b, sp, light, size) {
    const id=b.interior_space_id?.slice(sp.space_id.length+1);
    const role=b.name==="拓荒营地"?"camp":id?.startsWith("hut")?"hut":projects.includes(id)?id:b.role;
    if(sp.valley_seed==null || !projects.concat("home","arcade","cafe").includes(role) || Math.min(b.w,b.h)<4)return false;
    if (window.TownArt && typeof state !== "undefined" && state.snap?.tycoon?.realm_id===sp.space_id) {
      TownArt.exterior(ctx,role,b,sp,light,size);
      return true;
    }
    const img = (projects.includes(role)?premises:house)(role, b.w*16, b.h*16, b.entrance_side||"south", ["night","dusk"].includes(light.period));
    ctx.drawImage(img,b.x*size,tileTopY(sp,b.x,b.y)*size/TILE,b.w*size,b.h*size);
    return true;
  }

  function plaza(type) {
    return sprite(type?"plaza"+type:"plaza",16,16,r=>{
      r("#827567",0,0,16,16);
      const colors=["#c0ab8e","#c5b597","#baa488","#cbb698"];
      for(let j=0;j<4;j++) for(let i=-1;i<3;i++){
        const x=8*i+j%2*4, y=4*j;
        r(colors[(i+4+j*3+type)%4],x,y,7,3);
        r("#deccad",x,y,6);
        r("#aa967e",x+6,y+1,1,2);
      }
    });
  }

  function medallion() {
    return sprite("sun",72,72,(r,o)=>{
      for(const [a,c] of [[35,"#725a49"],[34,"#e1c598"],[32,"#a9714f"],[30,"#f2dba9"],
                          [29,"#6c8b7b"],[26,"#405f58"],[25,"#9fb296"]]) o(c,36,36,a,a);
      for(let i=0;i<16;i++) {
        const t=i*Math.PI/8;
        o("#f6d999",36+28*Math.sin(t),36+28*Math.cos(t),1,1);
      }
      for(let i=0;i<8;i++){
        const t=i*Math.PI/4;
        for(let j=0;j<19;j++){
          const w=Math.max(1,Math.round(Math.sin(j/18*Math.PI)*5));
          const x=36+(j+5)*Math.cos(t),y=36+(j+5)*Math.sin(t);
          o("#926146",x,y,w,w);
          o(i%2?"#e7ad5d":"#fff1bd",x,y,w-1,w-1);
        }
      }
      o("#825749",36,36,9,9);o("#ffc877",36,36,8,8);o("#ffeea0",35,35,5,5);
    });
  }

  function landscape(ctx, sp, size, area = null, ground = null) {
    if (sp.valley_seed == null) return ground?.(ctx,sp,area);
    const tile=(x,y)=>sp.tiles[x+","+y];
    ctx.save();
    ctx.scale(size/16,size/16);
    let seed=(sp.valley_seed|0)||1;
    const rand=n=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0; return (seed>>>8)%n;};
    const box=(color,x,y,w=1,h=1)=>{ctx.fillStyle=color;ctx.fillRect(x,y,w,h);};
    const forest=[], bridges=[];
    const top = -spaceTopPad(sp)*16/TILE;
    const clearing=sp.buildings?.some(b=>b.name==="拓荒营地") && sp.buildings.length<4;
    const {x0,y0,x1,y1}=area||{x0:0,y0:0,x1:sp.width,y1:sp.height};
    for(let y=y0;y<y1;y++) for(let x=x0;x<x1;x++){
      // Local scenery must stay put when a house is built upstream. Preserve
      // the original sequence on maps that only support full repaints.
      if(area)seed=(sp.valley_seed^Math.imul(x+1,73856093)^Math.imul(y+1,19349663))>>>0;
      const a=x*16, b=tileTopY(sp,x,y)*16/TILE, t=tile(x,y);
      if(t==="wildwood"){
        box("#325947",a,b,16,16);
        const kind=rand(12);
        const blossom=kind===11 && y>6 && y<sp.height-6 && x>5 && x<sp.width-5;
        const img=tree(blossom?2:kind<5?3:kind<10?0:1);
        const left=Math.max(0,Math.min(sp.width*16-img.width,a-8+rand(7)-3));
        const crown=Math.max(top,Math.min(sp.height*16-img.height,b-22+rand(5)));
        forest.push([img,left,crown]);
      } else if(t==="flower_grass" || t==="grass"){
        for(let i=0;i<2;i++) {
          const u=a+rand(14),v=b+rand(14);
          box("#437843",u,v,3);box("#84ab55",u+1,v-1);
        }
        if (t==="flower_grass") ctx.drawImage(wildflowers(rand(4)),a,b);
        if (rand(90)===1) ctx.drawImage(stone(rand(2)),a,b,9,9);
      } else if(t==="stone_tile" && clearing){
        box("#dbae70",a,b,16,16);
        for(let i=0;i<12;i++)box(i%2?"#c59961":"#ebbd79",a+rand(15),b+rand(16),2);
      } else if(t==="stone_tile"){
        ctx.drawImage(plaza((x+y*7)%4),a,b);
      } else if(t==="wood_floor" && tile(x,y+1)==="wood_floor" && tile(x,y-1)!=="wood_floor"){
        bridges.push([bridge(),a,b]);
      } else if(t==="cobble" && !sp.stairs[x+","+y]){
        const trail=u=>["cobble","stone_tile","wood_floor"].includes(u);
        const l=trail(tile(x-1,y))?0:1, r=trail(tile(x+1,y))?0:1;
        box("#c79660",a,b,16,16);
        box("#e1b778",a+l,b+Number(!trail(tile(x,y-1))),16-l-r,15+Number(trail(tile(x,y-1))));
        for(let i=0;i<10;i++){
          const u=a+rand(15),v=b+rand(15);
          box(i%2?"#efca8c":"#d39f66",u,v,2,1);
          if(i===1) {box("#b5875b",u,v+1,3);box("#f1d29c",u,v,3);}
        }
        for (const [dx,dy] of [[0,-1],[0,1],[-1,0],[1,0]]) {
          const neighbour=tile(x+dx,y+dy);
          if(neighbour!=="grass" && neighbour!=="flower_grass") continue;
          for(let i=0;i<16;i+=2){
            const u=a+(dx===1?14:dx===-1?0:i),v=b+(dy===1?14:dy===-1?0:i);
            box("#9e9a53",u,v,2,2);
            if(rand(3)===0) box("#66974b",u-dx,v-dy,2,2);
            if(rand(4)===0) box("#bcc96a",u,v);
          }
        }
      } else if(t==="water" && tile(x+1,y)==="sand"){
        for(let i=0;i<4;i++) {
          box("#d2f1bf",a+12+rand(3),b+rand(16),2);
          box("#46704e",a+15+rand(3),b+rand(10),1,4);
        }
      }
    }
    let plazaCells=0;
    if(!clearing)for(let y=Math.ceil(sp.height/2)-3;y<sp.height/2+3;y++)
      for(let x=Math.ceil(sp.width/2)-3;x<sp.width/2+3;x++)
        if(tile(x,y)==="stone_tile")plazaCells++;
    if(plazaCells===36) ctx.drawImage(medallion(),sp.width*8-36,tileTopY(sp,sp.width/2,sp.height/2)*16/TILE-36);
    for(const [img,x,y] of bridges) ctx.drawImage(img,x,y);
    // A canopy extends well beyond its ground tile. Paint the seasonal
    // lawn first, also when only a narrow strip of the terrain is refreshed.
    ctx.restore();
    ground?.(ctx,sp,area);
    ctx.save();
    ctx.scale(size/16,size/16);
    for(const [img,x,y] of forest) ctx.drawImage(img,x,y);
    ctx.restore();
  }

  function surround(canvas,space) {
    const valley=space?.valley_seed!=null;
    const wrap=canvas.parentElement;
    if(wrap.classList.contains("valley-view")===valley) return;
    wrap.classList.toggle("valley-view",valley);
    if(!valley) return;
    const bg=sprite("fringe",512,384,(r,o,g)=>{
      r("#234739",0,0,512,384);
      // Continue the forest past the playable mesh, with scattered birches and shaded hollows.
      let rand=871;
      const pick=n=>{rand=(Math.imul(rand,1664525)+1013904223)>>>0;return (rand>>>8)%n;};
      for(let j=0;j<27;j++)for(let i=-1;i<33;i++) {
        const slope=Math.cos(i*.46)+Math.sin(j*.38+i*.27);
        const t=pick(12);
        const kind=t<4+3*slope?3:t===11?1:0;
        g.globalAlpha=.68+pick(32)/100;
        g.drawImage(tree(kind),i*16+pick(11)-8,j*15+pick(7)-25);
        g.globalAlpha=1;
      }
      r("#132b3270",0,0,512,384);
    });
    wrap.style.setProperty("--valley-fringe","url("+bg.toDataURL()+")");
  }
  // Also available to the offline pixel-sheet exporter, without game state.
  function catalogue() {
    const assets={};
    for(const [i,id] of ["oak","lime","blossom","fir"].entries()) assets[id]=tree(i);
    for(let i=0;i<4;i++) assets["flowers_"+i]=wildflowers(i);
    Object.assign(assets,{rock:stone(0),moss:stone(1),bridge:bridge(),plaza:plaza(0),sun:medallion()});
    for(const role of ["home","cafe","arcade"]){
      assets[role+"_sign"]=crest(role);
      for(const night of [false,true]) assets[role+(night?"_night":"_day")]=house(role,80,64,"south",night);
    }
    for(const role of projects) for(const night of [false,true])
      assets[role+(night?"_night":"_day")]=premises(role,80,64,"south",night);
    for(const key of ["wood","stone","trade","depot"]) assets["site_"+key]=resource(key);
    for(let stage=0;stage<3;stage++) assets["scaffold_"+stage]=scaffold(stage);
    for(const key of Object.keys(decorSizes))assets["room_"+key]=decor(key);
    return assets;
  }
  return {landscape,building,surround,catalogue,thumbnail,drawSite,inside,furnishing,sprite,decor,crest};
})();
