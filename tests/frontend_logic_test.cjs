const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict"),path=require("node:path");
const js=fs.readFileSync(path.resolve(__dirname,"../custom_components/deebot_boundary_editor/www/deebot-boundary-editor-card.js"),"utf8");
let accept=true;
const context={HTMLElement:class{attachShadow(){}},customElements:{get(){return false},define(){}},window:{},
  confirm:()=>accept,clearTimeout(){},setTimeout(){return 1},
  CustomEvent:class{constructor(type,options){this.type=type;this.detail=options.detail;this.bubbles=options.bubbles;this.composed=options.composed;}}};
vm.createContext(context);
vm.runInContext(js+"\nthis.Card=DeebotBoundaryEditorCard;this.robotControls=robotControls",context);
const plain=x=>JSON.parse(JSON.stringify(x));
(async()=>{
  const card=new context.Card();
  const calls=[];
  const admin={read:true,control:true,edit_boundaries:true};
  const normal={read:true,control:true,edit_boundaries:false};
  const viewer={read:true,control:false,edit_boundaries:false};
  let permissions=admin;
  assert.equal(card.canEdit,false); // fail closed until backend authorizes
  card.permissions=admin;
  card.valid=true;card.mapId="1";card.revision="wall-rev";card.vacuumEntity="vacuum.test";
  card._hass={states:{"vacuum.test":{state:"docked"}},callWS:async d=>{
    calls.push(plain(d));
    if(d.type.endsWith("/rooms"))return {map_id:"2",revision:"room-rev",rooms:{"0":[0,0,1000,0,1000,1000,0,1000]},room_names:{"0":"Testküche"},permissions,segments_entity:"vacuum.rooms"};
    if(d.type.endsWith("/clean"))return {verified:true,warning:null,permissions,segments_entity:"vacuum.rooms"};
    throw Error("Unexpected request");
  }};
  card.drawZones=()=>{};card.controls=()=>{};card.message=()=>{};
  await card.switchTab("rooms");
  assert.equal(card.tab,"rooms");
  assert.equal(card.roomLabel("0"),"Testküche (Raum 0)");
  assert.equal(card.roomLabel("1"),"Raum 1");
  assert.deepEqual(calls,[{type:"deebot_boundary_editor/rooms"}]);
  await card.startClean();assert.equal(calls.length,1); // no target
  card.roomSelected="0";accept=false;
  await card.startClean();assert.equal(calls.length,1); // cancelled
  accept=true;await card.startClean();
  assert.deepEqual(calls[1],{type:"deebot_boundary_editor/clean",revision:"wall-rev",map_id:"1",room_id:"0",room_revision:"room-rev"});
  await card.startClean();assert.equal(calls.length,2); // pending
  card.startPending=false;card._hass.states["vacuum.test"].state="cleaning";
  await card.startClean();assert.equal(calls.length,2); // not docked
  card._hass.states["vacuum.test"].state="docked";
  await card.switchTab("area");card.area=[500,600,1750,-450];
  await card.startClean();
  assert.deepEqual(calls[2],{type:"deebot_boundary_editor/clean",revision:"wall-rev",map_id:"1",rectangle:[500,600,1750,-450]});
  await card.switchTab("boundaries");
  card.rows=[{key:"1",coords:[0,0,1000,1000]}];
  await card.switchTab("rooms");assert.equal(card.tab,"boundaries"); // unsaved boundary draft
  assert.equal(calls.length,3);
  const native=[];
  card._hass.callService=async(...args)=>native.push(plain(args));
  const state=s=>{card._hass.states["vacuum.test"].state=s;card.robotPending=false;card.startPending=false;};
  const action=s=>["vacuum",s,{entity_id:"vacuum.test"}];
  state("docked");await card.robotAction("start");assert.equal(native.length,0); // draft
  card.rows=[];accept=false;await card.robotAction("start");assert.equal(native.length,0);
  accept=true;await card.robotAction("start");assert.deepEqual(native,[action("start")]);
  await card.robotAction("start");assert.equal(native.length,1); // pending
  state("cleaning");await card.robotAction("start");assert.equal(native.length,1);
  await card.robotAction("pause");assert.deepEqual(native[1],action("pause"));
  state("paused");await card.robotAction("start");assert.deepEqual(native[2],action("start"));
  state("cleaning");await card.robotAction("stop");assert.deepEqual(native[3],action("stop"));
  state("idle");await card.robotAction("return_to_base");assert.deepEqual(native[4],action("return_to_base"));
  state("returning");await card.robotAction("return_to_base");assert.equal(native.length,5);
  state("unavailable");await card.robotAction("start");await card.robotAction("stop");await card.robotAction("return_to_base");
  assert.equal(native.length,5);
  const events=[];
  card.segmentsEntity="vacuum.rooms";
  card._hass.states["vacuum.rooms"]={state:"docked"};
  card.dispatchEvent=e=>events.push(plain(e));
  state("docked");card.openDetails();
  assert.deepEqual(events,[{type:"hass-more-info",detail:{entityId:"vacuum.rooms"},bubbles:true,composed:true}]);
  card.rows=[{key:"1",coords:[0,0,1000,1000]}];
  card.openDetails();assert.equal(events.length,1); // no popup with unsaved edits
  // A normal user can clean, but cannot create or send a boundary edit.
  permissions=normal;
  card.applyPermissions({permissions,segments_entity:"vacuum.rooms"});
  assert.equal(card.dirty,false);
  assert.equal(card.canEdit,false);
  state("docked");card.tab="boundaries";card.mode="draw";
  card.down({button:0});assert.equal(card.drag,null);
  card.rows=[{key:"1",coords:[0,0,1000,1000]}];
  await card.save();assert.equal(calls.length,3);
  card.rows=[];await card.switchTab("rooms");card.roomSelected="0";
  await card.startClean();assert.equal(calls.at(-1).room_id,"0");
  state("docked");await card.switchTab("area");card.area=[0,500,500,0];
  await card.startClean();assert.deepEqual(calls.at(-1).rectangle,[0,500,500,0]);
  // Read-only user has no cleaning or native robot controls.
  permissions=viewer;card.applyPermissions({permissions});
  state("docked");const n=calls.length;
  await card.switchTab("area");assert.equal(card.tab,"boundaries");
  await card.robotAction("start");assert.equal(native.length,5);
  await card.startClean();assert.equal(calls.length,n);
  // Exercise actual controls() visibility/disabled flags with synthetic nodes.
  const base=()=>({classList:{toggle(){}},setAttribute(){},hidden:false,disabled:false,textContent:""});
  card.$=new Proxy({}, {get(obj,key){return obj[key]||(obj[key]=base());}});
  const controls=Object.getPrototypeOf(card).controls.bind(card);
  card.tab="boundaries";card.permissions=normal;controls();
  assert.equal(card.$.editTools.hidden,true);
  assert.equal(card.$.readonlyNote.hidden,false);
  assert.equal(card.$.run.disabled,false);
  assert.equal(card.$.areaTab.hidden,false);
  card.permissions=admin;controls();
  assert.equal(card.$.editTools.hidden,false);
  card.permissions=viewer;controls();
  assert.equal(card.$.run.disabled,true);
  assert.equal(card.$.areaTab.hidden,true);
  assert.equal(card.$.editTools.hidden,true);
  assert.equal(context.robotControls("cleaning").primary,"pause");
  assert.equal(context.robotControls("paused").primaryLabel,"Fortsetzen");
  assert.equal(context.robotControls("docked").dock,false);
  console.log("PASS: mock frontend mode switching, target confirmation, robot controls, pending/docked and boundary-draft guards");
})().catch(e=>{console.error(e);process.exit(1)});
