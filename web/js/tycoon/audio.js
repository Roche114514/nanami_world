/* One player per visible front end. Simulation events are read once by sequence number. */
window.TownAudio=(()=>{
  const titles={willow:"柳湾 · Willow Bend"};
  const key="nanami_world_town_bgm", rangeKey=key+"_vol", effectsKey="nanami_world_effects_vol";
  const bounded=n=>Math.min(1,Math.max(0,Number(n)||0));
  const pref=(id,def)=>localStorage.getItem(id)==null?def:bounded(localStorage.getItem(id));
  let enabled=(localStorage.getItem(key)??localStorage.getItem("nanami_world_sound"))!=="0";
  let volume=pref(rangeKey,.42), fx=pref(effectsKey,.85);
  let context,lowpass,main,voice,request,info,desired="",entered=false,starts=0;
  let unlocked=false,other=false,hidden=document.hidden,failed="",held=false,retryAt=0;
  let timer=0,lastMinute=0,lastSerial=0,lastEffect=-Infinity,role="",effectCount=0,lastCue="";
  const inactive=()=>!unlocked||!info||hidden||document.hidden||other;
  const canPlay=()=>!inactive()&&enabled&&volume>0;
  const dayPart=t=>t<360||t>=1260?"night":t<540?"morning":t<900?"day":t<1080?"afternoon":"dusk";
  function where(){
    const s=window.state?.snap;
    if(!s||s.tycoon?.realm_id!==info?.realm_id)return "";
    const sid=window.TownRooms?.selection(s)?.focus?.interior_space_id||s.space.space_id;
    const k=sid?.slice(info.realm_id.length+1);
    return info.mode==="town"?k||"":"cafe";
  }
  function screen(){
    const b=document.getElementById("btn-town-bgm");
    if(!b)return;
    b.hidden=!info;
    if(!info)return;
    const on=enabled&&volume>0;
    const text=!on?"已关闭":other?"另一窗口正在播放":!unlocked?"点击页面开始播放":
      failed===desired?"音频暂时不可用":titles[voice?.name||desired]||"准备播放";
    b.title="经营配乐 · "+text+"　"+(on&&!other?"点击静音":"点击启用");
    b.setAttribute("aria-label",b.title);
    b.setAttribute("aria-pressed",String(on&&!other));
    b.classList.toggle("eye-on",on&&!other);
    b.textContent=on&&!other?"♫":"♩";
  }
  function claim(){
    if(held||inactive())return;
    held=true;
    window.MenuBGM?.claimTown();
  }
  function release(){
    if(held)window.MenuBGM?.releaseTown();
    held=false;
  }
  function bus(){
    if(context)return context;
    const C=window.AudioContext||window.webkitAudioContext;
    if(!C)return null;
    try{
      context=new C({sampleRate:32000});
      lowpass=context.createBiquadFilter();
      lowpass.type="lowpass";lowpass.Q.value=-.4;
      main=context.createGain();
      main.gain.value=0;
      lowpass.connect(main).connect(context.destination);
      return context;
    }catch{context=null;return null}
  }
  function color(){
    if(!context)return;
    const rain=info?.outings?.weather==="rain"||window.state?.snap?.weather?.current==="rain";
    const night=dayPart((info?.clock.minute||0)%1440)==="night";
    const cutoff=({cafe:6100,kitchen:7000,arcade:13600,home:5500,hall:14000})[role]||(role?7000:14000);
    lowpass.frequency.setTargetAtTime(Math.min(rain?7800:night?9300:15000,cutoff),context.currentTime,1.15);
    const boost=role==="hall"?1.08:(role?.startsWith("hut")||role==="home") ? .71 : role ? .88 : 1;
    main.gain.setTargetAtTime(canPlay()?volume*boost*(night ? .87 : 1):0,context.currentTime,.28);
  }
  function fade(v,seconds){
    if(!v)return;
    const now=context.currentTime;
    const level=v.gain.gain;
    if(level.cancelAndHoldAtTime)level.cancelAndHoldAtTime(now);
    else {level.cancelScheduledValues(now);level.setValueAtTime(level.value,now);}
    level.linearRampToValueAtTime(0,now+seconds);
    v.source.stop(now+seconds+.01);
  }
  function start(name,buffer){
    const source=context.createBufferSource(), gain=context.createGain(),now=context.currentTime;
    source.buffer=buffer;
    source.loop=true;
    source.loopStart=0;
    source.loopEnd=buffer.duration;
    source.connect(gain).connect(lowpass);
    source.onended=()=>{source.disconnect(); gain.disconnect();};
    const duration=.52;
    gain.gain.setValueAtTime(0,now);
    gain.gain.linearRampToValueAtTime(1,now+duration);
    voice={name,source,gain};
    color();
    source.start();
    starts++;
    screen();
  }
  function abort(){
    if(request){request.abort(); request=null;}
  }
  async function load(name){
    abort();
    const job=request=new AbortController();
    try{
      const response=await fetch("assets/town/"+name+".mp3?v=cec0ac2b",{signal:job.signal,cache:"force-cache"});
      if(!response.ok)throw new Error("音频 "+response.status);
      const buffer=await context.decodeAudioData(await response.arrayBuffer());
      if(job!==request||name!==desired||!canPlay())return;
      failed="";
      start(name,buffer);
    }catch(err){
      if(job!==request||job.signal.aborted)return;
      failed=name;
      retryAt=performance.now()+15000;
      screen();
      console.warn("经营配乐未能加载",name,err.message);
    }finally{if(request===job)request=null;}
  }
  function play(){
    screen();
    if(!canPlay()){
      abort();
      if(context){
        main.gain.setTargetAtTime(0,context.currentTime,.035);
        clearTimeout(timer);
        if(hidden||document.hidden){void context.suspend().catch(()=>{});}
        else timer=setTimeout(()=>{if(!canPlay())void context.suspend().catch(()=>{});},210);
      }
      return;
    }
    claim();
    clearTimeout(timer);
    if(!bus())return;
    if(context.state!=="running")void context.resume().catch(()=>{});
    color();
    if(voice?.name===desired || request || !desired)return;
    if(failed!==desired||performance.now()>=retryAt)void load(desired);
  }
  function unlock(){
    const resume=!unlocked||other||context?.state==="suspended";
    unlocked=true;
    if(!info||hidden)return;
    other=false;
    claim();
    if(resume)play();
  }
  function pageHidden(value){
    hidden=!!value;
    if(hidden)release();
    else if(document.hasFocus())other=false;
    play();
  }
  function leave(){
    if(!info)return;
    info=null;desired="";role="";other=false;entered=false;lastSerial=lastMinute=0;
    release();
    if(voice){fade(voice,.18);voice=null;}
    play();
  }
  function yieldToPeer(){
    if(!info)return;
    other=true;held=false;
    play();
    window.SoundFX?.silence();
  }
  function resumeIfFocused(){
    if(other&&info&&document.hasFocus()){other=false;play();}
  }
  function set(prefs){
    if("enabled" in prefs){
      enabled=!!prefs.enabled;
      if(enabled&&!volume)volume=.42;
      failed="";
    }
    if("volume" in prefs){volume=bounded(prefs.volume);enabled=volume>0;}
    if("effects" in prefs){
      fx=bounded(prefs.effects);
      window.SoundFX?.setVolume(fx);
      localStorage.setItem(effectsKey,String(fx));
    }
    if("enabled" in prefs||"volume" in prefs){
      localStorage.setItem(key,enabled?"1":"0");
      localStorage.setItem(rangeKey,String(volume));
      other=false;
    }
    play();
  }
  function settings(){
    return {enabled,volume,effects:fx,now:voice?.name||"",target:desired,title:titles[desired],
      role,playing:!!(canPlay()&&voice&&context?.state==="running"),yielded:other,
      duration:voice?.source.buffer?.duration||0,starts,failed,effectCount,lastCue};
  }
  // A note is [Hz, seconds, level, delay, target Hz, waveform]. Filtered noise handles impacts.
  const bell=(notes,gap=.085,level=.04,len=.31,wave="sine")=>notes.map((f,i)=>
    [f,len,level*(1-i*.045),gap*i,f,wave]);
  const tap=(f,end,level=.052,ms=.16,at=0)=>[f,ms,level,at,end,"triangle"];
  const noise=(f,duration=.12,amp=.043,at=0)=>[f,duration,amp,at,f,"air"];
  const cues={
    paper:[noise(1600,.11),noise(820,.14,.03,.074)],
    pick:[tap(320,260,.028,.075),noise(1110,.041,.017)],
    speed:[tap(380,670,.033,.1)], pause:[tap(560,320,.033,.1)],
    approve:[noise(410),tap(224,105,.072),...bell([523,659],.08,.032)],
    error:[tap(270,190),tap(218,136,.041,.2,.115)],
    site:[noise(570,.17,.071),tap(146,98,.075),tap(278,193,.033,.17,.12)],
    wood:[tap(182,100,.057),noise(560,.1,.05),tap(280,160,.042,.12,.1)],
    stone:[noise(2700,.086,.054),tap(743,490,.026,.21),tap(498,440,.02,.18,.091)],
    crop:[noise(1740,.23,.03),noise(2100,.21,.022,.17),tap(240,148,.022,.07,.24)],
    sow:[noise(840,.19,.037),tap(160,91,.042,.14),noise(1870,.21,.023,.2)],
    water:[noise(1290,.42,.037),noise(730,.23,.025,.26),tap(382,624,.018,.09,.19)],
    draw:[tap(168,80,.046,.17),noise(525,.33,.046,.15),tap(520,732,.014,.087,.32)],
    cook:[noise(2900,.43,.028),tap(760,560,.032,.15,.11),tap(500,340,.021,.2,.24)],
    built:[tap(170,82,.07),noise(760,.21),...bell([392,523,659,784],.086,.05,.45,"triangle")],
    upgrade:[...bell([392,494,587,784,988],.071,.043,.44,"triangle"),noise(3500,.31,.028,.18)],
    home:[...bell([440,554,659,554],.13,.042,.46),noise(480,.21,.032)],
    post:[tap(275,180),...bell([493.88,659.26],.095,.031)],
    gift:bell([494,740,988],.077,.037,.5),
    friend:bell([659,587,784],.127,.035,.36),
    sale:[tap(1150,840,.018,.075),noise(2700,.055,.021,.03)],
    game:[tap(380,760,.033,.13),...bell([784,1047,1319],.055,.019,.16,"square")],
    meal:[noise(1680,.066,.024),tap(606,460,.019,.1,.085)],
    export:[noise(550,.18),tap(196,133),tap(237,150,.036,.16,.14)],
    lost:[tap(320,197,.036,.235),noise(910,.115,.015,.025)],
    arrival:[tap(252,325,.036,.24),tap(335,392,.031,.3,.12)],
    invite:[noise(1320,.19),...bell([392,587,698],.095,.035,.28)],
    festival:bell([392,494,659,784,659,988],.095,.042,.36,"triangle"),
    rehearsal:bell([330,494,659],.115,.04,.42),
    stream:[tap(288,604,.03,.15),tap(604,720,.035,.16,.125)],
    concert:[...bell([523,659,784,1046],.13,.046,.47),noise(1640,.61,.039,.28)],
    badges:[tap(260,137,.046,.11),...bell([880,1319],.091,.036,.36)],
    report:[noise(1150,.1),noise(2100,.17,.024,.086)],
    dawn:[noise(550,.42,.02),...bell([392,523],.135,.02,.4)],
    door:[tap(174,90,.033,.18),noise(495,.13,.031,.015),tap(278,142,.029,.14,.135)],
    repair:[tap(219,102,.054),noise(1680,.08,.045),tap(213,95,.043,.1,.13)]
  };
  function playCue(name,minGap=140){
    const now=performance.now();
    if(inactive()||!fx||!cues[name]||!window.state?.soundEnabled||now-lastEffect<minGap)return;
    if(window.SoundFX?.town(cues[name])){
      lastCue=name;effectCount++;lastEffect=now;
    }
  }
  function storyCue(row){
    if(row.kind==="retail")return "sale";
    if(row.kind==="venture")return "paper";
    if(row.kind==="sale")return row.key==="arcade"?"game":"sale";
    if(row.kind==="gather")return ({grain:"crop",meal:"cook",flour:"paper",bread:"cook",board:"wood",chair:"repair"})[row.key]||row.key;
    return ({welcome:"home",profile:"pick",dream:"gift",programme:"invite",practice:"rehearsal",
      meeting:"approve",merch:"badges",assemble:"rehearsal",stopped:"lost"})[row.kind]||row.kind;
  }
  function command(op,params,ok){
    if(!ok)return playCue("error",0);
    const chore={sow:"sow",soup:"cook",draw:"draw",water:"water",harvest:"crop"};
    const name={speed:params?.speed?"speed":"pause",next_day:"dawn",advance:"speed",shipment:"wood",
      field_action:chore[params?.verb]||({fill:"draw",till:"sow",buy:"sale"})[params?.verb],
      gather_node:params?.verb==="replant"?"sow":params?.sound==="stone"?"stone":"wood",
      cargo:"pick",workshop:"repair",start_work:"pick",
      rest_here:params?.duration==="dawn"?"dawn":"paper",
      use_spot:({bucket:"draw",bundle:"wood",porridge:"cook",flowers:"water",lantern:"pick"})[params?.verb],
      camp:chore[params?.choice]||"pick",tend:chore[params?.chore],handover:"paper",assist:chore[params?.chore]||"repair",
      duties:"post",wage:"approve",buy_land:"approve",pave:"stone",renovate:"repair",
      park:"home",move_lot:"repair",fireside:"paper",relocate:"home",production:"pick",defer:"paper",resume:"pick",mayor:({build:"repair",wood:"wood",stone:"stone",
      kitchen:"cook",farm:"crop"})[params?.facility]||"pick"}[op];
    if(name)playCue(name,230);
  }
  function sync(t){
    if(!t)return leave();
    if(info&&info.realm_id!==t.realm_id)leave();
    info=t;
    // One continuous take. At 8x an entire morning can go by in one phrase.
    desired="willow";
    const now=t.clock.minute;
    const c=t.development?.council;
    const loc=where();
    if(!other&&window.state?.soundEnabled&&fx>0)claim();
    if(entered){
      const fresh=(c?.stories||[]).filter(r=>r.id>lastSerial && cues[storyCue(r)]);
      const milestone=fresh.filter(r=>r.first||["dream","concert","festival","built","upgrade"].includes(r.kind)).at(-1);
      const fast=t.clock.speed===8||now-lastMinute>60;
      const hit=milestone||(!fast&&fresh.at(-1));
      if(loc!==role)playCue("door",120);
      else if(hit)playCue(storyCue(hit),milestone?1000:2500);
    }
    entered=true;
    lastSerial=c?.serial||0;lastMinute=now;
    role=loc;
    play();
  }
  function init(){
    const button=document.getElementById("btn-town-bgm");
    button.onclick=()=>set({enabled:!(enabled&&volume>0)});
    for(const event of ["keydown","pointerdown"])window.addEventListener(event,unlock,{capture:true});
    document.addEventListener("click",e=>{
      if(!info)return;
      const b=e.target.closest?.("button");
      if(!b)return;
      if(b.dataset.life?.startsWith("open:")||b.dataset.life?.startsWith("tab:"))playCue("paper");
      else if(b.dataset.op==="report"||b.dataset.tg==="report")playCue("report");
      else if(b.matches("[data-agenda],[data-journal],[data-work=tab],[data-op=guide],[data-op=people],[data-op=journal],[data-op=panel],[data-site],[data-op=arts]"))playCue("paper");
    },true);
    window.addEventListener("storage",e=>{
      if(e.key===rangeKey)volume=pref(rangeKey,.42);
      else if(e.key===key)enabled=e.newValue!=="0";
      else if(e.key===effectsKey){fx=pref(effectsKey,.85);window.SoundFX?.setVolume(fx);}
      else if(e.key==="nanami_world_sound"){
        window.state.soundEnabled=e.newValue!=="0";
        window.syncSoundBtn?.();
        if(!window.state.soundEnabled)window.SoundFX?.silence();
      }else return;
      play();
    });
  }
  return {init,sync,leave,pageHidden,command,set,settings,where,dayPart,unlock,yieldToPeer,resumeIfFocused,
    effectsVolume:()=>fx,blocksEffects:()=>!!info&&other};
})();
