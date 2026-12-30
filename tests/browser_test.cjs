/* Run with playwright and a locally installed Chromium (CHROMIUM_PATH overrides path). */
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const path=require("node:path");
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||"/usr/bin/chromium",headless:true,args:["--no-sandbox"]});
  try{
    const page=await browser.newPage({viewport:{width:850,height:1050}});
    const errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    await page.setContent('<style>body{background:#121212;color:#fff;font:14px system-ui}ha-card{display:block;background:#1c1c1c;border-radius:12px;--primary-text-color:#eee;--secondary-text-color:#aaa;--divider-color:#444;--primary-color:#03a9f4}deebot-boundary-editor-card{width:560px;margin:12px auto}</style><deebot-boundary-editor-card></deebot-boundary-editor-card>');
    await page.addScriptTag({path:path.resolve(__dirname,"../custom_components/deebot_boundary_editor/www/deebot-boundary-editor-card.js")});
    await page.evaluate(()=>{
      const svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 130"><rect x="5" y="5" width="90" height="120" fill="#b8dafa"/><g class="w"><path class="v" fill="#e33" d="M20 20 L20 40 L44 40 L44 20 Z"/></g></svg>';
      window.calls=[];window.permissions={read:true,control:true,edit_boundaries:true,edit_settings:true};
      window.quietMock={start:"21:30",end:"06:15",enabled:true};window.quietRevision="q1";window.scheduleRevision="s1";window.scheduleMock=[{id:"synthetic-a",time:"09:07",enabled:true,repeat:"1111111",mode:"auto",editable:true}];
      window.hassMock={states:{'vacuum.test':{state:"docked"},'image.test':{state:"first"}},
        callWS:async d=>{
          window.calls.push(d);
          if(d.type.endsWith("/get"))return {map_id:"1",revision:"test-vw",boundaries:{"1":[1000,-1000,1000,-2000,2200,-2000,2200,-1000]},svg,image_entity:"image.test",vacuum_entity:"vacuum.test",permissions:window.permissions};
          if(d.type.endsWith("/rooms"))return {map_id:"10",revision:"test-sa",rooms:{"0":[250,-250,4500,-250,4500,-3000,250,-3000,250,-250],"1":[250,-3200,4500,-3200,4500,-6000,250,-6000,250,-3200]},permissions:window.permissions};
          if(d.type.endsWith("/map"))return {svg,permissions:window.permissions};
          if(d.type.endsWith("/clean"))return {verified:true,warning:null,permissions:window.permissions};
          if(d.type.endsWith("/settings"))return {quiet:quietMock,quiet_revision:quietRevision,schedules:scheduleMock,schedule_revision:scheduleRevision,permissions};
          if(d.type.endsWith("/schedule_write")){
            if(d.op==="create")scheduleMock=[...scheduleMock,{id:"synthetic-b",time:d.time,repeat:d.repeat,enabled:false,mode:"auto",editable:true}];
            if(d.op==="update")scheduleMock=scheduleMock.map(s=>s.id===d.schedule_id?{...s,time:d.time,repeat:d.repeat}:s);
            if(d.op==="toggle")scheduleMock=scheduleMock.map(s=>s.id===d.schedule_id?{...s,enabled:d.enabled}:s);
            if(d.op==="delete")scheduleMock=scheduleMock.filter(s=>s.id!==d.schedule_id);
            return {schedules:scheduleMock,schedule_revision:scheduleRevision="s"+calls.length,permissions};
          }
          if(d.type.endsWith("/quiet_save")){quietMock={...quietMock,start:d.start,end:d.end};return {quiet:quietMock,quiet_revision:quietRevision="q2",permissions};}
          if(d.type.endsWith("/quiet_toggle")){quietMock={...quietMock,enabled:d.enabled};return {quiet:quietMock,quiet_revision:quietRevision="q3",permissions};}
          throw Error("Unexpected call: "+d.type);
        },
        callService:async(...a)=>window.calls.push(a)};
      window.card=document.querySelector("deebot-boundary-editor-card");
      card.setConfig({title:"Synthetic test"});card.hass=window.hassMock;
    });
    const button=id=>page.locator("deebot-boundary-editor-card").locator("#"+id);
    await page.waitForFunction(()=>window.card.valid&&!window.card.busy);
    assert.equal(await button("count").textContent(),"1 Sperrflächen");
    assert.equal(await button("robotState").textContent(),"Angedockt");
    assert.equal(await button("runLabel").textContent(),"Alles reinigen");
    assert(await button("stop").isDisabled());
    assert(await button("dock").isDisabled());
    await button("roomsTab").click();
    await page.waitForFunction(()=>window.card.roomsData&&!window.card.busy);
    assert.equal(await page.locator("deebot-boundary-editor-card [data-room]").count(),2);
    assert(await button("clean").isDisabled());
    await page.locator("deebot-boundary-editor-card [data-room='0']").click({position:{x:10,y:15}});
    assert.equal(await page.evaluate(()=>card.roomSelected),"0");
    page.once("dialog",d=>d.dismiss());
    await button("clean").click();
    assert.equal(await page.evaluate(()=>calls.filter(x=>x.type?.endsWith("/clean")).length),0);
    page.once("dialog",d=>d.accept());
    await button("clean").click();
    await page.waitForFunction(()=>!card.busy);
    assert.deepEqual(await page.evaluate(()=>calls.filter(x=>x.type?.endsWith("/clean"))[0]),{type:"deebot_boundary_editor/clean",revision:"test-vw",map_id:"1",room_id:"0",room_revision:"test-sa"});
    await page.evaluate(()=>{hassMock.states["vacuum.test"].state="cleaning";card.hass=hassMock;});
    assert(await button("clean").isDisabled());
    assert.equal(await button("robotState").textContent(),"Reinigt");
    assert.equal(await button("runLabel").textContent(),"Pause");
    assert(!(await button("stop").isDisabled()));
    await button("dock").click();
    assert.deepEqual(await page.evaluate(()=>calls.find(Array.isArray)),["vacuum","return_to_base",{entity_id:"vacuum.test"}]);
    await page.evaluate(()=>{hassMock.states["vacuum.test"].state="docked";card.hass=hassMock;});
    await button("areaTab").click();
    const [a,b]=await page.evaluate(()=>[[12,14],[32,34]].map(([x,y])=>{const p=new DOMPoint(x,y).matrixTransform(card.$.map.getScreenCTM());return {x:p.x,y:p.y};}));
    await page.mouse.move(a.x,a.y);await page.mouse.down();await page.mouse.move(b.x,b.y,{steps:5});await page.mouse.up();
    assert.deepEqual(await page.evaluate(()=>card.area.map(n=>Math.round(n/10)*10)),[600,-700,1600,-1700]);
    assert(!(await button("clean").isDisabled()));
    page.once("dialog",d=>d.accept());await button("clean").click();await page.waitForFunction(()=>!card.busy);
    const target=await page.evaluate(()=>calls.filter(x=>x.type?.endsWith("/clean"))[1]);
    assert.deepEqual(target.rectangle.map(n=>Math.round(n/10)*10),[600,-700,1600,-1700]);
    assert(!target.room_id);
    await button("boundariesTab").click();
    await button("draw").click();
    const [c,d]=await page.evaluate(()=>[[60,60],[70,72]].map(([x,y])=>{const p=new DOMPoint(x,y).matrixTransform(card.$.map.getScreenCTM());return {x:p.x,y:p.y};}));
    await page.mouse.move(c.x,c.y);await page.mouse.down();await page.mouse.move(d.x,d.y,{steps:5});await page.mouse.up();
    assert(await page.evaluate(()=>card.dirty));
    await button("roomsTab").click();
    assert.equal(await page.evaluate(()=>card.tab),"boundaries");
    await button("discard").click();
    assert(!await page.evaluate(()=>card.dirty));
    assert.equal(await page.evaluate(()=>calls.filter(x=>x.type?.endsWith("/save")).length),0);
    await page.evaluate(()=>{card.startPending=false;card.robotPending=false;});
    await button("settingsTab").click();await page.waitForFunction(()=>card.quiet&&!card.busy);
    assert(await button("mapPanel").isHidden());
    assert.equal(await button("quietState").textContent(),"Aktiviert");
    assert.match(await button("scheduleList").textContent(),/09:07 Uhr/);
    await button("quietEnd").fill("07:20");
    page.once("dialog",d=>d.accept());await button("quietSave").click();await page.waitForFunction(()=>!card.busy);
    assert.deepEqual(await page.evaluate(()=>calls.find(x=>x.type?.endsWith("/quiet_save"))),{type:"deebot_boundary_editor/quiet_save",revision:"q1",start:"21:30",end:"07:20"});
    page.once("dialog",d=>d.accept());await button("quietToggle").click();await page.waitForFunction(()=>!card.busy);
    assert.equal(await button("quietState").textContent(),"Deaktiviert");
    await button("scheduleAdd").click();assert(await button("scheduleForm").isVisible());
    await button("scheduleTime").fill("10:30");await button("scheduleWeekdays").click();
    page.once("dialog",d=>d.accept());await button("scheduleSave").click();await page.waitForFunction(()=>!card.busy);
    assert.match(await button("scheduleList").textContent(),/10:30 Uhr.*Montag–Freitag/);
    const action=label=>page.getByRole("button",{name:label,exact:true});
    await action("Bearbeiten 10:30 Uhr").click();await button("scheduleTime").fill("10:31");
    page.once("dialog",d=>d.accept());await button("scheduleSave").click();await page.waitForFunction(()=>!card.busy);
    page.once("dialog",d=>d.accept());await action("Aktivieren 10:31 Uhr").click();await page.waitForFunction(()=>!card.busy);
    page.once("dialog",d=>d.accept());await action("Deaktivieren 10:31 Uhr").click();await page.waitForFunction(()=>!card.busy);
    page.once("dialog",d=>d.accept());await action("Löschen 10:31 Uhr").click();await page.waitForFunction(()=>!card.busy);
    assert.equal(await page.evaluate(()=>card.schedules.length),1);
    await button("boundariesTab").click();
    // Reload as an ordinary user: the map remains available without editor controls.
    await page.evaluate(()=>{window.permissions={read:true,control:true,edit_boundaries:false,edit_settings:false};card.startPending=false;card.robotPending=false;});
    await button("refresh").click();await page.waitForFunction(()=>card.valid&&!card.busy);
    assert(await button("editTools").isHidden());
    assert(await button("readonlyNote").isVisible());
    assert(await button("areaTab").isVisible());
    assert(!(await button("run").isDisabled()));
    await button("roomsTab").click();await page.waitForFunction(()=>card.roomsData&&!card.busy);
    assert.equal(await page.locator("deebot-boundary-editor-card [data-room]").count(),2);
    await button("settingsTab").click();await page.waitForFunction(()=>card.quiet&&!card.busy);
    assert(await button("quietActions").isHidden());assert(await button("quietStart").isDisabled());assert(await button("scheduleAdd").isHidden());
    await button("roomsTab").click();await page.waitForFunction(()=>card.roomsData&&!card.busy);
    // Now read-only: the map and rooms are visible, but no cleaning controls.
    await page.evaluate(()=>{window.permissions={read:true,control:false,edit_boundaries:false,edit_settings:false};});
    await button("refresh").click();await page.waitForFunction(()=>card.valid&&!card.busy);
    assert(await button("areaTab").isHidden());
    assert(await button("clean").isHidden());
    assert(await button("run").isDisabled());
    assert.deepEqual(errors,[]);
    console.log("PASS: browser modes, room selection, confirmation, area drawing, dock request, dirty edit guard");
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
