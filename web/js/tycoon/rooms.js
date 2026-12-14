/* Ground floors retain their own simulation coordinates. Only the view
 * composes them with the street. Actions, hit testing and paths remain local. */
window.TownRooms = (() => {
  let realm="", selected="", all=false, down=null;
  const canvas=document.getElementById("world-canvas");
  const indexes=new WeakMap();
  const contains=(b,x,y)=>x>=b.x && y>=b.y && x<b.x+b.w && y<b.y+b.h;

  function map(s) {
    if(!s?.street_view)return null;
    if(indexes.has(s))return indexes.get(s);
    const rid=s.tycoon.realm_id;
    const spaces=new Map(s.spaces.map(p=>[p.space_id,p]));
    spaces.set(s.space.space_id,s.space);
    const street=spaces.get(rid);
    if(!street)return null;
    const lots=new Map(street.buildings.map(b=>[b.interior_space_id,b]));
    const current=lots.get(s.space.space_id);
    if(!current && s.space.space_id!==rid)return null;
    const blockers=new Set((s.street_view.roam?.blocks||[]).map(([x,y])=>y*s.space.width+x));
    const index={rid,street,lots,spaces,current,blockers};
    indexes.set(s,index);
    return index;
  }

  // Keep the immutable street sprites with the snapshot that supplied them.
  // A directly opened interior has only the small render-only outdoor subset.
  function cache(s) {
    const view=map(s);
    if(!view)return null;
    const actor_art=Object.fromEntries((s.actors||[]).filter(a=>a.art_rev).map(a=>[a.actor_id,a.art_rev]));
    return {realm_id:view.rid,layout:s.street_view.layout,street:!view.current || !!view.exterior,actor_art};
  }

  function hydrate(base,frame) {
    const view=map(base);
    if(!view || frame.realm_space_id!==view.rid || !frame.street_view?.layout ||
       frame.street_view.layout!==base.street_view.layout)return null;
    const exterior=view.current?view.exterior:base.entities;
    const updates=new Map(frame.spaces.map(p=>[p.space_id,p]));
    const spaces=base.spaces.map(p=>updates.has(p.space_id)?{...view.spaces.get(p.space_id),...updates.get(p.space_id)}:p);
    const space=spaces.find(p=>p.space_id===frame.active_space_id);
    if(!space || !updates.has(space.space_id))return null;
    const entities=[];
    const sources=new Map((exterior||base.street_view.outdoors).map(e=>[e.entity_id,e]));
    for(const change of frame.entities) {
      if(!change.street_ref){entities.push(change);continue;}
      if(!exterior)return null;
      const original=sources.get(change.entity_id);
      if(!original)return null;
      const {street_ref,...fields}=change;
      entities.push({...original,...fields});
    }
    const actors=base.actors.filter(a=>!updates.has(a.space_id));
    const portraits=new Map(base.actors.map(a=>[a.actor_id,a]));
    for(const row of frame.actors){
      if(!row.art_ref){actors.push(row);continue;}
      const match=portraits.get(row.actor_id);
      if(!match || row.art_ref!==match.art_rev || !match.active_sprite)return null;
      const {art_ref,...fields}=row;
      const {appearance,sprite,active_sprite,art_rev}=match;
      actors.push({...fields,appearance,sprite,active_sprite,art_rev});
    }
    const street_view={...frame.street_view};
    if(space.space_id!==view.rid) {
      const outdoors=[];
      for(const patch of street_view.outdoors) {
        const original=sources.get(patch.entity_id);
        if(!original)return null;
        // Project only artwork. The frame supplies current positions and
        // switches. Inventories, notes and inspection details stay local.
        const {space_id,name,blueprint_id,footprint,sprite,tags}=original;
        outdoors.push({space_id,name,blueprint_id,footprint,sprite,tags,...patch});
      }
      street_view.outdoors=outdoors;
    }
    const result={...base,...frame,actors,entities,spaces,space,street_view,street_only:!!frame.street_only};
    const next=map(result);
    if(!next)return null;
    if(next.current)next.exterior=exterior;
    return result;
  }

  function selection(s=state.snap) {
    const index=map(s);
    if(!index)return null;
    if(realm!==index.rid){realm=index.rid;selected="";all=false;}
    const {current,lots}=index;
    return {all,current,focus:current||lots.get(selected)};
  }

  function localCell(s,px,py) {
    const view=map(s);
    const point=projectedCellAt(view?.street||s.space,px,py);
    const b=view?.current;
    return b?{x:point.x-b.x,y:point.y-b.y}:point;
  }

  function worldCell(s,pos) {
    const b=map(s)?.current;
    return pos && b ? {x:pos.x+b.x,y:pos.y+b.y}:pos;
  }

  function foyer(b,player) {
    if(!player)return null;
    const {x,y}=player;
    const dx=x-b.door_x,dy=y-b.door_y;
    const [u,v]=({south:[0,1],north:[0,-1],east:[1,0],west:[-1,0]})[b.entrance_side];
    const along=dx*u+dy*v;
    if(along<-.3 || along>1.85 || Math.abs(dx*v-dy*u)>1.25)return null;
    return {x:b.door_x-(u>0?2:u<0?0:1),y:b.door_y-(v>0?2:v<0?0:1),w:3,h:3};
  }

  function project(s) {
    const index=map(s);
    if(!index)return s;
    const {rid,street,current,lots,spaces}=index;
    const {focus}=selection(s);
    const inspect=state.uiMode==="play" && !window.ValleyPlan?.active();
    const roam=state.uiMode==="roam";
    const player=roam && !current && (ROAM_POS.active && ROAM_POS.sid===rid?
        ROAM_POS:s.actors.find(a=>a.actor_id===state.playerId && a.space_id===rid));
    const entities=[...(current?s.street_view.outdoors:s.entities)];
    const layers=[],opened=new Map();
    for(const [sid,b] of lots) {
      const plan=s.street_view.rooms[sid], room=spaces.get(sid);
      if(!plan || !room)continue;
      const full=b===current || (inspect && (all || b===focus));
      // A canvas flap is not a lobby. In the village only entering (or
      // an explicit roof inspection) reveals furniture and the floor.
      const cut=full||s.tycoon?.village||plan.kind==="camp"?null:foyer(b,player);
      if(!cut && !full)continue;
      layers.push({b,plan,room,cut});
      if(!full)continue;
      opened.set(sid,b);
      const add=(ent,fixture)=>entities.push({...ent,x:b.x+ent.x,y:b.y+ent.y,
        space_id:rid,_fixture:fixture,_floor:sid});
      if(b===current){
        const fixtures=new Map(plan.fixtures.map(f=>[f.entity_id,f]));
        for(const ent of s.entities){
          const f=fixtures.get(ent.entity_id);
          add(ent,f && ent.traits?.switchable ? {...f,traits:ent.traits} : f);
        }
      }else{
        for(const item of plan.fixtures)add(item,item);
      }
    }
    const actors=[];
    for(const a of s.actors) {
      if(a.space_id===rid)actors.push(a);
      const b=opened.get(a.space_id);
      if(b)actors.push({...a,x:a.x+b.x,y:a.y+b.y,space_id:rid,_local:a,_lot:b});
    }
    return {...s,space:street,actors,entities,roomLayers:layers,opened};
  }

  // Compare interpolated feet in street coordinates. The rear row of a 2×2
  // mattress otherwise sorts behind the bed even while walking on top of it.
  function layerMayor(items) {
    const mayor=items.find(item=>item.act?.is_player);
    if(!mayor)return;
    const {cx,cy}=mayor.st;
    for(const item of items) {
      const e=item.ent;
      if(e && (e._fixture?.design==="bed" || e.traits?.restable?.rest_mode==="sleep")) {
        if(cx+1>e.x && cx<e.x+item.fw && cy+1>e.y && cy<e.y+item.fh)
          mayor.yBottom=Math.max(mayor.yBottom,item.yBottom+.16);
      }else if(item.act && item!==mayor && Math.abs(cx-item.st.cx)<.6 && Math.abs(cy-item.st.cy)<.6) {
        // Keep the interaction in the prompt bar, without stacked nameplates.
        item.sharedTile=true;
        mayor.yBottom=Math.max(mayor.yBottom,item.yBottom+.01);
      }
    }
  }

  function threshold(s,e) {
    const dest=e.traits?.portal?.target_space_id;
    if(!dest || s.tycoon?.mode!=="town" || s.space.valley_seed==null)return false;
    if(e._floor)return dest===s.tycoon.realm_id;
    return s.space.buildings.some(b=>b.interior_space_id===dest && b.door_x===e.x && b.door_y===e.y);
  }

  function aperture(ctx,sp,b) {
    ctx.rect(b.x*TILE,tileTopY(sp,b.x,b.y),b.w*TILE,b.h*TILE);
  }
  function floors(ctx,s) {
    for(const {b,room,plan,cut} of s.roomLayers||[]) {
      ctx.save();
      if(cut){ctx.beginPath();aperture(ctx,s.space,cut);ctx.clip();}
      ctx.translate(b.x*TILE,tileTopY(s.space,b.x,b.y));
      TownArt.floor(ctx,b,room,plan,TILE);
      if(cut)TownArt.portalFrame(ctx,b,TILE);
      ctx.restore();
    }
  }
  function shelter(ctx,s,w,h,top) {
    if(!s.roomLayers?.length)return;
    ctx.beginPath();ctx.rect(0,top,w,h);
    for(const layer of s.roomLayers)aperture(ctx,s.space,layer.cut||layer.b);
    ctx.clip("evenodd");
  }
  function accents(ctx,s) {
    for(const {b,plan,cut} of s.roomLayers||[]) {
      if(cut || !plan.decor.length)continue;
      ctx.save();
      ctx.translate(b.x*TILE,tileTopY(s.space,b.x,b.y));
      for(const item of plan.decor)if(item.design!=="rug")TownArt.ornament(ctx,item,TILE/16);
      ctx.restore();
    }
  }
  function goal(s,target) {
    if(!target)return null;
    if(target.space_id===s.space.space_id)return target;
    const b=s.opened?.get(target.space_id);
    return b?{x:target.x+b.x,y:target.y+b.y}:null;
  }

  function control(op, sid) {
    const choice=selection();
    if(!choice)return;
    if(op==="inspect" && map(state.snap).lots.has(sid)){all=false;selected=sid;}
    if(op==="roofs"){all=!all;selected="";}
    if(op==="unpin"){all=false;selected="";}
    if(op==="decorate" && choice.focus)return TownDecor.open(choice.focus.interior_space_id);
    if(op==="visit" || op==="return") {
      const sid=op==="return"?realm:choice.focus?.interior_space_id;
      const portal=state.snap.entities.find(e=>e.traits?.portal?.target_space_id===sid);
      if(portal){selected="";runDoorTransition(portal.entity_id);}
      return;
    }
    renderViewport();
  }

  function lotAt(ev) {
    const s=state.snap,index=map(s);
    if(!index || index.current || state.uiMode!=="play" || state.eyeMode || window.ValleyPlan?.active())return;
    const {x,y}=canvasCellFromEvent(ev);
    return index.street.buildings.find(b=>contains(b,x,y));
  }
  canvas.addEventListener("mousedown",ev=>{
    down=ev.button===0?{x:ev.clientX,y:ev.clientY,lot:lotAt(ev)}:null;
  },true);
  canvas.addEventListener("click",ev=>{
    if(!down || !down.lot || ev.detail>1 || Math.hypot(ev.clientX-down.x,ev.clientY-down.y)>5)return;
    const b=lotAt(ev);
    if(!b || b!==down.lot)return;
    const p=canvasCellFromEvent(ev);
    if(p.x===b.door_x && p.y===b.door_y)return;
    selected=selected===b.interior_space_id?"":b.interior_space_id;
    renderViewport();
  },true);
  canvas.addEventListener("dblclick",ev=>{
    const index=map(state.snap);
    if(!index || state.uiMode!=="play" || window.ValleyPlan?.active())return;
    const b=lotAt(ev), p=canvasCellFromEvent(ev);
    if(b) {
      ev.stopImmediatePropagation();
      selected=b.interior_space_id;
      control("visit");
    }else if(index.current) {
      const sp=state.snap.space;
      if(!contains({x:0,y:0,w:sp.width,h:sp.height},p.x,p.y)){
        ev.stopImmediatePropagation();
        control("return");
      }
    }
  },true);
  return {map,cache,hydrate,selection,control,localCell,worldCell,threshold,project,layerMayor,floors,accents,shelter,goal};
})();
