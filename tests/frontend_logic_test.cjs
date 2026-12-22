const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict"),path=require("node:path");
const js=fs.readFileSync(path.resolve(__dirname,"../custom_components/deebot_boundary_editor/www/deebot-boundary-editor-card.js"),"utf8");
let accept=true;
const context={HTMLElement:class{attachShadow(){}},customElements:{get(){return false},define(){}},window:{},
  confirm:()=>accept,clearTimeout(){},setTimeout(){return 1}};
vm.createContext(context);
vm.runInContext(js+"\nthis.Card=DeebotBoundaryEditorCard",context);
const plain=x=>JSON.parse(JSON.stringify(x));
(async()=>{
  const card=new context.Card();
  const calls=[];
  card.valid=true;card.mapId="1";card.revision="wall-rev";card.vacuumEntity="vacuum.test";
  card._hass={states:{"vacuum.test":{state:"docked"}},callWS:async d=>{
    calls.push(plain(d));
    if(d.type.endsWith("/rooms"))return {map_id:"2",revision:"room-rev",rooms:{"0":[0,0,1000,0,1000,1000,0,1000]}};
    if(d.type.endsWith("/clean"))return {verified:true,warning:null};
    throw Error("Unexpected request");
  }};
  card.drawZones=()=>{};card.controls=()=>{};card.message=()=>{};
  await card.switchTab("rooms");
  assert.equal(card.tab,"rooms");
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
  console.log("PASS: mock frontend mode switching, target confirmation, pending/docked and boundary-draft guards");
})().catch(e=>{console.error(e);process.exit(1)});
