/* A view over the same accounts and tasks used by the street and residents. */
window.TownLedger=(()=>{
  "use strict";
  const tabs={today:["book","手记"],build:["hammer","营建"],work:["wheat","生产"],people:["flower","镇民"],money:["coin","收支"]};
  const notes={
    farm:"在屋外分畦播种，水渠可以装水，雨天自动浇灌。浇透后两小时成熟，每畦最多收 8 份。",
    mill:"4 份小麦磨成 4 份面粉。接着开间面包房，给邻居们烤面包。",
    bakery:"2 份面粉烤出 6 份面包。邻居来买一份花 6 G，吃饱后更有力气干活。",
    kitchen:"2 份小麦做 4 份热饭，镇民每份付 4 G。还可以办丰收尝鲜会。",
    hut:"两张新床，能再邀请两位邻居。买到家具后，卧室的舒适度会提高。",
    sawmill:"把林场的 4 份木材锯成 4 份木板。留着做家具，或成批卖给邻镇。",
    furniture:"2 份木板做 2 件家具。邻居花 28 G 添置家具，改善住处。也可以外销。",
    market:"货车开始收购小麦、面粉、热饭、面包、木板和家具。木材和石料一直都能卖。",
    warehouse:"每种物资的仓储上限从 24 份增加到 80 份。",
    studio:"一个人可以开直播，两个人可以组乐队、排练曲目。累积听众后可以制作周边。",
    hall:"建好创作工坊，在那里组队排练。再到剧场售票，招待专程来看演出的客人。",
    cafe:"咖啡和一段悠闲时光。安排咖啡师，在柜台招待镇民和游客。",
    arcade:"让大家在街机旁认识新朋友。安排管理员，还可以举办街机挑战赛。"
  };
  const titles={food:"麦香与餐桌",home:"林场与新家",trade:"货车与仓库",arts:"街头与舞台",fun:"街角小店"};
  const spots={wood:"lumber",stone:"rock",build:"hammer",trade:"truck",farm:"wheat",kitchen:"soup",mill:"wheat",bakery:"bread",sawmill:"lumber",furniture:"bench"};
  Object.assign(spots,{garden:"wheat",haul:"boxes"});
  const scenes={garden:"营地的小田可以反复耕种。田边按住 E 连作，按 F 请镇民接手。",haul:"从中转场或地面取货，送到堆场或仓库。",wood:"在野外树旁长按 E 伐木。林场可以扩建并制作手推车。",stone:"在岩石旁长按 E 采石。按 G 卸下重物，按 F 安排搬运。",trade:"06:00 至 21:00 收货，每种订单一天一次。",build:"先从仓库搬来木石，再到工地施工。"};
  const entries=obj=>Object.entries(obj||{});
  const html=(obj,fn)=>entries(obj).map(([k,val])=>fn(k,val)).join("");
  const btn=(k,t,off=false,warm=false)=>`<button class="action${warm?" warm":""}" data-life="${esc(k)}" ${off?"disabled":""}>${esc(t)}</button>`;
  const stamp=t=>`<span class="stamp">${esc(t)}</span>`;
  const h=t=>`<h3>${esc(t)}</h3>`;
  const sub=t=>`<h4>${esc(t)}</h4>`;
  const p=t=>`<p>${esc(t)}</p>`;
  const row=(a,b)=>`<div class="entry"><span>${esc(String(a))}</span><b>${esc(String(b))}</b></div>`;
  const group=a=>`<div class="row">${a}</div>`;
  const box=a=>`<div class="inset">${a}</div>`;
  const muted=t=>`<p class="muted">${esc(t)}</p>`;
  const strip=(link,art,title,detail,flag="",active=false)=>`<button class="strip" data-life="${esc(link)}" aria-pressed="${active}">
    ${art}<span class="copy"><strong>${esc(title)}</strong>${detail?"<small>"+esc(detail)+"</small>":""}</span><em>${esc(flag)}</em></button>`;
  const portrait=aid=>`<canvas data-art="portrait" data-resident="${esc(aid)}" width="48" height="48"></canvas>`;
  const building=k=>`<canvas data-facade="${esc(k)}" width="112" height="96"></canvas>`;
  const selectBox=(tag,dict,current)=>`<select aria-label="${tag}" class="qty" data-pick>${html(dict,(k,n)=>`<option value="${esc(k)}" ${k===current?"selected":""}>${esc(n)}</option>`)}</select>`;
  let cursor={},category="";
  function reset(){cursor={};category="";}
  function select(page,key=""){
    if(!key)return;
    cursor[page]=key;
    if(page==="build")category="";
  }
  const has=(t,k)=>!!(t.development.built[k]||t.plans[k]?.level);
  const suggest=(t,api,n=3)=>t.village.proposals.slice(0,n).map(o=>{
    const plan=t.development.plans[o.key],name=t.residents[o.actor]?.name;
    const bid=t.village.offers[o.key];
    return strip("open:build:"+o.key,building(o.key),plan.name,(name?name+" · ":"")+o.text,
      bid?"补助 "+api.fmt(bid.grant)+" G":api.fmt(plan.build)+" G");
  }).join("");
  const money=(api,n)=>(n>0?"+":"")+api.fmt(n)+" G";
  const news=(rows,api,n=5)=>(rows||[]).slice(-n).reverse().map(a=>
    `<p><span class="date">${api.time(a.minute)}</span>${esc(a.text)}${a.amount&&!a.text.includes(" G")?"　"+money(api,a.amount):""}</p>`).join("");
  function project(t,api){
    const d=t.development,z=d.project,b=d.plans[z.key];
    if(!b)return "";
    const count=k=>z.delivered[k]+Object.values(d.tasks).filter(x=>x.phase==="carry"&&x.item===k).reduce((n,x)=>n+x.quantity,0);
    const need=["wood","stone"].map(k=>[k,b[k]-count(k)-d.stock[k]]).filter(([,n])=>n>0);
    return sub(b.name+" · 施工中")+row("运到工地","木材 "+z.delivered.wood+"/"+b.wood+"　石料 "+z.delivered.stone+"/"+b.stone)+
      row("施工进度",z.progress+" / "+b.work)+(need.length?muted("还缺 "+need.map(([k,n])=>n+" 份"+d.goods[k]).join("、")+"。"):"")+
      (need.length?need.map(([k])=>api.minor("open:work:"+k,"去"+d.jobs[k])).join(""):"")+
      api.minor("worksite","安排施工");
  }
  function today(t,a){
    const {village:v,development:d,clock,today:r}=t,c=v.camp,f=t.residents[v.friend],hr=clock.minute%1440;
    const title=hr<360||hr>=1080?"日暮手记":hr<660?"清晨来信":"午后小记";
    const early=c.points && (r.day===1 || (r.day<=3&&c.plot!=="harvested"));
    const garden=t.outdoors?.beds.garden;
    const hands=garden?.hands;
    const who=f?.name||"我";
    let label=title,text="";
    if(early){
      label=c.plot==="harvested"?"新麦进了仓库":c.plot==="sown"||c.plot==="watered"?"第一畦麦子":
        c.choice==="soup"?"营火旁的一锅粥":c.choice==="home"?"为小镇安一个家":c.choice==="trade"?"桥头的第一笔生意":"在河畔安营";
      text=c.log.slice(-2).map(n=>n.text).join("");
      if(hands){
        label="河畔小田";
        text="按 E 照料选中的格子。按住 E 沿着一排移动，按 F 把这畦田交给镇民。";
      }
    }else{
      const total=Object.keys(t.residents).length;
      text=r.day>1&&hr<660&&t.last?.day?"昨天有 "+t.last.population+" 位居民，镇库变化 "+money(a,t.last.change)+"。今天一起做点什么呢？":
        total?"镇上住着 "+total+" 位邻居。"+(v.requests[Object.keys(v.requests)[0]]?.text||"翻翻今天的便笺，看看有什么能帮上忙。"):"营地里还有空床。也许今天就能迎来一位新邻居。";
    }
    let left=stamp(a.name+"　·　"+a.day(r.day)+"　 "+a.time(clock.minute))+h(label)+
      '<canvas width="536" height="244" class="snap" aria-label="小镇此刻"></canvas>'+p(text);
    if(early && f)left+=row("同行人",who);
    left+=row("镇库",a.fmt(t.accounts.treasury)+" G　（"+money(a,r.change)+"）");
    if(hands&&early)left+=row("麦种 "+t.outdoors.seeds+" 粒","水壶 "+t.outdoors.water+" / "+t.outdoors.water_limit);
    else if(c.points&&early)left+=row("河边的小田",({empty:c.seed?"还有一袋麦种":"需要麦种",sown:"已播种",watered:v.next_chore?"可以收割":"已浇水",harvested:"已收割"})[c.plot]);
    else left+=row("入住",r.population+" 人　/　"+d.beds+" 张床");
    left+=group(a.minor("morning","歇到次日 06:00")+a.minor("history","往日与节庆"));
    if(c.sunset){
      const due=!c.sunset.answer&&r.day<=2;
      left+=group(a.minor("fireside",due?"翻开营火手记　·　新":"重读营火手记"));
    }
    let right=stamp(title+"　·　镇务");
    const next=v.next_chore;
    if(c.points&&!c.choice){
      right+=h("麦子还在行囊里")+p("趁天还亮，去营火边商量第一件事吧。")+btn("story",f?"和"+who+"聊聊":"看看行囊");
    }else if(c.task?.key){
      const k=c.task.key,s=v.chores[k];
      right+=h(s[2])+p(c.task.manual?"用 WASD 走到金色箭头旁，按 E 加快进度。":(t.residents[c.task.actor]?.name||"我")+"正忙着，走到旁边可以搭把手。")+
        row("进度",c.task.spent+" / "+s[1])+group(btn("close","去看看")+
          (v.friend&&c.task.actor!==v.friend?a.minor("handover:"+v.friend,"交给"+f.name):"")+
          (c.task.manual?a.minor("handover","自动前往"):""));
    }else if(hands){
      const ripe=garden.cells.filter(c=>c.ripe&&c.ripe<=clock.minute).length;
      const dry=garden.cells.filter(c=>c.stage==="sown").length;
      const planted=garden.cells.filter(c=>c.ripe||c.stage==="sown").length;
      right+=h("今天的麦田")+row("已播 "+planted+" / "+garden.cells.length,"待浇 "+dry+"　成熟 "+ripe)+
        muted(ripe?"走近金黄麦穗按 E 收割，小麦会放进行囊。":dry?"去井边或河边按 E 装水，雨天会自动浇灌。":"收过麦的土地可以直接再播种。")+
        group(a.minor("route:garden","指路到小田")+a.minor("route:well","指路到井边")+a.minor("worksite:garden","按整畦安排"));
    }else if(c.plot==="sown"&&!next){
      right+=h("明早，记得浇水")+p("井在田地南边。天亮后可以提水浇麦苗，再过两小时就有收成。")+btn("close","回到营地");
    }else if(next){
      right+=h(v.chores[next][2])+p(next==="sow"&&!c.seed?"麦种已经吃掉了，去桥头补一袋需要 4 G。":next==="draw"?"井水正凉。可以自己动手，或请邻居帮忙。":next==="harvest"?"麦穗熟了，仓库里留出四份空位就可以收割了。":"留着的种子随时能种。")+btn("tend","安排农活");
    }else if(c.plot==="watered"){
      right+=h("等麦穗泛黄")+p("到 "+a.time(c.ripe)+" 就可以收割。");
    }
    const req=entries(v.requests)[0];
    if(req)right+=sub("夹在书里的便笺")+strip("speak:"+req[0],portrait(req[0]),t.residents[req[0]].name,req[1].text,"回话");
    if(d.project.key)right+=project(t,a);
    else if(v.proposals.length)right+=sub("邻居的点子")+suggest(t,a,early?2:3);
    if(!r.population)right+=group(btn("manage:hire","邀请第一位邻居"));
    if(r.news.length)right+=sub("街巷见闻")+news(r.news,a,4);
    if(!early && t.last?.news?.length)right+=sub("昨天错过的事")+news(t.last.news,a,3);
    return [left,right];
  }
  function garden(t,a){
    const {village:{park,garden:g},development:d}=t;
    const side=park?.side||cursor.park||"north";
    const where=side==="north"?"北侧":"南侧";
    const left=stamp("公共设施　·　广场")+h("一片能歇脚的花荫")+
      p("把长椅摆在广场的石砖上，留下中间的通道。闲下来的邻居会沿着小路来赏花、聊天。")+
      box(a.icon("bench")+row("每天第一次坐下","体力 +12")+row("长椅","两把")+row("占用宅地","无"))+
      group(a.minor("open:build:hut","回到营建")+a.minor("gardenView:"+side,"去广场看看"));
    let right=stamp("街角公园　·　"+(park?"已开放":"布置"))+h("广场"+where);
    if(park)right+=row("开放日","第 "+park.opened+" 天")+row("木作",park.local?"镇里出品":"外购")+
      row("累计恢复体力",park.rests+" 人次")+muted("每位邻居每天计一次。想见见大家，晚饭后去看看吧。");
    else right+=group(a.minor("garden:north","北侧",side==="north")+a.minor("garden:south","南侧",side==="south"))+
      row("花架与园艺费",g.base+" G")+row("库存家具",d.stock.chair+" 件")+
      p("用镇里做的家具更省钱。选好出资方式就会扣款，花园随即开放。")+
      btn("park:"+side+":local","用 "+g.chairs+" 件家具布置　"+g.base+" G",d.stock.chair<g.chairs||t.accounts.treasury<g.base)+
      btn("park:"+side+":buy","一并采购长椅　"+g.turnkey+" G",t.accounts.treasury<g.turnkey,true);
    return [left,right];
  }
  function build(t,a){
    const {village:v,development:d}=t;
    if(cursor.build==="park")return garden(t,a);
    const groups={...v.paths,fun:["cafe","arcade"]};
    let key=cursor.build||v.consider||v.proposals[0]?.key||"farm";
    const groupOf=k=>Object.keys(groups).find(id=>groups[id].includes(k));
    category=category||groupOf(key)||v.focus;
    if(!groups[category].includes(key))key=groups[category][0];
    cursor.build=key;
    const b=d.plans[key],offer=v.offers[key],firm=v.firms[key],ready=has(t,key),cost=b.build;
    let left=stamp("营建　·　镇库 "+a.fmt(t.accounts.treasury)+" G")+h("在这里，建点什么？")+
      html(titles,(id,title)=>a.minor("category:"+id,title,category===id))+
      groups[category].map(k=>{
        const spec=d.plans[k],mark=d.project.key===k?"施工中":has(t,k)?"已开设":v.offers[k]?"有合伙人":a.fmt(spec.build)+" G";
        return strip("open:build:"+k,building(k),spec.name,"木 "+spec.wood+"　石 "+spec.stone+"　"+t.land.footprints[k].join(" × "),mark,key===k);
      }).join("")+sub("公共设施与道路")+group(a.minor("open:build:park","街角公园")+a.minor("site:buy_land","购地")+a.minor("site:pave","铺路")+a.minor("map","查看全镇"));
    if(!d.project.key)left+=muted("门口能走到广场就能建。点「找空地」换一块，拖动地图看四周，按 R 转向。");
    let right=stamp(titles[category]+"　·　"+(firm?"居民经营":ready?"已落成":"选址前"))+
      `<div class="feature">${building(key)}<div>${h(b.name)}<small>${t.land.footprints[key].join(" × ")} 格　·　施工 ${b.work} 分钟</small></div></div>`+p(notes[key]);
    if(ready){
      right+=row("经营",firm?t.residents[firm.owner].name:"镇营")+
        (firm?row("累计销售",a.fmt(firm.sales)+" G")+row("已缴税",firm.tax+" G"):"");
      if(d.jobs[key])right+=btn("open:work:"+key,"查看生产");
      else if(key==="market"||key==="warehouse")right+=btn("open:work:trade","去看订单");
      else right+=btn("manage:"+key,category==="arts"?"安排节目":"管理店铺");
    }else if(d.project.key){
      right+=box(project(t,a))+muted("等这次工程结束后，就能给下一处选址。");
    }else{
      right+=row("镇营建设费",a.fmt(cost)+" G")+row("木材　现存 "+d.stock.wood,"需要 "+b.wood)+row("石料　现存 "+d.stock.stone,"需要 "+b.stone);
      if(offer){
        const n=t.residents[offer.owner].name;
        right+=box(sub(n+"想开一家店")+row("自筹",offer.capital+" G")+row("申请补助",offer.grant+" G")+
          muted("镇里付工钱。每笔销售留 "+offer.supply_rate+"% 补材料，按销售额缴税 "+offer.tax_rate+"%（至少 1 G），其余归店主。")+
          btn("offer:"+key,"合伙选址　"+offer.grant+" G",offer.grant>t.accounts.treasury,true));
      }
      if(t.plans[key]?.petition?.status==="deferred")right+=btn("manage:"+key,"重新审议提案");
      else right+=group(btn("site:"+key,offer?"镇营选址　"+cost+" G":"去地图选址",cost>t.accounts.treasury));
      const missing=b.wood>d.stock.wood||b.stone>d.stock.stone;
      if(missing)right+=muted("可以先选址。开工前需凑齐木石，自由接活的邻居会帮忙备料。");
      if(["bakery","furniture"].includes(key)&&!offer&&!firm)
        right+=muted("先建"+d.plans[v.shops[key][0]].name+"，有积蓄的居民就能申请合伙开店。");
    }
    if(key==="hut"&&d.huts.length)right+=btn("manage:home","安置住户");
    if(!d.project.key && (ready||key==="hut"&&d.huts.length)){
      right+=sub("搬迁与改名")+muted("搬迁保持门向、室内陈设和住户不变；改名会同步更新地图招牌与门牌。");
      const street=state.snap?.spaces?.find(s=>s.space_id===t.realm_id) || state.snap?.space;
      const bName=(sid,fallback)=>street?.buildings?.find(x=>x.interior_space_id===sid)?.name || fallback;
      right+=key==="hut"
        ? group(d.huts.map((sid,i)=>a.minor("move:hut:"+i,"迁 "+bName(sid,"木屋 "+(i+1)))+a.minor("rename:hut:"+i,"改名")).join(""))
        : group(btn("move:"+key,"为"+bName(t.realm_id+"_"+key,b.name)+"另选新址")+a.minor("rename:"+key,"改名"));
    }
    return [left,right];
  }

  function bedReport(name,bed,minute){
    if(!bed)return "";
    const count={"待收":0,"待浇":0,"待播":0,"待翻":0,"生长":0};
    let first=Infinity;
    for(const cell of bed.cells){
      if(cell.stage==="wet"&&cell.ripe>minute){
        count["生长"]++;
        first=Math.min(first,cell.ripe-minute);
      }else if(cell.stage==="wet")count["待收"]++;
      else if(cell.stage==="sown")count["待浇"]++;
      else if(cell.stage==="grass")count["待翻"]++;
      else count["待播"]++;
    }
    const status=entries(count).filter(([,n])=>n).map(([label,n])=>label+" "+n);
    if(first<Infinity)status.push("下批还需 "+first+" 分钟");
    return row(name,status.join(" · "));
  }
  function work(t,a){
    const {village:v,development:d}=t;
    let key=cursor.work||(d.project.key?"build":v.focus==="trade"?"trade":d.mayor||(d.jobs.garden&&!d.built.farm?"garden":"farm"));
    if(!spots[key])key="farm";
    const left=stamp("生产　·　每类上限 "+d.capacity+" 份")+h("仓库里的东西")+
      '<div class="census">'+html(d.goods,(k,s)=>row(s,d.stock[k]))+"</div>"+
      (d.project.key?project(t,a):"")+sub("从原料到成品")+
      [["farm","mill","bakery"],["wood","sawmill","furniture"],["stone","kitchen","trade"]].map(line=>
        group(line.map(k=>a.minor("open:work:"+k,v.work[k],k===key)).join(""))).join("")+
      group(["garden","haul"].filter(k=>d.jobs[k]).map(k=>a.minor("open:work:"+k,v.work[k],k===key)).join(""))+
      sub("排练与售票")+group(a.minor("open:build:studio","创作工坊")+a.minor("open:build:hall","星光剧场")+a.minor("manage:arts","节目单"));
    const plan=d.plans[key], recipe=d.recipes[key], task=d.tasks[d.player];
    const enabled=key==="build"?!!d.project.key:!!d.jobs[key], output=recipe?.[2]||({farm:"grain",kitchen:"meal"})[key];
    const workers=entries(d.roles).filter(([id,job])=>job===key&&!d.site_workers[id]?.job).map(([id])=>t.residents[id]?.name).filter(Boolean);
    let right=stamp("镇长　·　"+d.activity)+`<div class="feature">${plan?building(key):a.icon(spots[key])}
      <div>${h(plan?.name||v.work[key])}<small>${esc(workers.join("、")||"可由镇长或邻居接手")}</small></div></div>`;
    if(key==="trade"){
      right+=row("今日交付",d.sold.length+" 单 · 自主目标 "+(v.autonomy&&v.exports?v.delivery_goal:0)+" 单")+
        muted("06:00–21:00，每种每天一单。点选优先货品。达到目标后仍可亲送，或安排固定送货员。");
      right+=html(d.contracts,(item,[n,m])=>{
        const lock=!d.built.market&&!["wood","stone"].includes(item);
        const sold=d.sold.includes(item);
        return strip(lock?"open:build:market":sold?"open:money":"order:"+item,"",d.goods[item]+" × "+n,
          "库存 "+d.stock[item]+(item===v.priority_order?" · 优先送":""),sold?"已交付":lock?"需贸易站":m+" G",item===d.export);
      });
    }else{
      if(key==="build"&&enabled){
        const z=d.project,b=d.plans[z.key],ready=z.delivered.wood===b.wood&&z.delivered.stone===b.stone;
        right+=p(ready?"材料已齐，直接到"+b.name+"门前施工。":"跟随金色箭头，到点自动取料、卸料。")+
          btn("worksite","安排"+b.name+"施工");
        for(const aid of z.helpers||[])right+=row(t.residents[aid].name,d.site_workers[aid].status);
      }else{
        right+=p(scenes[key]||notes[key]);
        if(t.outdoors && (key==="garden"||key==="farm")){
          const beds=t.outdoors.beds,now=t.clock.minute;
          right+=key==="garden"?bedReport("小田",beds.garden,now):
            bedReport("北畦",beds.farm,now)+bedReport("南畦",beds.south,now);
        }
        if(d.workplaces[key]){
          const step=d.workplaces[key];
          if(t.outdoors){
            const route=({wood:"forest",stone:"quarry"})[key]||key;
            const label=({wood:"林场",stone:"采石场",haul:"物资",farm:"北畦",garden:"小田"})[key]||plan?.name;
            if(key!=="haul"||step.spot)right+=group(a.minor("route:"+route,"指路到"+label)+
              (key==="farm"&&t.outdoors.beds.south?a.minor("route:south","指路到南畦"):""));
          }
          right+=btn("worksite:"+key,"安排一次"+(step.label||v.work[key]));
          if(step.kind==="wait")right+=muted(step.text);
          for(const [aid,w] of entries(d.site_workers))if(w.job===key)right+=row(t.residents[aid].name,w.status);
        }
      }
      if(!enabled&&plan)right+=btn("open:build:"+key,"去建"+plan.name);
      if(output){
        if(recipe)right+=row("加工一批",recipe[4]+" 分钟");
        if(key==="farm" && d.built.farm && !t.outdoors)right+=row("麦田",d.crop?(d.ready?"还有 "+d.ready+" 分钟":"等待收割"):"准备播种");
        right+=group(`<label>${d.goods[output]}目标　<input class="qty" type="number" aria-label="库存目标" min="0" max="60" value="${d.goal[output]}"></label>`+a.minor("goal:"+output,"保存"));
        right+=muted("达到目标时暂停自动生产。亲手操作设备仍可做一批。");
      }
    }
    if(enabled){
      right+=sub("我也来帮忙")+group(btn("labor:"+key,"亲自"+v.work[key])+btn("auto:"+key,"自动前往",false,true));
    }
    if(d.mayor||task)right+=btn("stop","结束手上的活");
    right+=group(a.minor("open:people","长期岗位")+a.minor("rule:autonomy","自主接活 "+(v.autonomy?"开":"关"),v.autonomy));
    return [left,right];
  }
  function people(t,a){
    const {village:v,development:d}=t;
    const id=t.residents[cursor.people]?cursor.people:Object.keys(v.requests)[0]||v.friend||Object.keys(t.residents)[0];
    const r=t.residents[id];
    let left=stamp("邻里　·　"+Object.keys(t.residents).length+" 人 / "+d.beds+" 张床")+h("镇上的朋友")+
      html(t.residents,(aid,n)=>strip("open:people:"+aid,portrait(aid),n.name,n.activity,v.requests[aid]?"有便笺":d.site_workers[aid].job?v.work[d.site_workers[aid].job]+"委派":v.fixed.includes(aid)?"固定岗位":"",aid===id))+
      group(btn("manage:hire","招募邻居")+a.minor("manage:home","安排住房"))+sub("镇务方针")+
      html(v.focus_labels,(key,text)=>a.minor("focus:"+key,text,v.focus===key))+
      muted(({food:"先种麦做饭，有余粮就磨面、烤面包。",home:"多备木石，优先打家具，先给家里添置。",trade:"每天多接两单外贸，备料先顾手头的工程。",arts:"乐手提前收工排练，食堂为散场观众多留两份饭。"})[v.focus])+
      sub("交给大家决定")+html({autonomy:"接活",exports:"送货",music:"演出"},(k,label)=>a.minor("rule:"+k,label+" "+(v[k]?"开":"关"),v[k]))+
      muted((v.autonomy&&v.exports?"每日送满 "+v.delivery_goal+" 单后，邻居就会歇手。":"")+"开工、补助和招募都等你点头。");
    let right="";
    if(r){
      const profile=r.profile,req=v.requests[id],shop=Object.keys(t.plans).find(k=>t.plans[k].worker===id),worker=d.site_workers[id];
      const memories=v.memories[id]||[];
      right=stamp(profile.origin+"　·　"+profile.title)+`<div class="feature">${portrait(id)}<div>${h(r.name)}
        <small>${esc([profile.trait,profile.routine,profile.hobby].join(" · "))}</small></div></div>`+
        p((profile.fulfilled?"已经实现的愿望　":"想做的事　")+profile.dream)+
        (req?box(p(req.text)+btn("speak:"+id,"回复便笺")):"")+
        group(btn("speak:"+id,"说说话")+a.minor("profile:"+id,"个人档案")+a.minor("locate:"+id,"找一找"))+
        (shop?"":worker.job?
          row(worker.job==="build"?d.plans[d.project.key].name:v.work[worker.job],worker.status)+
            a.minor("uninvite:"+id+":"+worker.job,"取消委派"):
          group(btn("jobs:"+id,"安排工作")+(d.project.key?btn("choose:"+id,"派去"+d.plans[d.project.key].name+"施工"):"")))+
        row("和镇长的交情",v.bonds[id]||0)+row("体力 "+r.energy+"　饥饿 "+(r.hunger||0),"钱包 "+r.wallet+" G")+
        row(r.address+(r.furnished?" · 已添木椅":""),"舒适度 "+r.quality)+
        row("对小镇的满意度",d.satisfaction[id]+" / 100")+
        (r.last_visit_story?muted(r.last_visit_story):"")+
        group(entries(r.friends).filter(([aid,val])=>val>=2&&t.residents[aid]).slice(0,4)
          .map(([aid,val])=>a.minor("open:people:"+aid,(val>=4?"好友 · ":"相识 · ")+t.residents[aid].name)).join(""))+
        sub("长期岗位与休假");
      if(shop)right+=row(t.plans[shop].name,t.plans[shop].job)+btn("manage:"+shop,"安排换班");
      else right+=group(selectBox("安排岗位",{"":"自由接活",...d.jobs},d.roles[id]||"")+a.minor("duty:"+id,"指定岗位"))+
        group(`<label>时薪　<input type="number" class="qty" aria-label="每小时工资" value="${r.wage}" min="${r.source==="pack"?4:3}" max="10"> G</label>`+a.minor("wage:"+id,"调薪"))+
        group(a.minor("rest:"+id,"今天放假")+(v.fixed.includes(id)?a.minor("release:"+id,"恢复自主接活"):""));
      right+=sub("和镇长的回忆")+(memories.length?memories.slice().reverse().map(m=>p("第 "+m.day+" 天　"+m.text)).join(""):muted("还没有一起做过的事。去打个招呼吧。"));
    }else right=stamp("第一位邻居")+h("在桥头留一盏灯")+p("空床留给谁？从本地人和已导入的角色中挑一位，邀请对方来镇上住。")+btn("manage:hire","查看人选");
    return [left,right];
  }
  function moneyPage(t,a){
    const r=t.today,d=t.development,v=t.village,e=r.enterprises||{},show=r.arts||{},y=t.last;
    const g=n=>a.fmt(n||0)+" G";
    const left=stamp("镇库　·　第 "+r.day+" 天")+h(g(t.accounts.treasury))+
      row("清晨余额",g(r.opening))+row("今日变化",money(a,r.change))+row("外贸销售",g(r.exports))+
      row("本地零售",g(e.retail))+row("演出票与直播",g((show.ticket||0)+(show.stream||0)))+
      row("游客消费",g(r.tourism.income))+row("居民工钱",g(r.payroll))+row("建设",g(r.construction))+
      row("土地与道路",g(r.planning))+row("尚欠",g(r.debt))+group(btn("report","逐笔查账")+a.minor("open:work:trade","看订单"))+
      (y?.day?sub("昨日收支")+row("第 "+y.day+" 天",money(a,y.change)):"")+muted("销售按全额记录。招商分成、工资和未结账款会影响实际余额。");
    const right=stamp("居民经营　·　今日")+h("镇上的生意")+row("批准的补助",g(e.grant))+row("付给店主",g(e.proceeds))+row("收取营业税",g(e.tax))+
        html(v.firms,(k,f)=>box(sub(t.residents[f.owner].name+"的"+d.plans[k].name)+row("累计销售",g(f.sales))+
          row("累计税收",g(f.tax))+row("店主净得",g(f.owner_income))))+
        (entries(v.offers).length?sub("待商量的开店申请")+html(v.offers,(k,o)=>strip("open:build:"+k,building(k),d.plans[k].name,
          t.residents[o.owner].name+"出资 "+o.capital+" G","补助 "+o.grant+" G")):!entries(v.firms).length?muted("先建磨坊或锯木坊，积蓄够的邻居会带着自己的钱来商量开店。"):"")+
        sub("小镇日历")+row(t.outings.theme,t.outings.season+"季")+group(a.minor("history","节庆与游客")+a.minor("manage:arts","排练与演出"));
    return [left,right];
  }
  function draw(t,page,a){
    const [left,right]=({today,build,work,people,money:moneyPage})[page](t,a);
    return `<nav class="tabs">${html(tabs,(k,[art,title])=>`<button data-life="open:${k}" aria-pressed="${page===k}">${a.icon(art,art==="coin"?16:24)}${title}</button>`)}${a.exit}</nav>
      <div class="book"><section class="leaf">${left}</section><section class="leaf">${right}</section></div>`;
  }

  async function act(t,value,{open,close,hint,call,ui,focus}){
    const [op,id]=value.split(":"),v=t.village;
    if(op==="garden"){
      cursor.park=id;
      return open("build","park");
    }
    if(op==="park"||op==="gardenView"){
      if(op==="park" && !await call("park",{side:id,local:value.endsWith(":local")}))return;
      close();
      if(state.windowSpaceId!==t.realm_id)await enterWorld(t.realm_id);
      if(state.uiMode!=="play")setUiMode("play");
      ValleyPlan.view("life",{x:63.5,y:id==="north"?45:50});
      hint(op==="park"?"街角公园开放了，来坐一会儿吧。":(id==="north"?"北":"南")+"侧花园的位置。按 J 从营建页返回。");
      return;
    }
    if(op==="category"){
      category=id;return open("build");
    }
    if(op==="report"){close();return CafeUI.report(t.today.day);}
    if(op==="history"){close();return TownJournal.open(t);}
    if(op==="profile"){close();return TownProfiles.show(t,id);}
    if(op==="manage"){close();return CafeUI.manage(id);}
    if(op==="map"||op==="locate"){
      close();
      const person=state.snap.actors.find(x=>x.actor_id===id);
      const street=state.snap.spaces.find(x=>x.space_id===t.realm_id);
      const house=person&&street?.buildings?.find(b=>b.interior_space_id===person.space_id);
      if(state.windowSpaceId!==t.realm_id)await enterWorld(t.realm_id);
      if(state.uiMode!=="play")setUiMode("play");
      if(op==="map")return ValleyPlan.view("plan");
      if(!person)return hint("暂时没找到这位邻居。");
      ValleyPlan.view("life",house?{x:house.door_x,y:house.door_y}:person);
      return hint(t.residents[id].name+" · "+(house?house.name+"　":"")+t.residents[id].activity);
    }
    if(op==="rename"){
      const sid=id==="hut"?t.development.huts[Number(value.split(":")[2])]:t.realm_id+"_"+id;
      const street=state.snap?.spaces?.find(s=>s.space_id===t.realm_id) || state.snap?.space;
      const target=street?.buildings?.find(b=>b.interior_space_id===sid);
      if(!target || typeof openRenameBuildingModal!=="function")return;
      close();
      return openRenameBuildingModal(target, { tycoon: true });
    }
    if(op==="move"){
      const sid=id==="hut"?t.development.huts[Number(value.split(":")[2])]:t.realm_id+"_"+id;
      if(!sid)return;
      close();
      return ValleyPlan.begin(id,false,null,sid);
    }
    if(op==="site"||op==="offer"){
      close();
      return ValleyPlan.begin(id,false,op==="offer"?v.offers[id]:null);
    }
    if(op==="labor"||op==="auto"||op==="stop"){
      const manual=op==="labor";
      if(!await call("mayor",{facility:id||"",manual,focus:focus||""}))return;
      if(!t.clock.speed && id)await call("speed",{speed:1});
      close();
      if(id && manual!==(state.uiMode==="roam"))setUiMode(manual?"roam":"play");
      if(manual)TownLife.frame();
      if(id)hint(manual?(id==="build"||t.development.workplaces[id]?"跟随金色箭头，到点自动交接，干活时按 E 加快。":"跟着金色箭头走，靠近后按 E 可以加快进度。"):"镇长已出发，手帐中可随时调整。");
      return;
    }
    const number=()=>Number(ui(".leaf+.leaf input.qty").value);
    if(op==="goal")return call("production",{item:id,goal:number()});
    if(op==="order")return call("production",{item:id});
    if(op==="focus")return call("policy",{focus:id});
    if(op==="rule")return call("policy",{rule:id,enabled:!v[id]});
    if(op==="wage")return call("wage",{resident:id,amount:number()});
    if(op==="duty")return call("duties",{resident:id,facility:ui("select[data-pick]").value});
    if(op==="release"||op==="rest")return call(op,{resident:id});
  }
  return {draw,select,act,reset};
})();
