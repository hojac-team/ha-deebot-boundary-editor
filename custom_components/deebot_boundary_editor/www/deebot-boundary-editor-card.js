/* DEEBOT boundary editor v0.3.0-alpha.1 – no external browser dependencies */
const NS = "http://www.w3.org/2000/svg";
const DOMAIN = "deebot_boundary_editor";
const clone = x => JSON.parse(JSON.stringify(x));
const node = (tag, attrs = {}) => {
  const el = document.createElementNS(NS, tag);
  for (const [k,v] of Object.entries(attrs)) el.setAttribute(k, String(v));
  return el;
};
const screen = (x,y,r) => {
  switch(r) {
    case 90: return [y/50,x/50];
    case 180: return [-x/50,y/50];
    case 270: return [-y/50,-x/50];
    default: return [x/50,-y/50];
  }
};
const raw = (x,y,r) => {
  switch(r) {
    case 90: return [Math.round(y*50),Math.round(x*50)];
    case 180: return [Math.round(-x*50),Math.round(y*50)];
    case 270: return [Math.round(-y*50),Math.round(-x*50)];
    default: return [Math.round(x*50),Math.round(-y*50)];
  }
};
const pairs = (coords,r) => {
  const p=[]; for (let i=0;i<coords.length;i+=2) p.push(screen(coords[i],coords[i+1],r)); return p;
};
const bounds = (points) => {
  const x=points.map(p=>p[0]),y=points.map(p=>p[1]);
  return [Math.min(...x),Math.min(...y),Math.max(...x),Math.max(...y)];
};
const near = (a,b) => a.every((v,i)=>Math.abs(v-b[i])<0.08);
const rectCoords = (a,b,r) => {
  const [x0,y0,x1,y1]=bounds([a,b]);
  return [[x0,y0],[x0,y1],[x1,y1],[x1,y0]].flatMap(p=>raw(...p,r));
};
const cleanRectCoords = (a,b,r) => {
  const [x0,y0]=raw(...a,r),[x1,y1]=raw(...b,r);
  return [Math.min(x0,x1),Math.max(y0,y1),Math.max(x0,x1),Math.min(y0,y1)];
};
const polygonArea = c => {
  let a=0;
  for(let i=0;i<c.length;i+=2){const j=(i+2)%c.length;a+=c[i]*c[j+1]-c[j]*c[i+1];}
  return Math.abs(a)/2e6;
};
const robotStates={
  docked:"Angedockt",cleaning:"Reinigt",paused:"Pausiert",returning:"Rückkehr zur Ladestation",
  idle:"Bereit",error:"Fehler",unavailable:"Nicht verfügbar",unknown:"Unbekannt"
};
const robotControls = state => ({
  primary: state==="cleaning"?"pause":(["docked","idle","paused"].includes(state)?"start":null),
  primaryLabel:state==="cleaning"?"Pause":state==="paused"?"Fortsetzen":"Alles reinigen",
  primaryIcon:state==="cleaning"?"mdi:pause":"mdi:play",
  stop:["cleaning","paused","returning"].includes(state),
  dock:["cleaning","paused","idle","error"].includes(state)
});
const weekdayLabels=["So","Mo","Di","Mi","Do","Fr","Sa"];
const weekdayOrder=[1,2,3,4,5,6,0];
const repeatLabel=mask=>mask==="1111111"?"Täglich":mask==="0111110"?"Montag–Freitag":mask==="1000001"?"Samstag–Sonntag":mask==="0000000"?"Ohne Wiederholung":weekdayOrder.filter(i=>mask?.[i]==="1").map(i=>weekdayLabels[i]).join(", ");
const roomColors=["#4ca5ed","#38bca8","#a990ea","#e8b857","#77c184","#ea9676","#63c9db","#d699db"];
const rectangle = c => c.length===8 && new Set(c.filter((_,i)=>!(i%2))).size===2 && new Set(c.filter((_,i)=>i%2)).size===2;

class DeebotBoundaryEditorCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode:"open"});
    this.rows=[]; this.original=[]; this.selected=null;
    this.mode="select"; this.busy=false; this.valid=false;
    this.tab="boundaries";this.roomsData=null;this.roomSelected=null;this.area=null;this.startPending=false;
    this.revision=null; this.drag=null; this.rotation=null;
    this.quiet=null;this.quietRevision=null;this.quietDraft=null;this.schedules=null;this.scheduleRevision=null;this.scheduleDraft=null;this.quietError=null;this.scheduleError=null;
    this.serial=0; this.epoch=0;this.robotPending=false;this.robotRequestState=null;this.robotSequence=0;
    this.permissions={read:false,control:false,edit_boundaries:false,edit_settings:false};
  }
  setConfig(config) {
    this.config=config;
    if (!this.$) this.build();
    this.$.title.textContent = config.title || "DEEBOT – Reinigung & Karte";
    if(this._hass && this.isConnected && !this.revision && !this.busy) this.load();
  }
  set hass(hass) {
    this._hass=hass;
    if (!this.config || !this.$) return;
    if(this.startPending&&!this.docked)this.startPending=false;
    if(this.robotPending&&this.vacuumState!==this.robotRequestState){
      this.robotPending=false;clearTimeout(this.robotTimer);
    }
    this.controls();
    if (!this.isConnected) return;
    if (!this.started) { this.started=true; this.load(); return; }
    const timestamp=hass.states[this.imageEntity || this.config.image_entity]?.state;
    if(timestamp!==this.lastTimestamp) {
      this.lastTimestamp=timestamp;
      if(this.tab!=="settings" && this.revision && !this.busy && !this.dirty && !this.drag && this.mode==="select") {
        clearTimeout(this.timer);
        this.timer=setTimeout(()=>this.refreshImage(),1200);
      }
    }
  }
  connectedCallback() {
    if(this._hass && this.config && !this.started) {this.started=true;this.load();}
  }
  disconnectedCallback() {clearTimeout(this.timer);clearTimeout(this.startTimer);clearTimeout(this.robotTimer);this.startPending=false;this.robotPending=false;}
  static getStubConfig(){return {title:"DEEBOT – Reinigung & Karte"};}
  getCardSize(){return 10;}
  getGridOptions(){return {columns:12,rows:"auto",min_columns:6,min_rows:6};}
  get dirty(){return JSON.stringify(this.rows.map(r=>r.coords))!==JSON.stringify(this.original.map(r=>r.coords));}
  get vacuumState(){return this._hass?.states[this.vacuumEntity || this.config?.vacuum_entity]?.state||"unknown";}
  get docked(){return this.vacuumState==="docked";}
  get canRead(){return this.permissions.read===true;}
  get canControl(){return this.canRead&&this.permissions.control===true;}
  get canEdit(){return this.canControl&&this.permissions.edit_boundaries===true;}
  get canEditSettings(){return this.canControl&&this.permissions.edit_settings===true;}
  get quietDirty(){return !!(this.quiet&&this.quietDraft&&(this.quiet.start!==this.quietDraft.start||this.quiet.end!==this.quietDraft.end));}
  get quietReady(){return this.canEditSettings&&!!this.quiet&&!!this.quietRevision&&this.docked&&!this.busy&&!this.startPending&&!this.robotPending&&!this.dirty&&!this.drag&&this.tab==="settings"&&!this.scheduleDraft;}
  get scheduleReady(){return this.canEditSettings&&Array.isArray(this.schedules)&&!!this.scheduleRevision&&this.docked&&!this.busy&&!this.startPending&&!this.robotPending&&!this.dirty&&!this.drag&&!this.quietDirty&&this.tab==="settings";}
  get scheduleDraftValid(){return !!(this.scheduleDraft&&/^([01][0-9]|2[0-3]):[0-5][0-9]$/.test(this.scheduleDraft.time)&&/^[01]{7}$/.test(this.scheduleDraft.repeat)&&this.scheduleDraft.repeat!=="0000000");}
  get quietTimesValid(){const valid=t=>typeof t==="string"&&/^([01][0-9]|2[0-3]):[0-5][0-9]$/.test(t);return !!(this.quietDraft&&valid(this.quietDraft.start)&&valid(this.quietDraft.end)&&this.quietDraft.start!==this.quietDraft.end);}

  build(){
    this.shadowRoot.innerHTML=`
      <style>
      :host{display:block;color:var(--primary-text-color);font-family:var(--primary-font-family,system-ui)}
      ha-card{padding:16px;box-sizing:border-box;overflow:hidden}
      header{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:12px}
      h2{font-size:18px;font-weight:600;margin:0}
      .meta{font-size:12px;color:var(--secondary-text-color);white-space:nowrap}
      .robot{border:1px solid var(--divider-color,#444);border-radius:11px;padding:12px;margin-bottom:12px}
      .robot-state{display:flex;align-items:center;gap:8px;font-size:13px;font-weight:600;margin-bottom:10px}
      .robot-state #details{margin-left:auto;display:flex;align-items:center;gap:5px;min-height:32px;padding:4px 8px;font-size:12px}
      .robot-state ha-icon{--mdc-icon-size:22px;color:var(--secondary-text-color)}
      .robot-state.running ha-icon{color:var(--primary-color,#03a9f4)}
      .robot-state.failed ha-icon{color:var(--error-color,#f44336)}
      .robot-buttons{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:7px}
      .robot-buttons button{display:flex;align-items:center;justify-content:center;flex-direction:column;gap:4px;padding:7px 3px;min-height:54px;font-size:11px;line-height:1.2}
      .robot-buttons ha-icon{--mdc-icon-size:22px}
      .robot-feedback{font-size:12px;color:var(--secondary-text-color);margin-top:8px;line-height:1.4;overflow-wrap:anywhere}
      .robot-feedback.error{color:var(--error-color,#f44336)}
      .tabs{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:5px;padding:4px;background:var(--secondary-background-color,#252525);border-radius:11px;margin-bottom:12px}
      .tabs button{border:0;background:transparent;padding:7px 4px;line-height:1.2;min-height:44px}
      .tabs button.active{background:var(--card-background-color,#171717);box-shadow:0 1px 5px #0003;color:var(--primary-color,#03a9f4);font-weight:600;outline:1px solid var(--divider-color,#444)}
      [hidden]{display:none!important}
      .cleanbar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:12px}
      .cleanbar .primary{flex:1;background:#258a54;color:white}
      .clean-detail{flex-basis:100%;font-size:12px;color:var(--secondary-text-color);line-height:1.4}
      .toolbar{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px}
      .readonly-note{font-size:12px;color:var(--secondary-text-color);margin-bottom:12px;line-height:1.4}
      button{border:1px solid var(--divider-color,#444);border-radius:8px;padding:8px 12px;font:inherit;font-size:13px;
      color:var(--primary-text-color);background:var(--secondary-background-color,#252525);cursor:pointer;min-height:40px}
      button:hover:not(:disabled){filter:brightness(1.15)}
      button:disabled{opacity:.42;cursor:default}
      button.active{border-color:var(--primary-color,#03a9f4);color:var(--primary-color,#03a9f4)}
      button.primary{background:var(--primary-color,#0182ba);color:var(--text-primary-color,#fff);border-color:transparent;font-weight:600}
      .settings-group{border:1px solid var(--divider-color,#444);border-radius:11px;padding:12px;margin-bottom:12px;display:grid;gap:12px}
      .settings-group h3{margin:0;font-size:15px;font-weight:600}
      .settings-heading{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
      .settings-note{font-size:12px;line-height:1.45;color:var(--secondary-text-color);margin:0;overflow-wrap:anywhere}
      .quiet-times{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
      .quiet-times label{min-width:0;display:grid;gap:6px;font-size:12px;color:var(--secondary-text-color)}
      .quiet-times input{font:inherit;font-size:16px;box-sizing:border-box;min-width:0;width:100%;padding:8px;border:1px solid var(--divider-color,#444);border-radius:8px;color:var(--primary-text-color);background:var(--secondary-background-color,#252525);min-height:44px;color-scheme:light dark}
      .quiet-times input:disabled{opacity:.68}
      .settings-actions{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
      .settings-actions .primary{flex:1}
      .native-schedule{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:5px 12px;align-items:start;padding:10px 0;border-top:1px solid var(--divider-color,#444)}
      .native-schedule strong{font-size:18px;font-variant-numeric:tabular-nums;line-height:1.2}
      .native-schedule .settings-note{grid-column:1/-1}
      .schedule-row-actions{grid-column:1/-1;display:flex;gap:6px;flex-wrap:wrap;margin-top:3px}
      .schedule-row-actions button{flex:1;min-width:0}
      .schedule-form{display:grid;gap:12px;border:1px solid var(--divider-color,#444);border-radius:8px;padding:12px;background:var(--secondary-background-color,#252525)}
      .schedule-form .quiet-times{grid-template-columns:1fr}
      .weekday-buttons{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:4px}
      .weekday-buttons button{padding:7px 0;font-size:12px;min-width:0;min-height:40px}
      .weekday-buttons button.active{background:var(--primary-color,#0182ba);color:var(--text-primary-color,#fff);border-color:transparent;font-weight:600}
      .schedule-form .settings-note{font-size:12px}
      .enabled-state{font-size:12px;font-weight:600;color:var(--secondary-text-color)}
      .enabled-state.on{color:var(--success-color,#43a047)}
      .danger{color:var(--error-color,#f44336)}
      .map{display:block;width:100%;max-height:72vh;border-radius:10px;background:var(--secondary-background-color,#202020);overflow:hidden}
      svg{display:block;width:100%;height:auto;max-height:72vh;touch-action:none;user-select:none;cursor:default}
      svg.drawing{cursor:crosshair}
      .info{display:flex;gap:12px;flex-wrap:wrap;justify-content:space-between;margin-top:12px;align-items:center}
      #status{font-size:13px;line-height:1.45;color:var(--secondary-text-color);overflow-wrap:anywhere}
      #status.error{color:var(--error-color,#f44336)}
      #status.ok{color:var(--success-color,#43a047)}
      #selection{font-size:12px;color:var(--secondary-text-color)}
      @media(max-width:450px){ha-card{padding:10px}button{padding:7px 9px;font-size:12px}h2{font-size:16px}.tabs{grid-template-columns:repeat(2,minmax(0,1fr))}}
      </style>
      <ha-card>
        <header><h2 id="title"></h2><span class="meta" id="count"></span></header>
        <div class="robot" role="group" aria-label="Robotersteuerung">
          <div class="robot-state" id="robotStatus"><ha-icon icon="mdi:robot-vacuum"></ha-icon><span id="robotState">Unbekannt</span><button id="details" title="HA-Geräteinfo und Raumzuordnung" hidden><ha-icon icon="mdi:cog-outline"></ha-icon>Details</button></div>
          <div class="robot-buttons">
            <button id="run" title="Gesamtreinigung starten"><ha-icon id="runIcon" icon="mdi:play"></ha-icon><span id="runLabel">Alles reinigen</span></button>
            <button id="stop" title="Reinigung stoppen"><ha-icon icon="mdi:stop"></ha-icon><span>Stopp</span></button>
            <button id="dock" title="Zur Ladestation zurückkehren"><ha-icon icon="mdi:home-import-outline"></ha-icon><span>Zur Station</span></button>
          </div>
          <div id="robotFeedback" class="robot-feedback" role="status" hidden></div>
        </div>
        <div class="tabs" role="group" aria-label="Reinigung und Einstellungen">
          <button id="boundariesTab">Sperrflächen</button>
          <button id="roomsTab">Räume</button>
          <button id="areaTab">Rechteck</button>
          <button id="settingsTab">Zeitpläne</button>
        </div>
        <div class="toolbar" id="common">
          <button id="refresh">↻ Aktualisieren</button>
        </div>
        <div class="toolbar" id="editTools">
          <button id="select">Auswählen</button>
          <button id="draw">+ Sperrfläche</button>
          <button id="delete" class="danger">Löschen</button>
          <button id="discard">Verwerfen</button>
          <button id="save" class="primary">Speichern</button>
        </div>
        <div class="readonly-note" id="readonlyNote" hidden>Sperrflächen können nur von HA-Administratoren geändert werden.</div>
        <div class="cleanbar" id="cleanTools" hidden>
          <span class="clean-detail" id="cleanDetail"></span>
          <button id="clearTarget">Auswahl löschen</button>
          <button id="clean" class="primary">▶ Reinigen</button>
        </div>
        <div id="settingsPanel" hidden>
          <section class="settings-group" aria-label="Sperrzeit">
            <div class="settings-heading"><h3>Sperrzeit</h3><span class="enabled-state" id="quietState">Nicht geladen</span></div>
            <div class="quiet-times" id="quietFields" hidden>
              <label>Beginn<input id="quietStart" type="time" step="60" aria-label="Beginn der Sperrzeit"></label>
              <label>Ende<input id="quietEnd" type="time" step="60" aria-label="Ende der Sperrzeit"></label>
            </div>
            <div class="settings-actions" id="quietActions" hidden>
              <button id="quietToggle">Sperrzeit aktivieren</button>
              <button id="quietDiscard">Verwerfen</button>
              <button id="quietSave" class="primary">Speichern</button>
            </div>
            <p class="settings-note" id="quietNote">Die Sperrzeit wird im DEEBOT gespeichert. Ob sie auch manuelle Starts verhindert, ist noch nicht geprüft.</p>
            <p class="settings-note" id="quietError" hidden></p>
          </section>
          <section class="settings-group" aria-label="Native Zeitpläne">
            <div class="settings-heading"><h3>Im DEEBOT gespeicherte Zeitpläne</h3><span class="meta" id="scheduleCount"></span></div>
            <div id="scheduleList"></div>
            <button id="scheduleAdd" hidden>+ Zeitplan</button>
            <div id="scheduleForm" class="schedule-form" hidden>
              <h3 id="scheduleFormTitle">Neuer Zeitplan</h3>
              <div class="quiet-times"><label>Uhrzeit<input type="time" step="60" id="scheduleTime" aria-label="Reinigungszeit"></label></div>
              <div><p class="settings-note">Wiederholung</p><div id="scheduleDays" class="weekday-buttons" role="group" aria-label="Wochentage"></div></div>
              <div class="settings-actions"><button id="scheduleEveryday">Täglich</button><button id="scheduleWeekdays">Mo–Fr</button></div>
              <p class="settings-note" id="scheduleFormNote"></p>
              <div class="settings-actions"><button id="scheduleCancel">Verwerfen</button><button id="scheduleSave" class="primary">Speichern</button></div>
            </div>
            <p class="settings-note" id="scheduleNote">Änderungen werden direkt im DEEBOT gespeichert und zurückgelesen.</p>
          </section>
        </div>
        <div class="map" id="mapPanel"><svg id="map" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 85" aria-label="Interaktive DEEBOT-Karte">
          <image id="background" preserveAspectRatio="none" pointer-events="none"/>
          <g id="measure" visibility="hidden" pointer-events="none"></g>
          <g id="rooms"></g>
          <g id="zones"></g>
          <g id="target"></g>
        </svg></div>
        <div class="info"><span id="status" role="status">Lade Karte …</span><span id="selection"></span></div>
      </ha-card>`;
    this.$=Object.fromEntries(["title","count","refresh","select","draw","delete","discard","save","map","background","measure","zones","rooms","target","status","selection","boundariesTab","roomsTab","areaTab","editTools","readonlyNote","cleanTools","cleanDetail","clearTarget","clean","dock","run","stop","runIcon","runLabel","robotStatus","robotState","robotFeedback","details","settingsTab","settingsPanel","mapPanel","quietState","quietFields","quietStart","quietEnd","quietActions","quietToggle","quietDiscard","quietSave","quietNote","quietError","scheduleList","scheduleCount","scheduleAdd","scheduleForm","scheduleFormTitle","scheduleTime","scheduleDays","scheduleEveryday","scheduleWeekdays","scheduleFormNote","scheduleCancel","scheduleSave","scheduleNote"].map(id=>[id,this.shadowRoot.getElementById(id)]));
    this.$.boundariesTab.onclick=()=>this.switchTab("boundaries");
    this.$.roomsTab.onclick=()=>this.switchTab("rooms");
    this.$.areaTab.onclick=()=>this.switchTab("area");
    this.$.settingsTab.onclick=()=>this.switchTab("settings");
    this.$.quietStart.oninput=()=>{if(this.canEditSettings&&this.quietDraft){this.quietDraft.start=this.$.quietStart.value;this.controls();}};
    this.$.quietEnd.oninput=()=>{if(this.canEditSettings&&this.quietDraft){this.quietDraft.end=this.$.quietEnd.value;this.controls();}};
    this.$.quietDiscard.onclick=()=>{if(this.busy||!this.canEditSettings)return;this.resetQuietDraft();this.controls();};
    this.$.quietSave.onclick=()=>this.writeQuiet(false);
    this.$.quietToggle.onclick=()=>this.writeQuiet(true);
    this.$.scheduleAdd.onclick=()=>this.openSchedule(null);
    this.$.scheduleCancel.onclick=()=>{if(!this.busy){this.scheduleDraft=null;this.controls();}};
    this.$.scheduleSave.onclick=()=>this.writeSchedule(this.scheduleDraft?.id?"update":"create");
    this.$.scheduleTime.oninput=()=>{if(this.scheduleReady&&this.scheduleDraft){this.scheduleDraft.time=this.$.scheduleTime.value;this.controls();}};
    this.$.scheduleEveryday.onclick=()=>this.setScheduleDays("1111111");
    this.$.scheduleWeekdays.onclick=()=>this.setScheduleDays("0111110");
    this.dayButtons=weekdayOrder.map(i=>{
      const b=document.createElement("button");b.textContent=weekdayLabels[i];b.setAttribute("aria-label",["Sonntag","Montag","Dienstag","Mittwoch","Donnerstag","Freitag","Samstag"][i]);
      b.onclick=()=>{if(!this.scheduleReady||!this.scheduleDraft)return;const mask=this.scheduleDraft.repeat.split("");mask[i]=mask[i]==="1"?"0":"1";this.setScheduleDays(mask.join(""));};
      this.$.scheduleDays.append(b);return {i,b};
    });
    this.$.clearTarget.onclick=()=>{this.area=null;this.roomSelected=null;this.drawZones();this.controls();};
    this.$.clean.onclick=()=>this.startClean();
    this.$.run.onclick=()=>this.robotAction(robotControls(this.vacuumState).primary);
    this.$.stop.onclick=()=>this.robotAction("stop");
    this.$.dock.onclick=()=>this.robotAction("return_to_base");
    this.$.details.onclick=()=>this.openDetails();
    this.$.refresh.onclick=()=>{
      if(this.tab==="settings"){if((!this.quietDirty&&!this.scheduleDraft)||confirm("Entwurf verwerfen und neu laden?"))this.loadSettings();}
      else if(!this.dirty||confirm("Lokale Änderungen verwerfen und neu laden?"))this.load();
    };
    this.$.select.onclick=()=>{if(!this.canEdit)return;this.mode="select";this.controls();this.message("Sperrfläche antippen und ziehen. Ecken zum Ändern der Größe ziehen.");};
    this.$.draw.onclick=()=>{if(!this.canEdit)return;this.mode="draw";this.selected=null;this.drawZones();this.controls();this.message("Rechteck auf der Karte aufziehen.");};
    this.$.delete.onclick=()=>{if(this.canEdit&&this.selected&&this.rows.length>1){this.rows=this.rows.filter(r=>r.key!==this.selected);this.selected=null;this.changed();}};
    this.$.discard.onclick=()=>{if(!this.canEdit)return;this.rows=clone(this.original);this.selected=null;this.mode="select";this.changed();this.message("Lokale Änderungen verworfen.");};
    this.$.save.onclick=()=>this.save();
    this.$.map.addEventListener("pointerdown",e=>this.down(e));
    this.$.map.addEventListener("pointermove",e=>this.move(e));
    this.$.map.addEventListener("pointerup",e=>this.up(e,false));
    this.$.map.addEventListener("pointercancel",e=>this.up(e,true));
    this.controls();
  }
  message(text,type=""){this.$.status.textContent=text;this.$.status.className=type;}
  controls(){
    if(!this.$)return;
    const enabled=this.canRead&&this.valid&&!this.busy;
    const editing=this.tab==="boundaries";
    const settings=this.tab==="settings";
    this.$.settingsPanel.hidden=!settings;
    this.$.mapPanel.hidden=settings;
    this.$.editTools.hidden=!editing||!this.canEdit;
    this.$.readonlyNote.hidden=!editing||!this.canRead||this.canEdit;
    this.$.cleanTools.hidden=editing||settings;
    this.$.areaTab.hidden=!this.canControl;
    for(const t of ["boundaries","rooms","area","settings"]){
      this.$[t+"Tab"].classList.toggle("active",this.tab===t);
      this.$[t+"Tab"].setAttribute("aria-pressed",String(this.tab===t));
      this.$[t+"Tab"].disabled=!this.canRead||this.busy||!!this.drag||(t==="area"&&!this.canControl);
    }
    const vacuumState=this.vacuumState;
    const rc=robotControls(vacuumState);
    this.$.robotState.textContent=robotStates[vacuumState]||vacuumState;
    this.$.robotStatus.classList.toggle("running",["cleaning","returning"].includes(vacuumState));
    this.$.robotStatus.classList.toggle("failed",vacuumState==="error"||vacuumState==="unavailable");
    this.$.runIcon.setAttribute("icon",rc.primaryIcon);
    this.$.runLabel.textContent=rc.primaryLabel;
    this.$.run.title=rc.primaryLabel;
    const startBlocked=this.busy||this.dirty||this.quietDirty||!!this.scheduleDraft||!!this.drag||this.startPending;
    this.$.details.hidden=!this.canControl||!this.segmentsEntity;
    this.$.details.disabled=startBlocked||this.robotPending||!this._hass?.states[this.segmentsEntity];
    this.$.run.disabled=!this.canControl||!this.vacuumEntity||this.robotPending||!rc.primary||(rc.primary==="start"&&startBlocked);
    this.$.stop.disabled=!this.canControl||!this.vacuumEntity||this.robotPending||!rc.stop;
    this.$.dock.disabled=!this.canControl||!this.vacuumEntity||this.robotPending||!rc.dock;
    const room=this.roomsData?.rooms?.[this.roomSelected];
    const target=this.tab==="rooms"?room:this.area;
    this.$.clean.hidden=!this.canControl;
    this.$.clean.disabled=!this.canControl||editing||settings||!enabled||!this.docked||this.dirty||!!this.drag||!target||this.startPending||this.robotPending;
    this.$.clearTarget.disabled=this.busy||!!this.drag||!target;
    const fmt=n=>n.toLocaleString("de-DE",{maximumFractionDigits:2});
    const area=this.area&&Math.abs((this.area[2]-this.area[0])*(this.area[3]-this.area[1]))/1e6;
    this.$.cleanDetail.textContent=this.tab==="rooms"?(room?this.roomLabel(this.roomSelected)+" · "+fmt(polygonArea(room))+" m²":this.canControl?"Raum antippen · 1 Durchgang":"Raum antippen für Informationen"):(this.area?fmt(area)+" m² · 1 Durchgang":"Rechteck aufziehen · 1 Durchgang");
    this.$.refresh.disabled=this.busy;
    this.$.select.disabled=this.$.draw.disabled=!this.canEdit||!enabled;
    this.$.delete.disabled=!this.canEdit||!enabled||!this.selected||this.rows.length<=1;
    this.$.discard.disabled=!this.canEdit||this.busy||!this.dirty;
    this.$.save.disabled=!this.canEdit||!enabled||!this.dirty||!this.docked||this.drag!==null||this.startPending||this.robotPending;
    this.$.select.classList.toggle("active",this.mode==="select");
    this.$.draw.classList.toggle("active",this.mode==="draw");
    this.$.map.classList.toggle("drawing",((this.tab==="area"&&this.canControl)||(editing&&this.canEdit&&this.mode==="draw"))&&enabled);
    this.$.count.textContent=settings?"":this.tab==="rooms"?(this.roomsData?Object.keys(this.roomsData.rooms).length+" Räume":"Räume"):this.tab==="area"?"Bereichsreinigung":this.rows.length+" Sperrflächen"+(this.dirty?" • geändert":"");
    const s=this.rows.find(r=>r.key===this.selected);
    this.$.selection.textContent=editing&&s?("ID "+s.key+(rectangle(s.coords)?" · Rechteck":" · Linie/Polygon")):"";
    this.settingsControls();
  }
  resetQuietDraft(){
    this.quietDraft=this.quiet?{start:this.quiet.start,end:this.quiet.end}:null;
    if(this.$?.quietStart){this.$.quietStart.value=this.quietDraft?.start||"";this.$.quietEnd.value=this.quietDraft?.end||"";}
  }
  settingsControls(){
    if(!this.$?.quietState)return;
    this.$.quietState.textContent=this.quiet?(this.quiet.enabled?"Aktiviert":"Deaktiviert"):"Nicht verfügbar";
    this.$.quietState.classList.toggle("on",this.quiet?.enabled===true);
    this.$.quietFields.hidden=!this.quiet;
    this.$.quietActions.hidden=!this.canEditSettings||!this.quiet;
    this.$.quietStart.disabled=this.$.quietEnd.disabled=!this.quietReady;
    this.$.quietToggle.disabled=!this.quietReady||this.quietDirty;
    this.$.quietToggle.textContent=this.quiet?.enabled?"Deaktivieren":"Aktivieren";
    this.$.quietSave.disabled=!this.quietReady||!this.quietDirty||!this.quietTimesValid;
    this.$.quietDiscard.disabled=this.busy||!this.quietDirty;
    this.$.quietNote.textContent=!this.canEditSettings?"Nur HA-Administratoren können die Sperrzeit ändern.":!this.docked?"Zum Ändern muss der DEEBOT angedockt sein.":"Die Sperrzeit wird im DEEBOT gespeichert. Ob sie manuelle Starts verhindert, wurde noch nicht geprüft.";
    this.$.quietError.hidden=!this.quietError;
    this.$.quietError.textContent=this.quietError||"";
    this.scheduleControls();
  }
  scheduleControls(){
    if(!this.$?.scheduleForm)return;
    const draft=this.scheduleDraft, ready=this.scheduleReady;
    this.$.scheduleCount.textContent=this.schedules?this.schedules.length+" / 10":"";
    this.$.scheduleAdd.hidden=!this.canEditSettings||!this.scheduleRevision||!!draft;
    this.$.scheduleAdd.disabled=!ready||(this.schedules?.length||0)>=10;
    this.$.scheduleForm.hidden=!this.canEditSettings||!draft;
    this.$.scheduleFormTitle.textContent=draft?.id?"Zeitplan bearbeiten":"Neuer Zeitplan";
    this.$.scheduleTime.disabled=!ready||!draft;
    this.$.scheduleEveryday.disabled=this.$.scheduleWeekdays.disabled=!ready||!draft;
    this.$.scheduleCancel.disabled=this.busy;
    this.$.scheduleSave.disabled=!ready||!this.scheduleDraftValid;
    this.$.scheduleFormNote.textContent=draft?.id?"Gesamtreinigung · Aktivierungszustand bleibt unverändert.":"Gesamtreinigung · Wird zunächst deaktiviert gespeichert.";
    for(const {i,b} of this.dayButtons||[]){
      const selected=draft?.repeat[i]==="1";
      b.classList.toggle("active",selected);b.setAttribute("aria-pressed",String(selected));b.disabled=!ready||!draft;
    }
    for(const {group,buttons,schedule} of this.scheduleRows||[]){
      group.hidden=!this.canEditSettings||!schedule.editable;
      for(const {button,op} of buttons)button.disabled=!ready||!!draft||(op==="toggle"&&!schedule.enabled&&schedule.repeat==="0000000");
    }
    this.$.scheduleNote.textContent=!this.canEditSettings?"Nur HA-Administratoren können Zeitpläne ändern.":!this.docked?"Zum Ändern muss der DEEBOT angedockt sein.":"Direkt im DEEBOT gespeichert. Neue Zeitpläne erst nach dem Speichern aktivieren.";
  }
  openSchedule(id){
    if(!this.scheduleReady||this.scheduleDraft)return;
    if(id===null){
      if(this.schedules.length>=10)return;
      this.scheduleDraft={id:null,time:"09:00",repeat:"1111111"};
    }else{
      const s=this.schedules.find(row=>row.id===id);
      if(!s?.editable)return;
      this.scheduleDraft={id:s.id,time:s.time,repeat:s.repeat};
    }
    this.$.scheduleTime.value=this.scheduleDraft.time;this.controls();
  }
  setScheduleDays(mask){
    if(!this.scheduleReady||!this.scheduleDraft||!(/^[01]{7}$/.test(mask)))return;
    this.scheduleDraft.repeat=mask;this.controls();
  }
  renderSettings(){
    if(!this.$?.scheduleList)return;
    this.$.scheduleList.replaceChildren();this.scheduleRows=[];
    const note=text=>{const p=document.createElement("p");p.className="settings-note";p.textContent=text;return p;};
    if(!this.schedules){this.$.scheduleList.append(note(this.scheduleError||"Zeitpläne noch nicht geladen."));return;}
    if(!this.schedules.length){this.$.scheduleList.append(note("Keine Zeitpläne gespeichert."));return;}
    for(const schedule of this.schedules){
      const row=document.createElement("div");row.className="native-schedule";
      const time=document.createElement("strong");time.textContent=schedule.time+" Uhr";
      const status=document.createElement("span");status.className="enabled-state"+(schedule.enabled?" on":"");status.textContent=schedule.enabled?"Aktiviert":"Deaktiviert";
      row.append(time,status,note(repeatLabel(schedule.repeat)+" · "+(schedule.mode==="auto"?"Gesamtreinigung":"Reinigungsart nicht bestätigt")));
      if(schedule.editable){
        const group=document.createElement("div");group.className="schedule-row-actions";
        const buttons=[["update","Bearbeiten"],["toggle",schedule.enabled?"Deaktivieren":"Aktivieren"],["delete","Löschen"]].map(([op,label])=>{
          const button=document.createElement("button");button.textContent=label;
          if(op==="delete")button.className="danger";
          button.setAttribute("aria-label",label+" "+schedule.time+" Uhr");
          button.onclick=()=>op==="update"?this.openSchedule(schedule.id):this.writeSchedule(op,schedule.id);
          group.append(button);return {button,op};
        });
        row.append(group);this.scheduleRows.push({group,buttons,schedule});
      }else row.append(note("Nur lesen · nicht unterstütztes Zeitplanformat"));
      this.$.scheduleList.append(row);
    }
  }
  async loadSettings(){
    if(!this.canRead||this.busy||this.tab!=="settings")return;
    this.busy=true;this.epoch++;this.quiet=null;this.quietDraft=null;this.quietRevision=null;this.schedules=null;this.scheduleRevision=null;this.scheduleDraft=null;this.quietError=null;this.scheduleError=null;
    this.resetQuietDraft();this.renderSettings();this.controls();this.message("Sperrzeiten und Zeitpläne werden gelesen …");
    try{
      const data=await this.ws("settings");this.applyPermissions(data);
      this.quiet=data.quiet||null;this.quietRevision=data.quiet_revision||null;this.quietError=data.quiet_error||null;
      this.schedules=Array.isArray(data.schedules)?data.schedules:null;this.scheduleRevision=data.schedule_revision||null;this.scheduleError=data.schedule_error||null;
      this.resetQuietDraft();this.renderSettings();
      this.message(this.quiet&&this.schedules?"Einstellungen direkt aus dem DEEBOT gelesen.":"Nicht alle Einstellungen konnten gelesen werden. Aktualisieren und prüfen.",this.quiet&&this.schedules?"ok":"error");
    }catch(e){this.handleAccessError(e);this.quietError=e.message||"Abruf fehlgeschlagen.";this.message(this.quietError,"error");}
    finally{this.busy=false;this.controls();}
  }
  async writeQuiet(toggle){
    if(!this.quietReady||(toggle?this.quietDirty:(!this.quietDirty||!this.quietTimesValid)))return;
    const text=toggle?(this.quiet.enabled?"Sperrzeit deaktivieren?":"Sperrzeit aktivieren?"):`Sperrzeit ${this.quietDraft.start}–${this.quietDraft.end} Uhr speichern?`;
    if(!confirm(text+" Der vorhandene Reinigungszeitplan bleibt unverändert."))return;
    const data=toggle?{revision:this.quietRevision,enabled:!this.quiet.enabled}:{revision:this.quietRevision,...this.quietDraft};
    this.busy=true;this.controls();this.message("Sperrzeit wird übertragen und zurückgelesen …");
    try{
      const result=await this.ws(toggle?"quiet_toggle":"quiet_save",data);this.applyPermissions(result);
      this.quiet=result.quiet;this.quietRevision=result.quiet_revision;this.quietError=null;this.resetQuietDraft();
      this.message(result.warning||"Sperrzeit gespeichert und vom DEEBOT bestätigt.","ok");
    }catch(e){
      this.handleAccessError(e);this.quiet=null;this.quietRevision=null;this.resetQuietDraft();
      this.quietError=e.message||"Schreibstatus unklar. Aktualisieren und prüfen.";this.message(this.quietError,"error");
    }finally{this.busy=false;this.controls();}
  }
  async writeSchedule(op,id){
    if(!this.scheduleReady)return;
    const draft=this.scheduleDraft;
    let data={revision:this.scheduleRevision,op}, text;
    if(op==="create"||op==="update"){
      if(!this.scheduleDraftValid||(op==="create")!==(!draft.id))return;
      if(op==="create"&&this.schedules.length>=10)return;
      if(op==="update"&&!this.schedules.find(s=>s.id===draft.id&&s.editable))return;
      data={...data,time:draft.time,repeat:draft.repeat};
      if(draft.id)data.schedule_id=draft.id;
      text=(draft.id?"Zeitplan ändern: ":"Deaktivierten Zeitplan erstellen: ")+draft.time+" Uhr · "+repeatLabel(draft.repeat)+"?";
    }else{
      if(draft||!["toggle","delete"].includes(op))return;
      const s=this.schedules.find(row=>row.id===id);
      if(!s?.editable)return;
      if(op==="toggle"&&!s.enabled&&s.repeat==="0000000")return;
      data.schedule_id=id;
      if(op==="toggle")data.enabled=!s.enabled;
      text="Zeitplan "+s.time+" Uhr "+(op==="delete"?"löschen":s.enabled?"deaktivieren":"aktivieren")+"?";
    }
    if(!confirm(text+" Vorher wird eine Sicherung erstellt."))return;
    this.busy=true;this.controls();this.message("Zeitplan wird im DEEBOT gespeichert und zurückgelesen …");
    try{
      const result=await this.ws("schedule_write",data);this.applyPermissions(result);
      if(!Array.isArray(result.schedules)||!result.schedule_revision)throw Error("Zeitplanstatus unklar.");
      this.schedules=result.schedules;this.scheduleRevision=result.schedule_revision;this.scheduleError=null;this.scheduleDraft=null;
      this.renderSettings();this.message(result.warning||"Zeitplan gespeichert und vom DEEBOT bestätigt.","ok");
    }catch(e){
      this.handleAccessError(e);this.schedules=null;this.scheduleRevision=null;this.scheduleDraft=null;
      this.scheduleError=e.message||"Schreibstatus unklar. Aktualisieren und prüfen.";this.renderSettings();this.message(this.scheduleError,"error");
    }finally{this.busy=false;this.controls();}
  }
  roomLabel(id){
    const name=this.roomsData?.room_names?.[id];
    return name?name+" (Raum "+id+")":"Raum "+id;
  }
  openDetails(){
    if(!this.canControl||!this.segmentsEntity||!this._hass?.states[this.segmentsEntity]||this.busy||this.dirty||this.quietDirty||!!this.scheduleDraft||this.drag||this.startPending||this.robotPending)return;
    this.dispatchEvent(new CustomEvent("hass-more-info",{detail:{entityId:this.segmentsEntity},bubbles:true,composed:true}));
  }
  async switchTab(tab){
    if(!this.canRead||this.busy||this.drag||tab===this.tab||(tab==="area"&&!this.canControl))return;
    if(this.dirty){this.message("Sperrflächen zuerst speichern oder verwerfen.","error");return;}
    if(this.quietDirty&&!confirm("Sperrzeit-Entwurf verwerfen?"))return;
    if(this.quietDirty)this.resetQuietDraft();
    if(this.scheduleDraft&&!confirm("Zeitplan-Entwurf verwerfen?"))return;
    this.scheduleDraft=null;
    this.tab=tab;this.mode="select";this.selected=null;this.area=null;this.roomSelected=null;
    this.drawZones();this.controls();
    if(tab==="settings"){await this.loadSettings();return;}
    if(!this.valid){this.message("Karte zuerst aktualisieren.","error");return;}
    if(tab==="rooms"){await this.loadRooms();return;}
    this.message(tab==="area"?"Rechteck auf der Karte aufziehen.":this.canEdit?"Sperrfläche auswählen oder neu einzeichnen.":"Sperrflächen werden angezeigt.","ok");
  }
  async loadRooms(){
    if(!this.canRead)return;
    this.busy=true;this.roomsData=null;this.roomSelected=null;this.controls();this.drawZones();
    this.message("Raumumrisse werden über Bumper gelesen …");
    try{
      const data=await this.ws("rooms");this.applyPermissions(data);this.roomsData=data;this.drawZones();
      this.message(Object.keys(this.roomsData.rooms).length?(this.canControl?"Raum antippen und Reinigung bestätigen.":"Raum antippen für Informationen."):"Keine Raumsegmente gefunden.","ok");
    }catch(e){this.handleAccessError(e);this.message(e.message||"Räume konnten nicht gelesen werden.","error");}
    finally{this.busy=false;this.controls();}
  }
  async startClean(){
    if(!this.canControl||!this.valid||!this.docked||this.busy||this.dirty||this.drag||this.startPending||this.robotPending||!["rooms","area"].includes(this.tab))return;
    const isRoom=this.tab==="rooms";
    const label=isRoom?this.roomLabel(this.roomSelected):"eingezeichnetes Rechteck";
    const extra=isRoom?{room_id:this.roomSelected,room_revision:this.roomsData?.revision}:{rectangle:this.area};
    if(isRoom?(!this.roomsData?.rooms?.[this.roomSelected]||!extra.room_revision):!this.area)return;
    if(!confirm(label+" jetzt mit einem Durchgang reinigen? Die Sperrflächen bleiben unverändert."))return;
    this.busy=true;this.startPending=true;this.epoch++;this.controls();this.message("Starte Reinigung und prüfe Zielmodus …");
    try{
      const data=await this.ws("clean",{revision:this.revision,map_id:this.mapId,...extra});
      this.applyPermissions(data);
      this.message(data.verified?"Reinigungsmodus und Ziel durch DEEBOT bestätigt.":data.warning||"Startstatus unklar. Roboter beobachten.",data.verified?"ok":"error");
    }catch(e){this.handleAccessError(e);this.message(e.message||"Startstatus unklar. Roboter prüfen und nicht erneut starten.","error");}
    finally{
      this.busy=false;this.controls();
      clearTimeout(this.startTimer);
      this.startTimer=setTimeout(()=>{this.startPending=false;this.controls();},20000);
      if(this.isConnected&&!this.dirty)this.refreshImage();
    }
  }
  robotMessage(text,error=false){
    if(!this.$)return;
    this.$.robotFeedback.hidden=!text;
    this.$.robotFeedback.textContent=text;
    this.$.robotFeedback.classList.toggle("error",error);
  }
  async robotAction(service){
    if(!this.canControl||!this.vacuumEntity||this.robotPending||!service)return;
    const state=this.vacuumState,rc=robotControls(state);
    if(service==="start"){
      if(rc.primary!=="start"||this.busy||this.dirty||this.quietDirty||!!this.scheduleDraft||this.drag||this.startPending)return;
      const question=state==="paused"?"Reinigung über Home Assistant fortsetzen? Bei diesem DEEBOT könnte der native Startbefehl stattdessen eine Gesamtreinigung starten.":"Gesamtreinigung starten? Eine ausgewählte Raum- oder Rechteckfläche bleibt hierbei unberücksichtigt.";
      if(!confirm(question))return;
    }else if(service==="pause"){
      if(rc.primary!=="pause")return;
    }else if(service==="stop"){
      if(!rc.stop)return;
    }else if(service==="return_to_base"){
      if(!rc.dock)return;
    }else return;
    const requestId=++this.robotSequence;
    clearTimeout(this.robotTimer);this.robotPending=true;this.robotRequestState=state;this.controls();
    this.robotMessage("Befehl wird an Home Assistant gesendet …");
    try{
      await this._hass.callService("vacuum",service,{entity_id:this.vacuumEntity});
      if(requestId!==this.robotSequence)return;
      if(service==="start"&&state!=="paused"){this.roomSelected=null;this.area=null;this.drawZones();}
      const messages={start:"Reinigungsstart angefordert.",pause:"Pause angefordert.",stop:"Stopp angefordert.",return_to_base:"Rückkehr zur Station angefordert."};
      this.robotMessage(messages[service]);
    }catch(e){if(requestId===this.robotSequence)this.robotMessage(e.message||"Roboterbefehl fehlgeschlagen.",true);}
    finally{
      if(requestId!==this.robotSequence)return;
      clearTimeout(this.robotTimer);
      if(this.vacuumState!==state)this.robotPending=false;
      this.robotTimer=setTimeout(()=>{this.robotPending=false;this.controls();},8000);
      this.controls();
    }
  }
  ws(type,extra={}){return this._hass.callWS({type:DOMAIN+"/"+type,...extra});}
  applyPermissions(data){
    // The backend is the source of truth; old/missing flags fail closed.
    const p=data.permissions||{};
    this.permissions={read:p.read===true,control:p.control===true,edit_boundaries:p.edit_boundaries===true,edit_settings:p.edit_settings===true};
    this.segmentsEntity=data.segments_entity||null;
    if(!this.canEdit){this.rows=clone(this.original);this.selected=null;this.mode="select";}
    if(!this.canControl){this.area=null;if(this.tab==="area")this.tab="boundaries";}
    if(!this.canEditSettings){if(this.quietDirty)this.resetQuietDraft();this.scheduleDraft=null;}
    if(!this.canRead)throw Error("Keine Leseberechtigung oder veraltete Integration. Bitte aktualisieren.");
  }
  handleAccessError(e){
    if(e?.code!=="unauthorized")return;
    this.permissions={read:false,control:false,edit_boundaries:false,edit_settings:false};
    this.valid=false;this.rows=[];this.original=[];this.roomsData=null;this.area=null;
    this.selected=null;this.roomSelected=null;this.mode="select";this.revision=null;
    this.imageEntity=null;this.vacuumEntity=null;this.segmentsEntity=null;
    this.quiet=null;this.quietDraft=null;this.quietRevision=null;this.schedules=null;this.scheduleRevision=null;this.scheduleDraft=null;this.quietError=null;this.scheduleError=null;
    this.renderSettings();
    if(this.blob){URL.revokeObjectURL(this.blob);this.blob=null;}
    if(this.$){this.$.background.removeAttribute("href");this.drawZones();}
  }
  async load(){
    if(this.busy||!this._hass)return;
    this.busy=true;this.epoch++;this.controls();this.message("Sperrflächen und SVG werden gelesen …");
    try {const data=await this.ws("get");this.install(data);if(this.valid&&this.tab==="rooms")await this.loadRooms();}
    catch(e){this.valid=false;this.handleAccessError(e);this.message(e.message||"Abruf fehlgeschlagen.","error");}
    finally{this.busy=false;this.controls();}
  }
  install(data){
    if ((this.config.image_entity && this.config.image_entity !== data.image_entity)
        || (this.config.vacuum_entity && this.config.vacuum_entity !== data.vacuum_entity)) {
      throw new Error("Die Kartenkonfiguration passt nicht zum eingerichteten Gerät.");
    }
    this.applyPermissions(data);
    this.imageEntity=data.image_entity;this.vacuumEntity=data.vacuum_entity;
    this.rows=Object.entries(data.boundaries).map(([key,coords])=>({key,coords}));
    this.original=clone(this.rows);this.mapId=data.map_id;this.revision=data.revision;
    this.selected=null;this.mode="select";this.valid=false;this.area=null;this.roomSelected=null;this.roomsData=null;
    if(data.svg) this.applySvg(data.svg);
    else {this.$.background.removeAttribute("href");this.drawZones();}
    if(this.valid)this.message(data.warning||(this.tab==="area"?"Rechteck aufziehen.":this.canEdit?"Bereit. Sperrflächen auswählen oder neu einzeichnen.":"Bereit. Sperrflächen werden angezeigt."),"ok");
    else this.message(data.warning||"SVG und Sperrflächen stimmen nicht überein. Ecovacs neu laden, dann aktualisieren.","error");
  }
  applySvg(source){
    this.valid=false;
    const doc=new DOMParser().parseFromString(source,"image/svg+xml");
    const root=doc.documentElement;
    if(root.localName!=="svg"||doc.querySelector("parsererror")) throw new Error("Das Kartenbild ist kein gültiges SVG.");
    const v=(root.getAttribute("viewBox")||"").trim().split(/[ ,]+/).map(Number);
    if(v.length!==4||!v.every(Number.isFinite)||v[2]<=0||v[3]<=0)throw new Error("SVG ohne gültige Koordinaten.");
    this.view=v;this.$.map.setAttribute("viewBox",v.join(" "));
    this.$.map.style.aspectRatio=v[2]+"/"+v[3];
    for(const [k,n] of Object.entries({x:v[0],y:v[1],width:v[2],height:v[3]}))this.$.background.setAttribute(k,n);
    // Compare the actual rendered paths against the known robot coordinates.
    const paths=[...root.querySelectorAll("g.w path.v")];
    const actual=[];
    this.$.measure.replaceChildren();
    for(const p of paths){
      const temp=node("path",{d:p.getAttribute("d")||""});
      this.$.measure.append(temp);
      const b=temp.getBBox();actual.push([b.x,b.y,b.x+b.width,b.y+b.height]);
    }
    this.$.measure.replaceChildren();
    const matching=[0,90,180,270].filter(r=>{
      if(actual.length!==this.original.length||!actual.length)return false;
      const remaining=actual.slice();
      for(const row of this.original){
        const index=remaining.findIndex(b=>near(b,bounds(pairs(row.coords,r))));
        if(index<0)return false;remaining.splice(index,1);
      }
      return true;
    });
    this.rotation=matching.length===1?matching[0]:null;
    this.valid=this.rotation!==null;
    if(this.valid)for(const p of paths)p.remove(); // preserve other map layers; replace only virtual walls
    const blob=new Blob([new XMLSerializer().serializeToString(root)],{type:"image/svg+xml"});
    const old=this.blob;this.blob=URL.createObjectURL(blob);
    this.$.background.setAttribute("href",this.blob);
    if(old)URL.revokeObjectURL(old);
    this.drawZones();
  }
  async refreshImage(){
    if(this.tab==="settings"||!this.canRead||this.busy||this.dirty||this.drag||!this.isConnected||this.mode!=="select")return;
    const epoch=this.epoch;
    try{
      const data=await this.ws("map");
      if(this.tab==="settings"||epoch!==this.epoch||this.dirty||this.busy||this.drag||this.mode!=="select")return;
      this.applyPermissions(data);
      this.applySvg(data.svg);this.controls();
      if(!this.valid)this.message("Kartendaten geändert. Bitte aktualisieren.","error");
    }catch(e){this.valid=false;this.handleAccessError(e);this.controls();this.message(e.message||"SVG-Aktualisierung fehlgeschlagen. Bitte aktualisieren.","error");}
  }
  changed(){this.drawZones();this.controls();if(this.dirty)this.message(this.docked?"Änderungen nur als Vorschau. Speichern zum Übertragen.":"Änderungen als Vorschau. Zum Speichern zuerst andocken.");}
  drawZones(){
    if(!this.$)return;
    const g=this.$.zones;g.replaceChildren();
    const rg=this.$.rooms,tg=this.$.target;rg.replaceChildren();tg.replaceChildren();
    if(!this.valid||!this.view)return;
    if(this.tab==="rooms"&&this.roomsData){
      for(const [id,coords] of Object.entries(this.roomsData.rooms)){
        const p=pairs(coords,this.rotation);
        const b=bounds(p),selected=id===this.roomSelected;
        const color=roomColors[Number(id)%roomColors.length]||roomColors[0];
        const poly=node("polygon",{points:p.map(x=>x.join(",")).join(" "),fill:selected?"#27c26b":color,
          "fill-opacity":selected?.72:.38,stroke:selected?"#a8ffd0":color,"stroke-width":selected?2.5:1.2,
          "vector-effect":"non-scaling-stroke","data-room":id,"pointer-events":"visiblePainted"});
        poly.style.cursor="pointer";rg.append(poly);
        const txt=node("text",{x:(b[0]+b[2])/2,y:(b[1]+b[3])/2,"font-size":Math.max(3,Math.min(5,this.view[2]/36)),
          "font-weight":"bold","text-anchor":"middle","dominant-baseline":"middle",fill:"#fff",stroke:"#202020","stroke-width":.6,
          "paint-order":"stroke","pointer-events":"none"});
        const label=this.roomsData.room_names?.[id];
        txt.textContent=label&&label.length<=16?label:id;rg.append(txt);
      }
    }
    if(this.tab==="area"&&this.area){
      const b=bounds(pairs(this.area,this.rotation));
      tg.append(node("rect",{x:b[0],y:b[1],width:b[2]-b[0],height:b[3]-b[1],fill:"#22c55e","fill-opacity":.28,stroke:"#22c55e",
        "stroke-width":2,"stroke-dasharray":"5 3","vector-effect":"non-scaling-stroke","pointer-events":"none"}));
    }
    const h=Math.max(1.25,Math.min(3,this.view[2]/65));
    for(const row of this.rows){
      const p=pairs(row.coords,this.rotation), sel=this.canEdit&&this.tab==="boundaries"&&row.key===this.selected;
      const shape=node(p.length===2?"polyline":"polygon",{
        points:p.map(x=>x.join(",")).join(" "),
        fill:p.length===2?"none":sel?"#00aaff44":"#f0000030",
        stroke:sel?"#03a9f4":"#f00000","stroke-width":sel?2:1.5,
        "stroke-dasharray":sel?"none":"4 3","vector-effect":"non-scaling-stroke",
        "pointer-events":this.canEdit&&this.tab==="boundaries"?"visiblePainted":"none","data-key":row.key
      });
      shape.style.cursor=this.canEdit&&this.tab==="boundaries"?"move":"default";g.append(shape);
      const b=bounds(p);
      const text=node("text",{x:(b[0]+b[2])/2,y:(b[1]+b[3])/2,"text-anchor":"middle","dominant-baseline":"middle",
        "font-size":h*1.8,"font-weight":"bold",fill:sel?"#fff":"#ffbbbb",stroke:"#202020","stroke-width":0.45,"paint-order":"stroke",
        "pointer-events":"none"});
      text.textContent=row.key.startsWith("neu")?"+":row.key;if(this.tab==="boundaries")g.append(text);
      if(sel&&rectangle(row.coords)){
        const corners=[[b[0],b[1]],[b[2],b[1]],[b[2],b[3]],[b[0],b[3]]];
        corners.forEach((p,i)=>{
          const c=node("circle",{cx:p[0],cy:p[1],r:h,fill:"#03a9f4",stroke:"#fff","stroke-width":1,"vector-effect":"non-scaling-stroke","data-key":row.key,"data-handle":i});
          c.style.cursor="nwse-resize";g.append(c);
        });
      }
    }
  }
  point(event){
    const p=new DOMPoint(event.clientX,event.clientY).matrixTransform(this.$.map.getScreenCTM().inverse());
    const [x,y,w,h]=this.view;
    return [Math.min(x+w,Math.max(x,p.x)),Math.min(y+h,Math.max(y,p.y))];
  }
  down(e){
    if(this.tab==="settings"||!this.canRead||!this.valid||this.busy||this.drag||e.button!==0||(this.tab==="boundaries"&&!this.canEdit)||(this.tab==="area"&&!this.canControl))return;
    e.preventDefault();
    const point=this.point(e), key=e.target.getAttribute("data-key");
    if(this.tab==="rooms"){
      const room=e.target.getAttribute("data-room");
      this.roomSelected=this.roomsData&&room!==null&&Object.hasOwn(this.roomsData.rooms,room)?room:null;
      this.drawZones();this.controls();return;
    }
    if(this.tab==="area"){
      const before=this.area;
      this.area=cleanRectCoords(point,point,this.rotation);
      this.drag={kind:"cleanArea",start:point,before,id:e.pointerId};
      this.$.map.setPointerCapture(e.pointerId);this.drawZones();this.controls();return;
    }
    const before=clone(this.rows);
    if(this.mode==="draw"){
      this.selected="neu"+(++this.serial);
      this.rows.push({key:this.selected,coords:rectCoords(point,point,this.rotation)});
      this.drag={kind:"draw",start:point,key:this.selected,before,id:e.pointerId};
    }else if(key){
      this.selected=key;
      const row=this.rows.find(r=>r.key===key), p=pairs(row.coords,this.rotation);
      const b=bounds(p);
      const handle=e.target.getAttribute("data-handle");
      const corners=[[b[0],b[1]],[b[2],b[1]],[b[2],b[3]],[b[0],b[3]]];
      this.drag={kind:handle!==null?"resize":"move",opposite:handle!==null?corners[(Number(handle)+2)%4]:null,
        key,start:point,before,coords:row.coords.slice(),id:e.pointerId};
    }else{this.selected=null;this.drawZones();this.controls();return;}
    this.$.map.setPointerCapture(e.pointerId);this.drawZones();this.controls();
  }
  move(e){
    if(!this.drag||e.pointerId!==this.drag.id)return;
    e.preventDefault();
    const d=this.drag, point=this.point(e);
    if(d.kind==="cleanArea"){
      this.area=cleanRectCoords(d.start,point,this.rotation);this.drawZones();this.controls();return;
    }
    const row=this.rows.find(r=>r.key===d.key);
    if(d.kind==="draw")row.coords=rectCoords(d.start,point,this.rotation);
    else if(d.kind==="resize")row.coords=rectCoords(d.opposite,point,this.rotation);
    else{
      const b=bounds(pairs(d.coords,this.rotation)), v=this.view;
      const dx=Math.max(v[0]-b[0],Math.min(v[0]+v[2]-b[2],point[0]-d.start[0]));
      const dy=Math.max(v[1]-b[1],Math.min(v[1]+v[3]-b[3],point[1]-d.start[1]));
      const orig=raw(0,0,this.rotation), delta=raw(dx,dy,this.rotation);
      row.coords=d.coords.map((n,i)=>n+delta[i%2]-orig[i%2]);
    }
    this.drawZones();
  }
  up(e,cancel){
    if(!this.drag||e.pointerId!==this.drag.id)return;
    const d=this.drag;
    if(!cancel)this.move(e);
    if(d.kind==="cleanArea"){
      if(cancel||!this.area||Math.abs(this.area[2]-this.area[0])<100||Math.abs(this.area[3]-this.area[1])<100)this.area=d.before;
      this.drag=null;
      if(this.$.map.hasPointerCapture(e.pointerId))this.$.map.releasePointerCapture(e.pointerId);
      this.drawZones();this.controls();return;
    }
    const row=this.rows.find(r=>r.key===d.key);
    const b=bounds(pairs(row.coords,this.rotation));
    if(cancel||((d.kind==="draw"||d.kind==="resize")&&(b[2]-b[0]<2||b[3]-b[1]<2))){
      this.rows=d.before;
      if(d.kind==="draw")this.selected=null;
    }
    this.drag=null;this.mode="select";
    if(this.$.map.hasPointerCapture(e.pointerId))this.$.map.releasePointerCapture(e.pointerId);
    this.changed();
  }
  async save(){
    if(!this.canEdit||!this.valid||!this.dirty||!this.docked||this.busy||this.drag||this.startPending||this.robotPending)return;
    if(!confirm("Alle "+this.rows.length+" dargestellten Sperrflächen an den DEEBOT übertragen? Die IDs werden neu vergeben. Vorher wird eine Sicherung erstellt."))return;
    this.busy=true;this.epoch++;this.controls();this.message("Sichere aktuelle Liste, schreibe und prüfe Rückantwort …");
    try{
      const data=await this.ws("save",{revision:this.revision,map_id:this.mapId,shapes:this.rows.map(r=>r.coords)});
      this.install(data);
      this.message(this.valid?"Gespeichert und durch Rücklesen verifiziert. "+(data.warning||""):"Gespeichert und verifiziert; SVG noch nicht synchron. Neu laden.",this.valid?"ok":"error");
    }catch(e){this.valid=false;this.handleAccessError(e);this.message((e.message||"Schreibstatus unklar.")+" Erst neu laden und prüfen.","error");}
    finally{this.busy=false;this.controls();}
  }
}
if(!customElements.get("deebot-boundary-editor-card"))customElements.define("deebot-boundary-editor-card",DeebotBoundaryEditorCard);
window.customCards=window.customCards||[];
window.customCards.push({type:"deebot-boundary-editor-card",name:"DEEBOT Karteneditor",description:"Lokale Sperrflächen, Raum- und Bereichsreinigung über Bumper"});
