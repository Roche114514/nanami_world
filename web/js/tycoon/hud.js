/* The status strip and map describe the same committed snapshot as the town office. */
window.TownHUD=(()=>{
  const id=k=>document.getElementById(k);
  const buttons=[["panel","镇务","office","管理小镇"],["works","建设","hammer","建设与生产","cf-work"],
    ["journal","手帐","book","小镇手帐与活动日历"],["arts","文娱","note","直播、乐队和演出"],
    ["guide","指引","flag","经营指引","cf-guide"],["report","日报","paper","财政日报"]];
  const icon=k=>`<canvas data-th-icon="${k}" width="16" height="16" aria-hidden="true"></canvas>`;
  const faces=["状态","店名","隐藏"];
  let labels=0, active="", serial=null, layout, summary, feedTimer;
  const paint=(k,canvas)=>{
    const g=canvas.getContext("2d"), dark="#432832",cream="#fff1bf",gold="#ffb949",rose="#eb7158",
      mint="#85cca4", blue="#75bbc8", brown="#ac6243";
    const r=(color,x,y,w=1,h=1)=>{g.fillStyle=color;g.fillRect(x,y,w,h)};
    const disc=(color,x,y,n)=>{
      for(let i=-n;i<=n;i++){const a=Math.round(Math.sqrt(n*n-i*i));r(color,x-a,y+i,2*a+1,1);}
    };
    if(k==="heart"){
      for(const [x,y] of [[5,5],[11,5]]){disc(dark,x,y,4);disc(rose,x,y,3)}
      for(let i=0;i<7;i++){r(dark,1+i,7+i,15-2*i);r("#f78377",2+i,7+i,13-2*i);}
      r(cream,4,3,2,2);
    }else if(k==="office"){
      r(dark,2,6,12,9);r("#e9ae63",3,6,10,8);r(cream,4,6,8,7);r(brown,6,10,4,4);
      for(let i=0;i<7;i++){r(dark,7-i,1+i,2+i*2,2);r(rose,7-i,2+i,2+i*2);}
      r(cream,7,5,2,2);r(blue,4,10,1,2);r(blue,11,10,1,2);
    }else if(k==="hammer"){
      for(let j=1;j<=10;j++){r(dark,12-j,3+j,4,3);r("#cd8149",13-j,4+j,2,2)}
      for(let j=0;j<8;j++){r(dark,4+j,1+j,5,4);r("#b3b7aa",4+j,2+j,4,2);r(cream,4+j,2+j);}
      r(cream,2,2,1,5);r(cream,0,4,5);
    }else if(k==="coin"||k==="sun"){
      if(k==="sun")for(const i of [0,14]){r(gold,i,7,2,2);r(gold,7,i,2,2);r(gold,i?12:2,2,2,2);r(gold,i?12:2,12,2,2);}
      const n=k==="sun"?5:7;
      disc(dark,8,8,n);disc("#cf7837",8,8,n-1);disc(gold,8,7,n-2);
      r(cream,6,8-n+2,4,2);if(k==="coin"){r("#ad5d33",6,6,4,5);r(cream,6,6,3,4);}
    }else if(k==="moon"){
      disc(cream,7,8,6);disc("#29483e",10,5,5);r(gold,12,2,1,5);r(gold,10,4,5);
    }else if(k==="book"||k==="paper"){
      r(dark,2,1,12,14);r(k==="book"?mint:"#f6d593",3,2,10,11);r(cream,4,3,8,9);
      r(k==="book"?"#41766c":brown,3,2,2,11);
      for(const j of [4,7,10])r(brown,6,j,j===10?3:5);
      if(k==="book")r(rose,9,1,3,5);
    }else if(k==="flag"){
      r(dark,3,1,3,14);r(cream,4,2,1,12);r(rose,5,2,6,6);r(rose,11,3,3,6);r(gold,6,3,3);
    }else if(k==="note"){
      for(const x of [5,12]){r(cream,x,3,2,9);disc(gold,x-1,12,2);}
      r(cream,5,2,9,2);r(rose,6,4,6);
    }else if(k==="tags"){
      r(cream,1,3,14,8);r(mint,2,4,12,6);r(dark,4,6,8,2);r(cream,5,11,6,2);r(cream,7,13,2,2);
    }else if(k==="wood"){
      for(const [x,y] of [[1,5],[5,10]]){
        r(dark,x,y-3,8,7);r("#a35233",x,y-2,9,5);r(gold,x,y-2,7);disc(dark,x+7,y,3);disc("#eba658",x+7,y,2);r(brown,x+7,y);
      }
    }else if(k==="stone"){
      for(let i=0;i<7;i++)r("#564856",Math.max(1,5-i),5+i,Math.min(14,6+2*i));
      r("#928994",3,7,10,4);r("#b7b0a9",5,5,6,4);r(cream,6,5,4);
    }else if(k==="grain"){
      for(let i=0;i<10;i++)r("#aa6628",2+i,14-i,2,2);
      for(let i=0;i<3;i++){r(gold,4+3*i,7-3*i,3,4);r(cream,5+3*i,7-3*i,2);r("#eb9835",7+3*i,10-3*i,3,2);}
    }else if(k==="meal"){
      disc(cream,8,8,5);r(dark,1,7,14,3);r(rose,2,8,12,2);r("#a54c36",3,10,10,2);r(dark,5,12,6,2);
      r(cream,5,8,3);r(mint,7,4,3,2);r(rose,10,5,2,2);
    }
  };
  function drawWithin(el){
    for(const canvas of el.querySelectorAll("[data-th-icon]"))paint(canvas.dataset.thIcon,canvas);
  }
  function mount(bar,speeds,info){
    if(!layout)layout=bar.innerHTML;
    const use=!!info?.outings;
    const root=id("world-window");
    root.classList.toggle("town-play",use);
    if(!use){
      if(active)bar.innerHTML=layout;
      active="";serial=null;summary=null;
      clearTimeout(feedTimer);
      id("th-feed").hidden=true;
      id("th-marks").replaceChildren();
      return;
    }
    if(active===info.realm_id)return;
    active=info.realm_id;
    serial=null;summary=null;labels=0;
    try{labels=Math.max(0,Math.min(2,Number(localStorage.getItem("nanami.town.tags."+active))||0))}catch{}
    bar.innerHTML=`<div class="th-clock">${icon("sun")}${icon("moon")}<span><small id="th-season"></small><b id="cf-date"></b></span></div>
      <div class="th-speeds">${speeds}</div>
      <button type="button" class="th-money" data-op="report" title="查看镇库变化">${icon("coin")}<span id="cf-funds"></span></button>
      <button class="th-homes" type="button" data-op="people" title="镇民手册 · 人口与平均满意度">${icon("heart")}<span id="th-happy"></span></button>
      <span id="cf-counter"></span>
      <nav aria-label="镇长工具">${buttons.map(([op,text,k,name,node])=>`<button type="button" class="px-btn" data-op="${op}" ${node?'id="'+node+'"':""} title="${name}" aria-label="${name}">
        ${icon(k)}<span>${text}</span></button>`).join("")}
        <button type="button" class="px-btn" data-op="tags" title="切换建筑标记" aria-label="切换建筑标记">${icon("tags")}<span id="th-mode"></span></button></nav>`;
    drawWithin(bar);
    mode();
  }
  function mode(change=false){
    if(!active)return;
    if(change){
      labels=(labels+1)%faces.length;
      try{localStorage.setItem("nanami.town.tags."+active,labels)}catch{}
    }
    id("th-mode").textContent=faces[labels];
    id("world-window").dataset.tags=String(labels);
    if(summary)badges(summary);
  }
  function description(t,k){
    const d=t.development, p=t.plans[k], now=t.clock.minute%1440;
    if(p?.level){
      const open=now>=p.opens*60 && now<(p.opens+6)*60;
      if(!p.worker)return ["待任命","alert"];
      if(["缺勤","通路受阻","门未连通或已锁"].includes(p.status))return ["受阻","alert"];
      if(p.queue.length)return ["排队 "+p.queue.length,"busy"];
      if(open&&!p.stock)return ["缺料","alert"];
      if(open)return [p.served?"营业 "+p.served+" 单":"营业中","open"];
      return [now<p.opens*60?p.opens+" 时开":"已打烊","quiet"];
    }
    if(k==="home"||k.startsWith("hut")){
      const n=Object.values(t.residents).filter(r=>r.room===t.realm_id+"_"+k).length;
      return [n?n+" 人":"空房","home"];
    }
    if(k==="farm")return d.ready?[Math.ceil(d.ready/60)+" 时后","quiet"]:d.crop?["可收麦","busy"]:["小麦 "+d.stock.grain,"open"];
    if(k==="kitchen")return d.stock.meal?["余 "+d.stock.meal+" 份","open"]:["待备餐","alert"];
    if(k==="warehouse")return ["容量 "+d.capacity,"quiet"];
    if(d.recipes?.[k]){
      const good=d.recipes[k][2];
      return [d.goods[good]+" "+d.stock[good],"open"];
    }
    if(k==="market")return [d.sold.length?d.sold.length+" 单":"接单","open"];
    if(k==="hall"||k==="studio"){
      const p=t.arts.programme;
      return p.kind&&((p.kind==="concert")===(k==="hall"))?[p.started?"进行中":"已预约","busy"]:["文娱","quiet"];
    }
    return ["","quiet"];
  }
  function badges(t){
    if(!t?.outings||t.realm_id!==active)return;
    for(const btn of id("tm-pins").querySelectorAll("[data-site]")){
      const key=btn.dataset.site, name=btn.dataset.name;
      if(!name)continue;
      const [status,tone]=description(t,key);
      const full=name+" · "+status;
      const text=labels?name:full;
      if(btn.textContent!==text)btn.textContent=text;
      btn.title=full+"　点击管理";
      btn.dataset.tone=labels?"quiet":tone;
      const p=t.plans[key];
      const busy=(p?.level&&p.status==="在岗" || key==="kitchen"&&t.development.stock.meal>0);
      btn.classList.toggle("th-smoke",!!busy&&["cafe","kitchen"].includes(key));
      btn.classList.toggle("th-neon",!!busy&&key==="arcade");
      btn.classList.toggle("th-flags",!!t.outings.current&&key==="home");
    }
  }
  const notices=["sale","lost","meal","export","built","dream","welcome","upgrade","gather","friend","festival","concert","programme","arrival","stream","merch","practice"];
  function pop(row,t){
    const wrap=id("th-marks"),canvas=id("world-canvas"), space=state.snap?.space;
    if(!space||space.space_id!==t.realm_id||window.ValleyPlan?.active()||state.eyeMode)return;
    let key=row.kind==="export"?"market":row.kind==="meal"?"kitchen":row.key;
    const shop=space.buildings?.find(b=>b.interior_space_id===t.realm_id+"_"+key);
    const site=t.sites[key];
    let x,y;
    if(shop){x=shop.x+shop.w/2-.5;y=shop.y+shop.h*.44}
    else if(row.kind==="built"&&site){x=site.door_x;y=site.door_y;}
    else [x,y]=t.development.nodes[row.kind==="export"?"trade":"depot"];
    if(!canvas.clientWidth)return;
    const pos=canvasScrollPoint(canvas,space,x,y);
    const item=document.createElement("span");
    const good=["dream","friend","welcome"].includes(row.kind);
    item.className="th-pop"+(row.kind==="lost"?" lost":good?" love":"");
    item.style.left=pos.x+"px";item.style.top=pos.y+"px";
    item.textContent=good?"♥ "+({dream:"心愿实现",friend:"成为好友",welcome:"新邻居"})[row.kind]:
      row.amount>0?"+"+row.amount+" G":row.kind==="lost"?"未成交":row.kind==="built"?"竣工！":row.kind==="upgrade"?"升级！":row.text.slice(0,12);
    wrap.appendChild(item);
    while(wrap.childElementCount>4)wrap.firstChild.remove();
    setTimeout(()=>item.remove(),2450);
  }
  function update(t,progress){
    if(t.realm_id!==active)return;
    summary=t;
    const c=t.development.council, o=t.outings, hour=Math.floor(t.clock.minute/60)%24;
    const home=Object.values(t.development.satisfaction);
    const rating=home.length?Math.round(home.reduce((a,b)=>a+b,0)/home.length):0;
    const night=hour>=19||hour<6;
    id("cafe-bar").dataset.night=String(night);
    const event=o.current?o.choices[o.current].name:o.weekday>5?"周末来客":"";
    id("th-season").textContent=o.season+" · 周"+"一二三四五六日"[o.weekday-1]+(event?"  "+event:"");
    id("th-happy").textContent=home.length?home.length+" 人 · "+rating:"无人入住";
    const funds=t.accounts.treasury;
    id("cf-funds").innerHTML=`<strong>${funds.toLocaleString("zh-CN")} G</strong><small>今日 ${t.today.change>0?"+":""}${t.today.change}</small>`;
    const counter=id("cf-counter"),work=t.development;
    const message=work.mayor||work.tasks[work.player]||work.project.key;
    const stock=Object.entries({wood:"木",stone:"石",grain:"麦",meal:"饭"})
      .map(([k,l])=>`<span title="${work.goods[k]}">${icon(k)}${l} ${work.stock[k]}</span>`).join("");
    if(message)counter.textContent=progress;
    else if(counter.dataset.cache!==stock||!counter.firstElementChild){
      counter.innerHTML=stock;counter.dataset.cache=stock;drawWithin(counter);
    }
    counter.title=progress;
    badges(t);
    if(serial!==null && c.serial>serial && !document.hidden){
      const fresh=c.stories.filter(r=>r.id>serial&&notices.includes(r.kind));
      const last=fresh.at(-1);
      if(last){
        const feed=id("th-feed");
        const important=fresh.filter(i=>i.first||["welcome","upgrade","dream","festival","concert"].includes(i.kind)).at(-1);
        const news=important||last;
        feed.textContent=news.text;feed.hidden=false;
        clearTimeout(feedTimer);feedTimer=setTimeout(()=>feed.hidden=true,4000);
        pop(news,t);
      }
    }
    serial=c.serial;
  }
  return {mount,update,badges,cycle:()=>mode(true)};
})();
