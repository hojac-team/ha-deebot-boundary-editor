const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict"),path=require("node:path");
const js=fs.readFileSync(path.resolve(__dirname,"../custom_components/deebot_boundary_editor/www/deebot-boundary-editor-card.js"),"utf8").split("class DeebotBoundaryEditorCard")[0];
const context={}; vm.createContext(context);
vm.runInContext(js+"\nthis.api={screen,raw,pairs,bounds,rectCoords,rectangle,near,cleanRectCoords,polygonArea};",context);
const a=context.api, arr=x=>JSON.parse(JSON.stringify(x));
const c=[1000,1000,1000,0,2000,0,2000,1000];
for(const r of [0,90,180,270]){
  for(let i=0;i<c.length;i+=2) assert.deepEqual(arr(a.raw(...a.screen(c[i],c[i+1],r),r)),c.slice(i,i+2));
}
assert.deepEqual(arr(a.bounds(a.pairs(c,0))),[20,-20,40,0]);
assert.deepEqual(arr(a.rectCoords([25,-40],[35,-30],0)),[1250,2000,1250,1500,1750,1500,1750,2000]);
assert(a.rectangle(c));assert(!a.rectangle([1,2,3,4]));assert(a.near([1,2,3,4],[1.01,2.01,3,4]));
for(const r of [0,90,180,270]){
  assert.deepEqual(arr(a.cleanRectCoords(a.screen(500,600,r),a.screen(1750,-450,r),r)),[500,600,1750,-450]);
  assert.deepEqual(arr(a.cleanRectCoords(a.screen(1750,-450,r),a.screen(500,600,r),r)),[500,600,1750,-450]);
}
assert.equal(a.polygonArea([0,0,1000,0,1000,1000,0,1000]),1);
console.log("PASS: SVG transformation, all rotations, rectangle creation, dimensions and tolerance");
