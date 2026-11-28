"""Build a single-file 3D viewer (three.js) for data/minseon-slot-candidates/sim.json.

Run: python3 minseon/sim_viewer.py   ->  data/minseon-slot-candidates/sim_viewer.html
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/minseon-slot-candidates"

PAGE = r"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Slot Simulation</title>
<style>
:root{--bg:#f6f5f2;--panel:#fff;--fg:#1d1d1b;--mut:#6b6a66;--line:#e2e0da;--ok:#2f8f4e;--bad:#c2410c;--warn:#b7791f;--acc:#2563eb;--chip:#efede8}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#121212;--panel:#1c1c1b;--fg:#ecebe8;--mut:#9a9892;--line:#2e2d2a;--ok:#4ade80;--bad:#fb923c;--warn:#facc15;--acc:#60a5fa;--chip:#2a2927}}
:root[data-theme="dark"]{--bg:#121212;--panel:#1c1c1b;--fg:#ecebe8;--mut:#9a9892;--line:#2e2d2a;--ok:#4ade80;--bad:#fb923c;--warn:#facc15;--acc:#60a5fa;--chip:#2a2927}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.45 system-ui,-apple-system,"Apple SD Gothic Neo",sans-serif}
header{padding:16px 16px 8px}h1{font-size:20px;margin:0 0 4px}.sub{color:var(--mut);font-size:13px}
.wrap{display:grid;grid-template-columns:minmax(0,1fr) 380px;gap:12px;padding:8px 16px 16px}
@media (max-width:900px){.wrap{grid-template-columns:1fr}}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:12px}
#view{position:relative;height:620px;padding:0;overflow:hidden}#view canvas{display:block;width:100%;height:100%}
@media (max-width:900px){#view{height:420px}}
.hud{position:absolute;left:10px;bottom:10px;right:10px;display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.hud .lab{background:color-mix(in srgb,var(--panel) 88%,transparent);border:1px solid var(--line);border-radius:6px;padding:4px 8px;font-size:12px;flex:1;min-width:200px}
button{font:inherit;border:1px solid var(--line);background:var(--chip);color:var(--fg);border-radius:6px;padding:5px 10px;cursor:pointer}
button.on{background:var(--acc);color:#fff;border-color:var(--acc)}
input[type=range]{flex:2;min-width:140px}
.seg{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0 10px}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{padding:6px 4px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{color:var(--mut);font-weight:500;font-size:12px}tr.sel{background:color-mix(in srgb,var(--acc) 12%,transparent)}tr{cursor:pointer}
.ok{color:var(--ok);font-weight:600}.bad{color:var(--bad);font-weight:600}.warn{color:var(--warn)}
h2{font-size:15px;margin:2px 0 6px}.note{color:var(--mut);font-size:12px}.legend span{display:inline-block;margin-right:10px;font-size:12px}
.sw{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:4px;vertical-align:-1px}
ul{padding-left:18px;margin:6px 0}#why{font-size:12px;word-break:break-word}
</style>
<script type="importmap">{"imports":{"three":"https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js","three/addons/":"https://cdn.jsdelivr.net/npm/three@0.160.0/examples/jsm/"}}</script>
</head><body>
<header><h1>놓을 칸 시뮬레이션 — GoFa 집기·운반·놓기</h1>
<div class="sub">팀 시뮬레이터(src/paving/robot/sim.py)와 실제 실행 순서(run.lay_stone)로 계산. 좌표는 ABB 로봇 기준 mm. 만든 시각: <span id="made"></span></div></header>
<div class="wrap">
 <div class="card" id="view"><div class="hud"><button id="play">▶ 재생</button><input id="t" type="range" min="0" max="0" value="0"><div class="lab" id="label">—</div></div></div>
 <div>
  <div class="card"><h2>PavingServer 높이 하한</h2>
   <div class="seg" id="floors"></div>
   <div id="floorNote" class="note"></div></div>
  <div class="card" style="margin-top:12px"><h2>후보 칸</h2>
   <table><thead><tr><th>칸</th><th>결과</th><th>시간</th><th>손목</th><th title="Johan이 28일 잰 놓기 높이(툴 z −277) 대비 우리 계산 높이">높이차*</th><th title="사진 6장 간 좌표 차이">사진차</th></tr></thead><tbody id="rows"></tbody></table>
   <div class="note" style="margin-top:6px">* 높이차: 우리 계산 놓기 높이 − Johan 실측(−277). 양수면 계획이 더 높음 → 그만큼 위에서 놓게 됨.</div>
   <div id="why" class="note" style="margin-top:8px"></div></div>
  <div class="card" style="margin-top:12px"><h2>범례</h2><div class="legend">
   <span><i class="sw" style="background:#8aa0b8"></i>깔린 돌</span><span><i class="sw" style="background:#3fb36b"></i>후보(통과)</span>
   <span><i class="sw" style="background:#e0662a"></i>후보(실패)</span><span><i class="sw" style="background:#f5c542"></i>선택</span>
   <span><i class="sw" style="background:#c9b089"></i>돌 더미 집기 위치</span><span><i class="sw" style="background:#b05bd6"></i>맨홀</span></div>
   <div class="note">마우스: 드래그 회전 · 휠 확대 · 오른쪽 드래그 이동. 로봇 베이스는 원점의 회색 원기둥. Husky 몸체는 그리지 않았어요(치수 미확인).</div></div>
  <div class="card" style="margin-top:12px"><h2>이 시뮬레이션이 보는 것 / 못 보는 것</h2>
   <ul class="note"><li>본다: 팔이 닿는지, 관절 한계, 직선 이동 중 손목 뒤집힘, 작업 범위(높이 하한), 운반 높이 규칙, 이동 시간</li>
   <li>못 본다: 베드 지도의 실제 mm 오차, 흡착, Husky·더미·옆 돌과의 충돌, 카메라가 옆 돌에 닿는지</li>
   <li>가정: 집기 = Johan이 가르친 row_pick, 놓기 방향 = row_place 방향을 칸 각도로 회전, 흡착컵 길이 71.5 mm, 컵 오프셋 30 mm</li></ul></div>
 </div>
</div>
<script id="data" type="application/json">__DATA__</script>
<script type="module">
import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
const D=JSON.parse(document.getElementById('data').textContent);
document.getElementById('made').textContent=D.made;
const css=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim();
let floor=D.floors[1], sel=D.candidates[0].order, frames=[], fi=0, playing=false;
const run=(o,f)=>D.runs.find(r=>r.order===o&&r.floor===f);
// ---------- UI
const fe=document.getElementById('floors');
D.floors.forEach(f=>{const b=document.createElement('button');b.textContent=D.floor_names[String(f.toFixed(1))]??D.floor_names[String(f)]??f;b.onclick=()=>{floor=f;refresh()};b.dataset.f=f;fe.appendChild(b)});
function refresh(){
 [...fe.children].forEach(b=>b.classList.toggle('on',+b.dataset.f===floor));
 const okN=D.candidates.filter(c=>run(c.order,floor).ok).length;
 document.getElementById('floorNote').innerHTML=`하한 <b>${floor>0?'+':''}${floor} mm</b>: 후보 ${D.candidates.length}칸 중 <b class="${okN?'ok':'bad'}">${okN}칸 통과</b>.`+(floor>0?' 지금 실제 컨트롤러 설정. 돌 더미(툴 z −121)와 베드(약 −270)가 모두 하한 아래라 움직이기 전에 거부됩니다.':' 놓기 툴 높이 최저 '+Math.min(...D.candidates.map(c=>run(c.order,floor).place_tool[2])).toFixed(0)+' mm.');
 const tb=document.getElementById('rows');tb.innerHTML='';
 D.candidates.forEach(c=>{const r=run(c.order,floor);const tr=document.createElement('tr');if(c.order===sel)tr.className='sel';
  const h=r.seat_above_johan_mm;const hc=Math.abs(h)>20?'bad':Math.abs(h)>10?'warn':'';
  tr.innerHTML=`<td><b>#${c.order}</b> ${c.type==='square'?'□':'▭'} ${c.angle_plan_deg}°</td><td class="${r.ok?'ok':'bad'}">${r.ok?'통과':'실패'}</td><td>${r.ok?r.motion_s+' s':'—'}</td><td>${r.wrist_turn_deg>0?'+':''}${r.wrist_turn_deg}°</td><td class="${hc}">${h>0?'+':''}${h}</td><td class="${c.view_spread_mm>25?'warn':''}">${c.view_spread_mm}</td>`;
  tr.onclick=()=>{sel=c.order;refresh()};tb.appendChild(tr)});
 const r=run(sel,floor);
 document.getElementById('why').innerHTML=`<b>#${sel}</b> 놓기 툴 위치 (${r.place_tool.join(', ')}) · 운반 높이 ${r.carry_z} · `+(r.ok?`관절 범위 ${r.joint_range.map((v,i)=>'J'+(i+1)+' '+v[0]+'…'+v[1]).join(', ')}`:`<span class="bad">${r.result}</span>`);
 paintSlots();loadFrames(r);
}
// ---------- 3D
const view=document.getElementById('view');
const renderer=new THREE.WebGLRenderer({antialias:true});renderer.setPixelRatio(devicePixelRatio);view.prepend(renderer.domElement);
const scene=new THREE.Scene();
const cam=new THREE.PerspectiveCamera(45,1,10,20000);cam.up.set(0,0,1);cam.position.set(-1600,-2600,1700);
const ctl=new OrbitControls(cam,renderer.domElement);ctl.target.set(0,-700,-250);ctl.update();
scene.add(new THREE.HemisphereLight(0xffffff,0x666655,1.1));const dl=new THREE.DirectionalLight(0xffffff,1.2);dl.position.set(-1000,-2000,3000);scene.add(dl);
function bg(){scene.background=new THREE.Color(css('--bg'))}bg();matchMedia('(prefers-color-scheme: dark)').addEventListener('change',()=>{bg();refresh()});
function resize(){const w=view.clientWidth,h=view.clientHeight;renderer.setSize(w,h);cam.aspect=w/h;cam.updateProjectionMatrix()}new ResizeObserver(resize).observe(view);
const V=p=>new THREE.Vector3(p[0],p[1],p[2]);
const S=D.scene;
const topZ=S.rim.reduce((a,p)=>a+p[2],0)/4;
// sand: bed plane 78 mm below the finished top
{const sh=new THREE.Shape(S.rim.map(p=>new THREE.Vector2(p[0],p[1])));const g=new THREE.ShapeGeometry(sh);const m=new THREE.Mesh(g,new THREE.MeshLambertMaterial({color:0x9a958a,side:THREE.DoubleSide}));m.position.z=topZ-78;scene.add(m);
 const rim=new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(S.rim.map(V)),new THREE.LineBasicMaterial({color:0x7c3aed}));scene.add(rim)}
scene.add(new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(S.manhole.map(V)),new THREE.LineBasicMaterial({color:0xb05bd6})));
function slab(poly,h,color,opacity=1){const sh=new THREE.Shape(poly.map(p=>new THREE.Vector2(p[0],p[1])));const g=new THREE.ExtrudeGeometry(sh,{depth:h,bevelEnabled:false});
 const m=new THREE.Mesh(g,new THREE.MeshLambertMaterial({color,transparent:opacity<1,opacity}));m.position.z=poly.reduce((a,p)=>a+p[2],0)/4-h;return m}
const laid=new THREE.Group(),plan=new THREE.Group();scene.add(laid,plan);
S.stones.forEach(s=>{if(s.laid)laid.add(slab(s.poly,78,0x8aa0b8));else plan.add(new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(s.poly.map(V)),new THREE.LineBasicMaterial({color:0x8d8a83,transparent:true,opacity:.35})))});
const slots=new THREE.Group();scene.add(slots);
function paintSlots(){slots.clear();D.candidates.forEach(c=>{const s=S.stones.find(x=>x.order===c.order);const r=run(c.order,floor);
 const col=c.order===sel?0xf5c542:(r.ok?0x3fb36b:0xe0662a);const m=slab(s.poly,78,col,c.order===sel?.85:.55);slots.add(m)})}
// pile pick block and robot base
{const b=new THREE.Mesh(new THREE.BoxGeometry(95,195,78),new THREE.MeshLambertMaterial({color:0xc9b089}));b.position.set(S.pick[0],S.pick[1],S.pick[2]-39);scene.add(b);
 const base=new THREE.Mesh(new THREE.CylinderGeometry(110,110,120,32),new THREE.MeshLambertMaterial({color:0x9ca3af}));base.rotation.x=Math.PI/2;base.position.z=-60;scene.add(base)}
scene.add(new THREE.AxesHelper(300));
// arm
const arm=new THREE.Group();scene.add(arm);const armMat=new THREE.MeshLambertMaterial({color:0xe5e7eb}),jointMat=new THREE.MeshLambertMaterial({color:0x374151});
const held=new THREE.Mesh(new THREE.BoxGeometry(195,95,78),new THREE.MeshLambertMaterial({color:0xd6b98a}));scene.add(held);held.visible=false;
let trail=null;
function seg(a,b,r){const d=new THREE.Vector3().subVectors(b,a);const L=d.length();if(L<1)return null;const m=new THREE.Mesh(new THREE.CylinderGeometry(r,r,L,14),armMat);
 m.position.copy(a).addScaledVector(d,.5);m.quaternion.setFromUnitVectors(new THREE.Vector3(0,1,0),d.normalize());return m}
function drawArm(pts){arm.clear();const P=pts.map(V);for(let i=0;i<P.length-1;i++){const m=seg(P[i],P[i+1],i<3?55:40);if(m)arm.add(m)}
 P.forEach((p,i)=>{if(i>0&&i<P.length-1){const s=new THREE.Mesh(new THREE.SphereGeometry(i<4?62:46,16,12),jointMat);s.position.copy(p);arm.add(s)}});
 const tool=P[P.length-1];const cup=new THREE.Mesh(new THREE.BoxGeometry(60,190,71.5),new THREE.MeshLambertMaterial({color:0x111827}));cup.position.set(tool.x,tool.y,tool.z-36);arm.add(cup);return tool}
function loadFrames(r){frames=[];let label='',vac=false;const c=D.candidates.find(x=>x.order===r.order);
 for(const f of r.frames){if(Array.isArray(f))frames.push({pts:f,label,vac});else if('label' in f)label=f.label;else if('vacuum' in f)vac=f.vacuum}
 const t=document.getElementById('t');t.max=Math.max(0,frames.length-1);fi=Math.min(fi,frames.length-1);if(fi<0)fi=0;
 held.rotation.z=c.base_yaw_deg*Math.PI/180;
 if(trail)scene.remove(trail);if(frames.length){trail=new THREE.Line(new THREE.BufferGeometry().setFromPoints(frames.map(f=>V(f.pts[f.pts.length-1]))),new THREE.LineBasicMaterial({color:0x2563eb}));scene.add(trail)}
 show(fi)}
function show(i){fi=i;document.getElementById('t').value=i;const L=document.getElementById('label');
 if(!frames.length){arm.clear();held.visible=false;L.textContent='이 하한에서는 움직이기 전에 거부됨';return}
 const f=frames[i];const tool=drawArm(f.pts);
 // a stone hangs from the cups between suction on (at the pile) and release (at the slot)
 const r=run(sel,floor);const after=frames.slice(0,i+1);const pickedAt=frames.findIndex(x=>x.vac);
 held.visible=f.vac&&pickedAt>=0&&i>pickedAt;held.position.set(tool.x,tool.y,tool.z-71.5-39);
 L.textContent=`${i+1}/${frames.length} · ${f.label||'시작 자세'}${f.vac?' · 흡착 ON':''}`}
document.getElementById('t').oninput=e=>{playing=false;pb();show(+e.target.value)};
const pb=()=>document.getElementById('play').textContent=playing?'❚❚ 정지':'▶ 재생';
document.getElementById('play').onclick=()=>{if(fi>=frames.length-1)fi=0;playing=!playing;pb()};
let last=0;function loop(t){requestAnimationFrame(loop);if(playing&&t-last>45&&frames.length){last=t;if(fi<frames.length-1)show(fi+1);else{playing=false;pb()}}ctl.update();renderer.render(scene,cam)}
resize();refresh();requestAnimationFrame(loop);
</script>
<noscript>이 화면은 JavaScript와 인터넷(three.js 불러오기)이 필요해요.</noscript>
</body></html>"""


def main():
    data = json.loads((OUT / "sim.json").read_text())
    data["floor_names"] = {str(k): v for k, v in data["floor_names"].items()}
    html = PAGE.replace("__DATA__", json.dumps(data).replace("</", "<\\/"))
    (OUT / "sim_viewer.html").write_text(html)
    print("wrote", OUT / "sim_viewer.html", round(len(html) / 1e6, 2), "MB")


if __name__ == "__main__":
    main()
