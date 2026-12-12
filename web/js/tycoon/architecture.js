/* One world tile is sixteen source pixels. Build the facade around the real
 * threshold, including on old, smaller lots. No door is painted on roof tiles. */
window.TownArt = (() => {
  const ink="#382431", beam="#714030", wood="#a35c38", gold="#f4b354", cream="#fff0bb";
  const paints={
    home:      ["#234250","#32615e","#478779","#76ab89","#afd5a3"],
    hut:       ["#542e31","#7e3e31","#ab6041","#d68550","#efae69"],
    camp:      ["#643e31","#985b32","#c88639","#e6aa50","#ffdc8b"],
    cafe:      ["#662f36","#904036","#bd563f","#e77e55","#ffbc75"],
    farm:      ["#652b2e","#933437","#b85036","#da6741","#f99b5d"],
    market:    ["#1c3a48","#235863","#35877f","#50aea2","#9bd9b3"],
    kitchen:   ["#713637","#a75c32","#d58a3b","#eeb947","#ffe492"],
    warehouse: ["#252939","#333e52","#476274","#668297","#a4b7b2"],
    arcade:    ["#2b254b","#413864","#5d5897","#8483c1","#b4aada"],
    studio:    ["#253447","#365570","#5282a2","#70bbb9","#bbdfcb"],
    hall:      ["#401d39","#6c3054","#a34568","#db7181","#ffbc93"],
    mill:      ["#283a40","#445655","#668278","#9bb6a5","#d4dcaf"],
    bakery:    ["#6d2d2c","#913a25","#c55e38","#ea8b51","#ffc271"],
    sawmill:   ["#263330","#3e5743","#50795b","#83ad71","#cbd880"],
    furniture: ["#573137","#73423e","#9e5740","#c77747","#ebb868"],
  };

  function lamp(r,x,y,on) {
    r(ink,x-3,y-4,7,9); r("#cb5436",x-2,y-3,5,7);
    r(on?cream:"#ffb44e",x-1,y-3,3,6); r(gold,x,y+5,1,2);
    r(ink,x-2,y-5,5); r(cream,x-1,y-2,1,3);
  }

  function pane(r,x,y,w,h,on,c) {
    r(ink,x-2,y-2,w+4,h+4); r(wood,x-1,y-1,w+2,h+2);
    r(on?"#e28c41":"#375669",x,y,w,h);
    r(on?"#ffdf80":"#68a4ab",x,y+2,w,h-2);
    r(on?cream:"#a0d5c7",x+1,y+3,2,h-5);
    r(beam,x+w/2-1,y,2,h); r(beam,x,y+Math.floor(h*.54),w);
    r(ink,x-3,y+h+1,w+6,3); r(c[4],x-3,y+h+1,w+6);
  }

  function sign(role,c) {
    if(["cafe","arcade","home","hut"].includes(role)) return ValleyArt.crest(role==="hut"?"home":role);
    return ValleyArt.sprite("town-sign-"+role,20,16,(r,o)=>{
      r(ink,0,1,20,14); r(gold,1,2,18,12); r(c[0],2,3,16,10);
      if(role==="bakery"){
        o(beam,10,9,7,4);o(gold,10,8,6,3);
        for(let i=6;i<=12;i+=3){r(cream,i,6,1,2);r(cream,i+1,8);}
      } else if(role==="sawmill"||role==="furniture"){
        r(beam,4,7,10,5);r(wood,4,7,10,3);r(gold,5,6,10,1);
        o(ink,14,8,4,4);o(gold,14,8,3,3);o(beam,14,8,1,1);
      } else if(role==="market") {
        o("#d97932",10,8,5,4);o("#ffcc54",10,7,4,4);r(cream,9,4,3);
        r("#a95b3e",9,6,3,3);r("#ffc663",4,8);r("#ffefad",15,6);
      } else if(role==="hall"||role==="studio") {
        if(role==="hall"){
          r(gold,7,4,7,2);
          for(const x of [7,13]){r(cream,x,5,1,6);o(cream,x-1,11,2,1);}
        }else{
          r("#94e5cc",5,5,10,6);r(ink,6,6,8,4);r("#ff7071",8,7,4,2);
        }
      } else if(role==="warehouse") {
        r("#c77c40",5,4,10,8);r(gold,5,4,10);r(gold,5,5,1,7);r(gold,14,5,1,7);
        for(let n=0;n<8;n++){r(cream,6+n,5+n*6/8);r(gold,13-n,5+n*6/8);}
      } else if(role==="farm"||role==="mill") {
        r(gold,9,5,2,8);
        for(let y=5;y<=10;y+=3){r(cream,6,y,3,2);r(gold,11,y,3,2);}
        r(cream,9,3,2,3);
      } else {
        r(cream,4,8,12,2);r("#ffc260",6,10,8,2);
        for(const x of [7,10,13]){r(cream,x,5,1,2);r(gold,x+1,4);}
      }
    });
  }

  // The open end of this boardwalk always touches the street. The roof
  // stops at its far rail. Rotate the whole recess for east and west.
  function porch(g,r,c,x,y,side,on) {
    g.save();
    g.translate(x,y);
    g.rotate(({north:0,west:-1,east:1})[side]*Math.PI/2);
    r(ink,-21,-8,42,21); r(wood,-19,-8,38,19);
    for(let j=-8;j<11;j+=4){
      r("#d7985d",-18,j,36,3); r("#ffd583",-18,j,36);
      r(beam,-10,j,1,3);r(beam,10,j,1,3);
    }
    r(ink,-12,3,24,10); r(c[0],-9,5,18,7); r("#1c1827",-7,7,14,6);
    r("#ffbe59",-10,3,20); r(cream,-8,4,16);
    for(const s of [-1,1]) {
      r(ink,s*13-2,-7,5,18);r(wood,s*13-1,-6,3,16);
      r(gold,s*13-1,-6,1,16);lamp(r,s*14,-2,on);
    }
    r(c[1],-8,-6,16,8);r(c[3],-7,-5,14,6);
    for(let i=0;i<4;i++) r(cream,-4+i,-4+i,8-2*i);
    g.restore();
  }

  function roof(r,o,g,role,c,x,y,w,h,on) {
    const cx=x+Math.floor(w/2), peak=Math.min(12,Math.floor(h/3));
    for(let j=0;j<h;j++){
      const t=j<peak?j/peak:(h-j)/(h-peak);
      const k=1+Math.floor(t*5), row=j-peak;
      r(ink,x+k-1,y+j,w-2*k+2);
      r(c[0],x+k,y+j,w-2*k);
      const metal=role==="warehouse";
      const pitch=metal?10:6;
      const band=(row+pitch*5)%pitch;
      const color=j<peak?c[1]:band===0?c[4]:band===pitch-1?c[1]:band===pitch-2?c[2]:c[3];
      r(color,x+k+2,y+j,w-2*k-4);
      for(let n=x+k+4+(Math.floor(row/pitch)&1)*(metal?0:5);n<x+w-k-3;n+=metal?7:11){
        r(c[2],n,y+j);if(band>0)r(c[1],n+1,y+j);
        if(j>=peak && band===1)r(c[4],n+2,y+j,2);
      }
    }
    r(c[0],x+3,y+peak-4,w-6,7);r(c[2],x+4,y+peak-3,w-8,4);
    r(c[4],x+4,y+peak-3,w-8);
    for(let u=x+5;u<x+w-5;u+=9)r(c[1],u,y+peak-2,2,4);
    for(const u of [x+3,x+w-9]){r(ink,u,y+peak-5,6,7);r(c[4],u+1,y+peak-4,4,4);}
    r(ink,x,y+h-4,w,6);r(c[1],x+1,y+h-3,w-2,3);r(c[4],x+1,y+h-3,w-2);
    for(let u=x+3;u<x+w-3;u+=5)r(c[2],u,y+h-2,3,2);
    // Chimney stacks and skylights break up the large roof slopes.
    if(h>29 && !["warehouse","arcade","farm"].includes(role)) {
      for(const u of role==="kitchen"?[x+10,x+w-22]:[x+w-22]){
        r(ink,u,y+1,12,21);r(beam,u+1,y+2,10,18);
        for(let i=0;i<5;i++) {
          r("#be6145",u+1,y+4+3*i,9,2);r(wood,u+4+i%2*3,y+4+i*3,1,2);
        }
        r(ink,u-2,y,16,6);r("#d79369",u-1,y+1,14,3);r(cream,u,y+1,12);
      }
    }
    if(h>41 && w>=90) {
      const dy=y+Math.floor(h*.49);
      const n=w>=152?4:3;
      for(let i=1;i<=n;i++) {
        const u=x+Math.round(i*w/(n+1));
        if(Math.abs(u-cx)<27 || role==="arcade" || role==="kitchen")continue;
        if(role==="warehouse" || role==="farm") {
          r(c[0],u-9,dy-4,18,13);r(c[1],u-8,dy-3,16,11);
          for(let j=0;j<3;j++)r(j%2?c[2]:c[4],u-6,dy-2+j*3,12,2);
        } else {
          r(c[1],u-11,dy,23,14);r(beam,u-9,dy-1,19,13);
          for(let j=0;j<8;j++){
            r(ink,u-j-3,dy-8+j,7+2*j,2);r(c[4],u-j-2,dy-8+j,5+2*j);
            r(c[2],u-j,dy-8+j,1+j*2);
          }
          pane(r,u-6,dy+2,12,7,on,c);
        }
      }
    }
    if(w>81 && h>39) landmark(r,o,g,role,c,cx,y,h,w,on);
  }

  // Each large building has a recognisable roofline even with map pins off.
  function landmark(r,o,g,role,c,cx,y,h,w,on) {
    const e=y+h, mid=e-Math.min(27,Math.floor(h*.4));
    if(role==="arcade"){
      const left=cx-36,top=mid-14;
      r(c[0],left-3,top,78,29);r(ink,left,top-3,72,35);
      r("#f7779a",left-1,top,74,27);r("#241f43",left+1,top+2,70,23);
      for(let i=0;i<14;i++)for(const v of [-1,27])r(i%2?"#ffc671":"#fff1ad",left+2+i*5,top+v,3,2);
      // A tiny two-colour space cabinet, with our own star and flying saucers.
      for(const u of [cx-23,cx+23]){
        r("#61599d",u-8,mid,16,3);r("#8ce8da",u-6,mid-2,12,2);
        r("#93ece1",u-3,mid-5,6,3);r(cream,u-2,mid-4,2);
        for(let j=-1;j<=1;j++)r("#f587b0",u+j*5,mid+3,2,2);
      }
      for(let j=-7;j<=7;j++){
        const l=7-Math.abs(j),n=j===0?9:Math.floor(l*l/8)+1;
        r("#ff945f",cx-n,mid+j,2*n+1);r(cream,cx-Math.max(0,n-2),mid+j,Math.max(1,2*n-3));
      }
      for(const u of [cx-48,cx+48]) {
        r(ink,u-3,mid-12,6,27);r("#78e6d6",u-1,mid-10,2,22);
        o(ink,u,mid-13,6,6);o("#db517a",u,mid-14,5,5);r("#ffcea3",u-3,mid-17,4,2);
      }
    }else if(role==="studio"||role==="hall"){
      const concert=role==="hall";
      r(ink,cx-33,mid-19,66,36);r(gold,cx-31,mid-17,62,32);r(c[0],cx-30,mid-16,60,30);
      for(let i=-4;i<=4;i++){
        const n=3+(i*i+5*i+40)%9;
        r(i%2?c[4]:c[3],cx+6*i-1,mid-n,3,2*n);
        for(const y0 of [mid-18,mid+15])r(i%2||on?cream:gold,cx+6*i-1,y0,3,2);
      }
      if(concert){
        for(const u of [cx-42,cx+42]){
          r(ink,u-5,mid-23,11,46);r(c[3],u-3,mid-21,7,42);
          for(let j=-3;j<=3;j++)o(on?cream:gold,u,mid+j*6,2,2);
        }
        for(const u of [cx-6,cx+7]){r(cream,u,mid-12,3,18);o(cream,u-3,mid+6,5,4);}
        r(cream,cx-6,mid-13,16,4);
      }else{
        o(ink,cx,mid,13,13);o("#d95254",cx,mid,11,11);
        for(let i=0;i<9;i++)r(cream,cx-4+i,mid-6+Math.floor(i*.65),1,13-2*Math.floor(i*.65));
        for(let j=0;j<3;j++){r(gold,cx+35+j*4,mid-9-j*5,2,18+j*10);}
      }
    }else if(role==="kitchen" || role==="warehouse") {
      const n=Math.min(6,Math.floor((w-16)/20)), p=cx-n*8;
      const skylight=role==="kitchen";
      const top=skylight?mid-10:y+Math.floor(h*.26);
      r(c[0],p-4,top-3,n*16+8,24);r(c[2],p-2,top-1,n*16+4,20);
      for(let j=0;j<n;j++){
        const u=p+j*16;
        r(ink,u,top,16,17);
        if(skylight){
          r(on?"#dfa44a":"#538086",u+2,top+1,12,14);
          r(on?"#fdcb75":"#89bdba",u+3,top+2,10,12);
          for(let i=0;i<6;i++)r(on?cream:"#bfdbca",u+4+i,top+9-i,2,2);
          r("#80503f",u+1,top+7,14);
        }else{
          r(c[1],u+1,top+1,14,15);
          for(let i=0;i<4;i++)r(c[3],u+2,top+2+i*4,12,2);
        }
      }
      r(c[4],p-3,top-2,n*16+6);
      if(!skylight){
        for(const u of [cx-18,cx+8]){
          r(ink,u,mid+6,10,14);r(c[1],u+1,mid+7,8,12);
          r(c[4],u+2,mid+8,6,2);r(c[2],u+2,mid+12,6,2);
        }
      }
    }else{
      const big=role==="home", half=big?24:18, high=big?46:30, top=e-high;
      r(c[0],cx-half-2,top+14,2*half+6,high-12);
      r(beam,cx-half,top+13,half*2+1,high-11);
      r("#f3c987",cx-half+3,top+15,half*2-5,high-15);
      for(let j=0;j<half+5;j++) {
        const v=top+Math.round(j*.7);
        r(ink,cx-j-1,v,2*j+3,5);r(c[4],cx-j,v,2*j+1,2);
        if(j)r(c[1],cx-j+1,v+2,2*j-1,2);
        if(j>5)r(wood,cx-j+5,v+4,2*j-9,2);
      }
      if(big){
        o(ink,cx,e-24,12,12);o(gold,cx,e-24,10,10);o(cream,cx,e-24,8,8);
        for(let i=-1;i<=1;i+=2){r(beam,cx+7*i,e-24,1,2);r(beam,cx,e-24+7*i,2);}
        r(ink,cx-1,e-30,2,7);r(ink,cx,e-24,5,2);
        for(const u of [cx-19,cx+15]) {r(beam,u,e-22,5,22);r(gold,u+1,e-21,2,20);}
      }else if(role==="cafe"){
        o(beam,cx,e-13,12,10);r(cream,cx-7,e-14,13,7);r(cream,cx+6,e-13,4,5);
        r(wood,cx+6,e-12,3,3);r(gold,cx-8,e-6,16);
        for(const u of [-4,0,4]){r("#ffe8c1",cx+u,e-19,2,4);r(cream,cx+u+1,e-20);}
      }else g.drawImage(sign(role,c),cx-10,e-18);
      if(role==="farm" || role==="market") {
        for(const dir of [-1,1])for(let n=0;n<5;n++){
          const u=cx+dir*(23+n*7),v=e-17-Math.floor((n-2)**2);
          r(ink,u-4,v,8);
          for(let j=0;j<3;j++)r([cream,"#dc633e",gold][n%3],u-3+j,v+1+j*2,6-j*2,2);
        }
      }
    }
  }

  function upgradeTrim(r,o,role,level,x,y,w,eave,on){
    const cafe=role==="cafe", color=cafe?"#e99045":"#53cbc8", highlight=cafe?cream:"#f4a3dd";
    // Brass cornice and illuminated marquees, then glass wings and a rooftop garden / light crown.
    for(const side of [-1,1]){
      const from=side===1?x+w-30:x+4;
      r(ink,from-1,eave-7,28,7);r(color,from,eave-6,26,5);
      for(let i=0;i<5;i++)r(on?cream:highlight,from+2+5*i,eave-5,2,2);
      if(level<3)continue;
      const u=side===1?x+w-19:x+6, top=y+8;
      r(ink,u-2,top,15,32);r(cafe?"#bb693c":"#283651",u,top+1,11,29);
      r(gold,u,top+2,11);
      for(let j=0;j<4;j++){
        if(cafe){
          r(on?"#ffdf92":"#83b1af",u+1,top+4+j*6,9,5);
          r(cream,u+2,top+4+j*6,2,4);r(ink,u+5,top+4+j*6,1,5);
        }else for(let i=-2;i<=2;i++)r(j%2?color:highlight,u+5+i,top+4+j*6+Math.abs(i),1,3);
      }
    }
    if(level<4)return;
    const cx=x+Math.floor(w/2);
    for(let j=-4;j<=4;j++){
      const u=cx+9*j;
      if(cafe){
        r("#653c2f",u-4,y+11,10,5);o("#375942",u,y+10,6,4);o("#60934c",u-1,y+8,5,4);
        r("#ffeea6",u-1,y+5,2,3);r(j%2?"#f68386":cream,u-4,y+8,3,2);
      }else{
        const v=y+4+3*Math.abs(j%2);
        r(ink,u-3,v,6,14);r(j%2?color:highlight,u-1,v+1,2,11);
        o(ink,u,v,4,4);o(on?cream:gold,u,v,3,3);
      }
    }
  }

  function facade(role,w,h,side,dx,dy,on,level) {
    return ValleyArt.sprite(["town",role,w,h,side,dx,dy,on,level].join("_"),w,h,(r,o,g)=>{
      const c=paints[role]||paints.hut;
      const x=side==="west"?19:0, y=side==="north"?19:0;
      const width=w-x-(side==="east"?19:0), height=h-y;
      const cx=x+Math.floor(width/2), awning=["market","cafe","kitchen","arcade","bakery","furniture"].includes(role);
      const eave=h-Math.min(role==="home"?50:29,Math.floor(height*.49));
      const night=on?"#ffe484":"#8ac3ae";
      // Narrow boardwalk and ground, including the side facing the road.
      r(ink,0,0,w,h);r("#81503a",1,1,w-2,h-2);
      if(y||width!==w) {
        for(let j=2;j<h-4;j+=5) {
          r("#b67b48",2,j,w-4,4);r("#d8a367",2,j,w-4);
          for(let i=5+(j%2)*9;i<w-4;i+=20) r(beam,i,j,1,4);
        }
        for(const s of [0,1]) {
          const u=y?(s?w-12:2):x?3:w-14, v=y?4:s?h-13:3;
          r(ink,u,v,10,10);r(wood,u+1,v+1,8,8);r(gold,u+1,v+1,8);
          for(let j=0;j<7;j++)r("#e6b175",u+1+j,v+1+j);
        }
      }
      r(ink,x,y,width,height);r("#edd19c",x+2,eave,width-4,h-eave-3);
      for(let v=eave;v<h-3;v+=4) r("#c48a5d",x+2,v,width-4);
      r(wood,x+2,h-5,width-4,3);r(gold,x+2,h-5,width-4);
      for(const u of [x+2,x+width-6]) {r(ink,u,eave,4,h-eave-1);r(wood,u+1,eave,2,h-eave-2);}
      const count=Math.floor((width-6)/23);
      for(let i=0;i<count;i++){
        const u=x+Math.round((i+.5)*(width-8)/count)+4;
        if(side==="south" && Math.abs(u-dx)<22)continue;
        if(role==="warehouse" || role==="farm") {
          r(ink,u-9,h-18,18,15);r(c[1],u-8,h-17,16,13);
          for(let i=0;i<4;i++)r(c[2],u-8+i*4,h-16,3,11);
          for(let i=0;i<14;i++) {r("#efd397",u-7+i,h-16+i*.78);r("#f5dda4",u+6-i,h-16+i*.78);}
          r(gold,u-7,h-17,14);
        } else {
          pane(r,u-6,h-17,12,10,on,c);
          if(role!=="arcade"){
            r(beam,u-8,h-6,16,4);r("#c0764f",u-7,h-5,14,2);
            for(let j=-6;j<7;j+=3){o("#49734a",u+j,h-7,2,1);r(j%2?"#ffae70":"#fff2b5",u+j,h-8,2,2);}
          }
        }
        if(h-eave>42) pane(r,u-5,h-37,10,11,on,c);
      }
      if(role==="camp") {
        r("#8b623a",x+1,y+1,width-2,height-2);
        for(let j=1;j<height-4;j++){
          const span=Math.min(Math.floor(width/2)-2,Math.floor(width*(.12+.42*j/height)));
          r(ink,cx-span-1,y+j,2*span+2);
          r(c[2],cx-span,y+j,span);r(c[3],cx,y+j,span);
          r(c[4],cx-span+1,y+j,2);r(c[4],cx-1,y+j,2);
          if(j>height/2) r(c[1],cx-j*.16,y+j,Math.round(j*.32));
        }
        r(ink,cx-1,y+1,2,13);r("#c54835",cx+1,y+1,10,6);r(cream,cx+2,y+3,5,1);
        for(const u of [x+3,x+width-7]){r(ink,u,h-15,4,14);r(wood,u+1,h-14,2,12);lamp(r,u+2,h-16,on);}
      } else {
        roof(r,o,g,role,c,x,y,width,eave-y,on);
        if(level>=2)upgradeTrim(r,o,role,level,x,y,width,eave,on);
        if(awning) {
          for(let i=0;i<width-10;i+=6) {
            const u=x+5+i, stripe=i%12!==0;
            r(ink,u,eave+1,6,7);r(stripe?c[2]:"#f1be80",u,eave,6,6);
            r(stripe?c[3]:cream,u,eave,6,4);r(stripe?c[3]:cream,u+1,eave+5,4,2);
          }
        }
        if((width<=81 || eave-y<=39 || !["farm","market","cafe","hut"].includes(role))) {
          g.drawImage(sign(role,c),cx-10,eave-13);
        }
      }
      if(side==="south") {
        r(ink,dx-10,h-21,20,21);r(wood,dx-8,h-19,16,17);r("#42242a",dx-7,h-18,14,16);
        r(wood,dx-6,h-16,12,14);r(night,dx-4,h-15,8,6);
        r(beam,dx,h-15,1,6);r(beam,dx-5,h-13,10);r(gold,dx+3,h-7,2,2);
        r(ink,dx-12,h-3,24,3);r("#f6cb7e",dx-11,h-3,22,2);
        for(const u of [dx-11,dx+11])lamp(r,u,h-14,on);
      } else porch(g,r,c,dx,dy,side,on);
    });
  }

  function exterior(ctx,role,b,sp,light,size) {
    const level=state.snap?.tycoon?.plans?.[role]?.level||1;
    const img=facade(role,b.w*16,b.h*16,b.entrance_side||"south",
      (b.door_x-b.x)*16+8,(b.door_y-b.y)*16+8,["night","dusk"].includes(light.period),level);
    ctx.drawImage(img,b.x*size,tileTopY(sp,b.x,b.y)*size/TILE,b.w*size,b.h*size);
  }

  function portalFrame(ctx,b,size) {
    const [x,y]=[b.door_x-b.x,b.door_y-b.y];
    const frame=ValleyArt.sprite("foyer-frame",48,48,(r,o)=>{
      for(let i=1;i<=7;i++) {
        const col="rgba(30,14,21,"+(i*.062)+")";
        r(col,0,29+i*2,48,2);r(col,i,0,1,48);r(col,47-i,0,1,48);
      }
      r(ink,0,43,48,5);r(wood,1,44,46,3);r("#ffd182",1,44,46);
      for(const u of [0,44]) {
        r(ink,u,0,4,48);r(beam,u+1,1,2,46);r("#df924b",u+1,1,1,46);
        for(const v of [0,41]){r(ink,u?41:0,v,7,7);r(wood,u?42:1,v+1,5,5);r(gold,u?42:1,v+1,5);}
        lamp(r,u?44:3,11,true);
      }
    });
    const angle=({north:0,east:1,south:2,west:3})[b.entrance_side];
    ctx.save();ctx.translate((x+.5)*size,(y+.5)*size);ctx.rotate(angle*Math.PI/2);
    ctx.drawImage(frame,-1.5*size,-.5*size,3*size,3*size);
    ctx.restore();
  }

  const walls={
    canvas:["#754127","#b97740","#ffe492"],cedar:["#5b3329","#a4643b","#e4a76d"],
    cream:["#713937","#ca8662","#ffe7a7"],slate:["#2b3141","#556271","#a2b0ac"],
    teal:["#204049","#3d8079","#9ad3b2"],indigo:["#312649","#635289","#bba0d0"]
  };
  const floors={
    wood_floor:["#9b603b","#cb8a4d","#d49856","#e4ad69"],
    dark_wood:["#61372c","#905137","#9b5836","#b87548"],
    tatami:["#8f7847","#d7bc75","#d1b674","#ebd291"],
    stone_tile:["#766969","#b9aba1","#beafa1","#cdc0af"],
    carpet_pink:["#803844","#a64846","#ad514b","#c26553"],
    carpet_blue:["#324968","#496486","#526d8c","#6082a1"]
  };
  function surface(tile,variant) {
    return ValleyArt.sprite("floor_"+tile+"_"+variant,16,16,(r,o)=>{
      const c=floors[tile]||floors.wood_floor;
      r(c[0],0,0,16,16);
      if(tile==="stone_tile") {
        r(c[variant%2+1],0,0,15,15);r(c[3],0,0,15);r(c[3],0,0,1,15);
        r(c[3],2+variant,4,3);r(c[1],6,10+variant,5);
      } else if(tile==="tatami") {
        r(c[1],2,0,13,15);
        for(let j=1;j<15;j+=2)r(c[2],2,j,13);
        r(c[3],2,0,1,15);r("#617655",0,0,2,16);
        for(let j=1;j<15;j+=4)r("#99a86c",0,j,2);
      } else if(tile.startsWith("carpet")) {
        r(c[1],0,0,16,16);
        for(let i=0;i<16;i+=4)for(let j=0;j<16;j+=4)r(c[2],i+(j%8?2:0),j,2,2);
        for(let j=0;j<3;j++) for(const s of [-1,1])r(c[3],5+j*2,8+s*(2-Math.abs(1-j)*2),2);
      } else {
        for(let i=0;i<4;i++){
          const j=i*4;
          r(c[1+(i+variant)%2],0,j,16,3);r(c[3],0,j,16);
          const k=(variant*5+i*7)%16;
          if((i+variant)%3)r(c[0],k,j,1,3);
          r(c[1],(k+4)%11,j+1,4);
        }
      }
    });
  }

  function divider(r,x,y,c,dx=16,dy=16) {
    r(ink,x,y,dx,dy);r(c[0],x+1,y+1,dx-2,dy-2);
    r(c[1],x+1,y+1,dx-2,Math.max(1,dy-5));r(c[2],x+1,y+1,dx-2);
    if(dy>9)r(c[2],x+2,y+4,dx-4,3);
  }
  // A cut-open canvas shelter, with rolled flaps and guy ropes. The
  // narrow binding goes outside the floor so the two cots stay usable.
  function canvasRim(r,w,h) {
    const hem="#613329", orange="#d87537", honey="#f8b856", light="#ffe099";
    r("#3c27294a",-6,-4,w+14,h+10);
    for(const [index,side] of [[0,-1],[w-1,1]]){
      const edge=(x,y,a,d,col)=>r(col,index+(side<0?-x-a+1:x),y,a,d);
      edge(0,-5,6,h+9,hem);edge(0,-4,5,h+7,orange);edge(1,-4,2,h+5,honey);
      for(let j=0;j<6;j++){
        edge(2+j,2+j,1,12-j,hem);edge(2+j,3+j,1,10-j,honey);
        edge(2+j,h-17,1,15-j,hem);edge(2+j,h-16,1,13-j,orange);
      }
      for(let j=0;j<7;j++){
        edge(4+j,14+j,2,1,hem);edge(4+j,15+j,1,1,light);
        edge(4+j,h-20+j,2,1,hem);edge(4+j,h-19+j,1,1,light);
      }
      for(const y of [18,h-16]){edge(9,y,3,6,ink);edge(10,y,1,4,wood);edge(9,y,3,1,honey);}
      for(let j=19;j<h-20;j+=9)edge(1,j,1,4,light);
    }
    r(hem,-4,-10,w+8,13);r(orange,-3,-9,w+6,10);
    for(let i=0;i<w;i++){
      const height=Math.round(Math.sin(Math.PI*(i%20)/20)*3);
      r(hem,i,-6,1,5+height);r(honey,i,-7,1,5+height);
      if(i%4<2)r(light,i,-4+height,1);
    }
    r(hem,-6,-10,w+12,3);r(honey,-5,-9,w+10);
    for(const i of [-4,w/2-2,w]){r(ink,i,-12,4,8);r(wood,i+1,-11,2,6);r(light,i,-10,4);}
    for(let i=0;i<4;i++){
      const x=6+i*20;
      r(hem,x,-6,10,2);
      for(let y=0;y<5;y++)r(i%2?"#31766f":"#a83e31",x+y,-5+y,10-2*y,1);
      r(cream,x+4,-4,2,2);
    }
  }
  function floor(ctx,b,room,plan,size) {
    const w=b.w*16,h=b.h*16, cx=(b.door_x-b.x)*16+8,cy=(b.door_y-b.y)*16+8;
    const c=walls[plan.wall]||walls.cedar;
    const r=(color,x,y,a=1,d=1)=>{ctx.fillStyle=color;ctx.fillRect(x,y,a,d);};
    ctx.save();ctx.imageSmoothingEnabled=false;
    ctx.scale(size/16,size/16);
    const tent=plan.kind==="camp";
    if(tent)canvasRim(r,w,h);
    for(let x=0;x<b.w;x++)for(let y=0;y<b.h;y++){
      const id=room.tiles[x+","+y]||plan.floor;
      if(id==="wood_wall") divider(r,x*16,y*16,c);
      else ctx.drawImage(surface(id,(x+3*y)%4),x*16,y*16);
    }
    // Top-down cross-section. The wall cap lives *inside* the border
    // of the tile. No empty rows are added to the navigable floor.
    for(const edge of tent?[]:[0,1,2,3]) {
      ctx.save();
      ctx.translate([0,w,w,0][edge],[0,0,h,h][edge]);ctx.rotate(edge*Math.PI/2);
      const span=edge%2?h:w;
      divider(r,0,0,c,span,5);
      for(let i=8;i<span;i+=32) {
        if(i+10<span) {
          r(c[0],i-2,1,12,4);r("#98c8bf",i,1,8,2);r(cream,i,1,4);
          r(c[1],i+4,1,1,3);
        }
      }
      for(let i=0;i<span;i+=16)r(c[0],i,1,1,3);
      if(plan.level>=2){
        const cafe=plan.kind==="cafe";
        r(cafe?"#e5ac53":"#60dad9",6,4,span-12);
        if(plan.level>=3)for(let j=10;j<span-8;j+=12){
          r(ink,j-1,0,8,6);r(cafe?"#a84c38":"#8b478d",j,0,6,5);r(cream,j+1,1,4,2);
        }
        if(plan.level===4)for(let j=13;j<span-8;j+=8){
          if(cafe){
            r("#335440",j-3,5,7,3);r("#799d50",j-2,4,4,4);r(j%3?cream:"#ff9098",j-2,6,2,2);
          }else{
            r("#66306a",j-3,5,6,4);r(j%3?"#f793cd":"#56e7e2",j-2,6,4,2);
          }
        }
      }
      r("rgba(61,26,27,.17)",0,5,span,2);
      ctx.restore();
    }
    if(tent){
      r(beam,0,h-2,w,3);r(gold,0,h-2,w);
      for(const x of [0,w-2])r(beam,x,0,2,h);
      for(const x of [1,w-27]){
        r(ink,x,h-4,26,7);r("#cb6033",x+1,h-3,24,5);r("#ffbd61",x+1,h-3,24,2);
        for(const k of [5,19]){r(beam,x+k,h-4,3,7);r(cream,x+k,h-4,2,4);}
      }
    }else for(const x of [0,w-6]) for(const y of [0,h-6])divider(r,x,y,c,6,6);
    ctx.save();ctx.translate(cx,cy);
    ctx.rotate(({south:0,west:1,north:2,east:3})[b.entrance_side]*Math.PI/2);
    ctx.drawImage(ValleyArt.decor("mat"),-20,-20,40,24);
    r(ink,-10,3,20,5);r("#d2814c",-9,4,18,4);r("#ffda86",-9,4,18);
    for(const u of [-12,8])divider(r,u,1,c,4,7);
    for(let n=0;n<4;n++) r(cream,-4+n,n-4,8-2*n);
    ctx.restore();
    for(const item of plan.decor)if(item.design==="rug")ornament(ctx,item,1);
    ctx.restore();
  }

  function object(id) {
    if(["bed","bench","coffee","lunch","dining","bar"].includes(id))return ValleyArt.decor(id==="bed"?"linen":id);
    const shelf=["bookshelf","rack","goods","cups","prizes"].includes(id);
    const wide=shelf||["writing","ledger","tools","games","stove","seeds","tickets","monitor","keyboard","oven","saw","joinery","millstone"].includes(id);
    return ValleyArt.sprite("town-item-"+id,wide?32:16,16,(r,o)=>{
      const mint="#85c794", leaf="#386055", blue="#69b4bf", red="#c74b3f", rose="#ff9582";
      const colors=[red,"#f2d78e",blue,mint,"#ae7191"];
      if(shelf) {
        r(ink,0,0,32,16);r(wood,1,1,30,14);r("#623234",2,2,28,12);
        r("#d99255",1,1,30);r(gold,1,8,30);r(beam,1,9,30);
        for(let j=0;j<2;j++) for(let i=0;i<6;i++){
          const x=i*4+3,y=3+j*6,f=colors[(i+j*2)%5];
          if(id==="bookshelf"){
            r(f,x,y+(i%2),3,5-(i%2));r(cream,x,y+2,2);r(gold,x+2,y+1,1,3);
          }else if(id==="cups"){
            r(i%2?cream:blue,x,y+2,3,3);r(cream,x+3,y+2,1,2);
          }else if(id==="prizes"){
            r(f,x,y+1,3,4);r(cream,x,y+2);r(cream,x+2,y+2);
          }else if(!(i%2)) {
            r(id==="rack"?"#be7543":f,x,y,7,5);r("#fbcd7e",x,y,7);r(cream,x+2,y+2,3);
          }
        }
        return;
      }
      if(wide){
        r(ink,0,3,32,12);r(wood,1,4,30,10);r("#d1884c",1,11,30,2);
        r(ink,1,9,30);r("#eba95c",1,4,30,5);r(cream,1,4,30);
        for(let x=6;x<31;x+=7)r(beam,x,10,1,4);
        if(id==="monitor"){
          r(ink,2,0,18,10);r(blue,3,1,16,7);r("#284c60",4,2,14,5);
          for(let i=0;i<5;i++)r(mint,5+i*2,3+i%3,1,2);
          r(cream,5,10,14,2);r(ink,22,0,7,9);r(red,24,2,3,3);r(cream,23,6,5);
        }else if(id==="keyboard"){
          r(ink,0,2,32,11);r(cream,1,6,30,6);
          for(let j=2;j<31;j+=2){r(wood,j,7,1,5);if(j%7>1)r(ink,j,6,1,4);}
          for(let i=3;i<27;i+=3)r(i%2?mint:rose,i,3,2);
        }else if(id==="stove"){
          r("#433841",1,1,30,10);r("#91838a",2,2,28,7);
          for(const x of [8,23]){
            o(ink,x,6,6,3);o(red,x,7,5,2);o(gold,x,7,3,1);
            r(ink,x-5,3,11,3);r(blue,x-4,3,9,3);r(cream,x-4,2,9);r(ink,x-1,1,3);
            r("#c5c0b4",x-2,11,4,2);
          }
        }else if(id==="seeds"){
          for(let i=0;i<5;i++){
            const x=4+i*5;r(beam,x-1,4,4,4);r(leaf,x,1,2,4);r(mint,x-1,1,2,2);r("#97ba5b",x+1,2,2);
          }
        }else if(id==="millstone"){
          o(ink,11,6,9,5);o("#8c7470",11,5,8,5);o("#c3ad86",11,4,8,3);
          r(beam,10,1,2,5);r(wood,11,1,10,2);r(gold,19,1,2,4);o(cream,25,7,4,3);
        }else if(id==="oven"){
          o(ink,15,6,11,6);r(ink,4,5,23,6);o("#bb5233",15,6,10,5);r(wood,5,6,21,4);
          o(ink,15,7,6,4);o(red,15,8,5,2);r(gold,12,7,7,2);r(cream,14,6,3,2);
          r(ink,3,10,25,2);o(gold,24,7,4,2);
        }else if(id==="saw"||id==="joinery"){
          for(let i=1;i<8;i+=3){r(beam,5,i,23,4);r("#d08b50",6,i,22,2);r(gold,6,i,14,1);}
          if(id==="saw"){o(ink,13,5,5,5);o("#bbb4a1",13,5,4,4);o(ink,13,5,1,1);}
          else {r(beam,9,3,2,7);r(ink,6,2,8,3);r("#bbb4a1",6,2,8,2);}
        }else if(id==="tools"){
          for(const x of [5,13,23]){r(beam,x,2,2,7);r("#665468",x-2,2,6,3);r("#b4c8b4",x-2,2,6);}
        }else if(id==="games"||id==="tickets"){
          r(ink,4,1,12,7);r("#505397",5,2,10,5);
          r("#88ffde",7,3,3,3);r(cream,11,3,2);r(ink,18,5,10,3);
          r(red,20,2,2,4);r(rose,25,4,2);
        }else{
          r(beam,9,2,14,7);r(cream,10,1,12,7);r("#d19c68",16,1,1,7);
          for(let i=0;i<3;i++)r(wood,11,2+i*2,4);
          r(ink,4,3,4,4);r(blue,5,2,2,2);
          if(id==="ledger"){o("#a75a2e",26,6,3,2);o(gold,26,4,3,2);r(cream,25,3,3);}
        }
      }else if(id==="crate"||id==="stock"){
        r(ink,1,1,14,14);r(wood,2,2,12,12);r("#d78b4d",2,2,12,9);
        r(cream,2,2,12);r(beam,2,10,12);
        if(id==="stock") {r(ink,3,6,10,2);r(gold,7,6,3,4);}
        else for(let i=0;i<10;i++){r(beam,i+3,3+i*.7);r(gold,i+3,4+i*.7);r(cream,12-i,3+i*.7);}
      }else if(id==="plant"||id==="seedling"||id==="flowers"){
        o(ink,8,13,5,2);r(beam,4,9,8,5);r("#df7741",5,10,6,4);r(gold,3,9,10,2);
        r(leaf,7,5,2,6);
        for(const [x,y] of [[8,3],[4,7],[11,6]]) {
          o(leaf,x,y,3,3);o("#629447",x,y-1,3,2);r(mint,x-1,y-2,2,2);
          if(id==="flowers"){o(rose,x,y-1,2,2);r(cream,x,y-1);}
        }
      }else if(id==="fridge"){
        r(ink,2,0,12,16);r("#8eb1ad",3,1,10,14);r("#dfefe2",3,1,8,13);
        r("#516577",3,6,10);r(ink,4,3,1,2);r(ink,4,8,1,3);r(red,8,2,2,2);
      }else if(id==="arcade"){
        r(ink,2,0,12,16);r("#735798",3,1,10,13);r(rose,3,1,10,2);
        r(ink,4,3,8,6);r(blue,5,4,6,4);r(mint,6,6,2);r(cream,9,5);
        r(ink,1,10,14,3);r(red,4,9,2,2);r(gold,9,11,2);r(mint,12,11);
      }else if(id==="gramophone"){
        r(ink,1,9,14,6);r(wood,2,10,12,4);r(gold,4,11,7,2);
        r(beam,10,4,3,7);o(ink,6,5,5,4);o(gold,6,5,4,4);o(wood,6,5,2,2);
      }else if(id==="chair"){
        r(ink,2,2,12,13);r(wood,3,3,10,11);r(gold,3,3,10);
        r(ink,3,7,10,6);r(red,4,7,8,5);r(rose,4,7,8);
      }else if(id==="clock"){
        o(ink,8,8,7,7);o(gold,8,8,6,6);o(cream,8,8,5,5);r(beam,8,4,1,5);r(beam,8,8,4);
      }else{
        o(ink,8,13,5,2);r(gold,6,12,5,2);r(ink,7,6,3,7);r(gold,8,6,1,7);
        lamp(r,8,5,id!=="lamp-off");
        if(id==="lamp-off"){r("#a46a3e",6,2,5,6);r("#c8834d",7,2,3,5);}
      }
    });
  }

  function stamp(ctx,img,x,y,w,h,t) {
    ctx.save();
    ctx.imageSmoothingEnabled=false;
    ctx.translate(x+w/2,y+h/2);
    ctx.rotate(t*Math.PI/2);
    if(t%2) [w,h]=[h,w];
    ctx.drawImage(img,-w/2,-h/2,w,h);
    ctx.restore();
  }

  function ornament(ctx,item,scale) {
    const img=item.design==="rug"?ValleyArt.decor("mat"):object(item.design);
    stamp(ctx,img,item.u*8*scale,item.v*8*scale,item.w*8*scale,item.h*8*scale,item.turns);
  }

  function bed(preference) {
    const shades=preference==="arcade"?["#35426e","#526da5","#8db7da","#8bf3d8"]:
      preference==="cafe"?["#933d39","#cb6148","#ef935c","#ffda93"]:
      ["#86664c","#b88c60","#dfb680","#f2d391"];
    return ValleyArt.sprite("town-bed-"+(preference||"spare"),32,32,(r,o)=>{
      r(ink,1,1,30,30);r(wood,2,2,28,27);r(gold,2,2,28);r(beam,3,4,26,24);
      r("#e8bd88",4,5,24,22);r("#c09370",8,6,16,7);
      r(cream,9,5,14,7);r("#fffbdf",10,5,12,5);r("#f5d398",9,11,14);
      r(shades[0],4,13,24,14);r(shades[1],5,14,22,12);
      for(let x=5;x<27;x+=5)for(let y=15;y<26;y+=5)r(shades[2],x,y,2,2);
      r(cream,4,13,24,3);r(shades[3],4,15,24);r(shades[2],5,24,22,2);
      if(preference) {
        r(shades[0],11,17,10,6);
        if(preference==="arcade"){
          r(shades[3],12,18,8,3);r(shades[3],12,21,2);r(shades[3],18,21,2);
          r(shades[0],13,19,2);r("#ec8f7a",17,19);
        }else{
          r(cream,13,18,5,4);r(cream,18,19,2);r(cream,18,21);r("#d69054",13,18,5);
        }
      }
      for(const x of [1,28]){r(ink,x,24,3,7);r("#db925a",x+1,25,1,4);}
    });
  }

  function furniture(ctx,item,x,y,w,h) {
    if(!item?.design)return false;
    const unlit=item.design==="lamp" && !item.traits?.switchable?.is_on;
    const img=item.design==="bed"?bed(item.preference):object(unlit?"lamp-off":item.design);
    const t=img.width===img.height && !["bed","chair","bench"].includes(item.design) ? 0 : item.turns;
    stamp(ctx,img,x,y,w,h,t);
    return true;
  }

  function miniature(canvas,key) {
    if(!paints[key])return;
    const w=canvas.width,h=canvas.height;
    canvas.getContext("2d").drawImage(facade(key,w,h,"south",w/2,h-8,false,1),0,0);
  }
  return {exterior,floor,portalFrame,furniture,ornament,object,surface,miniature};
})();
