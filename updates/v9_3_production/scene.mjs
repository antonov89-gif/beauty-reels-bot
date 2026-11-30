// Offline, deterministic conceptual astronomy animation; not literal scale.
import * as THREE from 'three';
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';
import {RGBELoader} from 'three/addons/loaders/RGBELoader.js';
const cfg=window.RENDER_CONFIG;
const renderer=new THREE.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});
renderer.setSize(cfg.width,cfg.height); renderer.setPixelRatio(1);
renderer.toneMapping=THREE.ACESFilmicToneMapping;renderer.toneMappingExposure=1.25;
renderer.outputColorSpace=THREE.SRGBColorSpace;
renderer.shadowMap.enabled=true;renderer.shadowMap.type=THREE.PCFSoftShadowMap;
document.body.style.margin='0';document.body.style.background='#030716'; document.body.appendChild(renderer.domElement);
const overlay=(top,size,color,weight='600')=>{let e=document.createElement('div');Object.assign(e.style,{position:'absolute',top,left:'6%',right:'6%',textAlign:'center',fontFamily:'Arial,sans-serif',fontSize:`${cfg.width*size}px`,fontWeight:weight,letterSpacing:'.04em',color,textShadow:'0 3px 8px #000,0 0 20px #00111d',pointerEvents:'none'});document.body.appendChild(e);return e;};
const eyebrow=overlay('5%',.028,'#a8cbe2');eyebrow.textContent='NIGHT SCIENCE  /  AI VOICE & VISUALS';
const title=overlay('12%',.061,'#f5fafc'); const caption=overlay('75%',.095,'#ffffff','800'); const foot=overlay('91%',.025,'#a4bacb');foot.textContent='CONCEPTUAL VISUALIZATION · NOT TO SCALE';
const scene=new THREE.Scene();scene.background=new THREE.Color(0x020817);
const camera=new THREE.PerspectiveCamera(38,cfg.width/cfg.height,.1,100); camera.position.set(0,0,10);
const pmrem=new THREE.PMREMGenerator(renderer);if(cfg.hdr){const h=await new RGBELoader().loadAsync(cfg.hdr);scene.environment=pmrem.fromEquirectangular(h).texture;h.dispose();} else scene.environment=pmrem.fromScene(new RoomEnvironment(),.04).texture;
scene.add(new THREE.HemisphereLight(0xb1d8ff,0x0b142b,1.7));const key=new THREE.DirectionalLight(0xffd5a2,3.8);key.position.set(-3,4,6);scene.add(key);
let seed=173;const rand=()=>{seed=(seed*1664525+1013904223)>>>0;return seed/4294967296};
let ps=[];for(let i=0;i<450;i++)ps.push((rand()-.5)*26,(rand()-.5)*38,-7-rand()*15);
const stars=new THREE.BufferGeometry();stars.setAttribute('position',new THREE.Float32BufferAttribute(ps,3));scene.add(new THREE.Points(stars,new THREE.PointsMaterial({color:0xabcfff,size:.045,sizeAttenuation:true})));
const sphere=new THREE.SphereGeometry(1,36,24);const material=(color,roughness=.55,metalness=.04)=>new THREE.MeshStandardMaterial({color,roughness,metalness});
const star=new THREE.Mesh(sphere,new THREE.MeshStandardMaterial({color:0xffbc55,emissive:0xe98219,emissiveIntensity:.32,roughness:.68,metalness:.05}));star.scale.setScalar(.7); scene.add(star);
const halo=new THREE.PointLight(0xffb84b,12,8);star.add(halo);
const glow=new THREE.Mesh(new THREE.SphereGeometry(1,24,16),new THREE.MeshBasicMaterial({color:0xffa43d,transparent:true,opacity:.12,depthWrite:false}));glow.scale.setScalar(1.06);star.add(glow);
const earth=new THREE.Group();scene.add(earth);const globe=new THREE.Mesh(sphere,material(0x075386,.65,.1));globe.scale.setScalar(1.9);earth.add(globe);
// Stylized abstract landmasses, not a geographic map.
for(let i=0;i<15;i++){const p=rand()*Math.PI*2,z=rand()*1.5-.75,r=Math.sqrt(1-z*z);let m=new THREE.Mesh(new THREE.SphereGeometry(1,10,8),material(0x58a698));m.position.set(1.91*r*Math.cos(p),1.91*z,1.91*r*Math.sin(p));m.scale.set(.25+rand()*.2,.08+rand()*.16,.04);m.lookAt(m.position.clone().multiplyScalar(2));earth.add(m)}
const atmos=new THREE.Mesh(new THREE.SphereGeometry(2.02,32,24),new THREE.MeshBasicMaterial({color:0x3dbfff,transparent:true,opacity:.14,side:THREE.BackSide,depthWrite:false}));earth.add(atmos);
const planet=new THREE.Mesh(sphere,material(0xc69a76,.8));scene.add(planet);planet.scale.setScalar(.88);
const ring=new THREE.Mesh(new THREE.RingGeometry(1.15,1.55,48),new THREE.MeshBasicMaterial({color:0xd6b486,side:THREE.DoubleSide,transparent:true,opacity:.6}));ring.rotation.x=1.1;planet.add(ring);
const layers=new THREE.Group();scene.add(layers);
for(let i=0;i<5;i++){let m=new THREE.Mesh(new THREE.TorusGeometry(1.5+i*.27,.015,5,60),new THREE.MeshBasicMaterial({color:i%2?0x67e5ed:0xffb875,transparent:true,opacity:.5}));m.rotation.x=.9;layers.add(m)}
const beamGeo=new THREE.BufferGeometry();beamGeo.setAttribute('position',new THREE.BufferAttribute(new Float32Array(120*3),3).setUsage(THREE.DynamicDrawUsage));const beam=new THREE.Line(beamGeo,new THREE.LineBasicMaterial({color:0xffe9b1,transparent:true,opacity:.95}));scene.add(beam);
const shots=[{until:4.3,title:'THE STAR ISN’T BLINKING',kind:0},{until:13.8,title:'A DISTANT POINT OF LIGHT',kind:1},{until:20.8,title:'RESTLESS AIR BENDS LIGHT',kind:2},{until:28.2,title:'ATMOSPHERIC SCINTILLATION',kind:3},{until:36.7,title:'WHY PLANETS LOOK STEADIER',kind:4},{until:99,title:'LOOK TOWARD THE HORIZON',kind:5}];
window.renderFrame=(frame)=>{const t=frame/cfg.fps;let idx=shots.findIndex(s=>t<s.until);const shot=shots[idx];title.textContent=shot.title;
 const all=cfg.captions||[];let lo=0,hi=all.length;while(lo<hi){const m=(lo+hi)>>1;if(all[m].start<=t)lo=m+1;else hi=m;}const cue=lo&&t<all[lo-1].end?all[lo-1]:null;caption.textContent=cue?cue.text.toUpperCase():'';
 star.visible=idx<5;earth.visible=idx===1||idx===2||idx===3||idx===5;layers.visible=idx===2||idx===3||idx===5;planet.visible=idx===4;beam.visible=idx===2||idx===3||idx===5;
 star.position.set(idx===4?-1.3:idx===1?-.75:0,idx===1?2:idx===4?.5:.35,0);star.scale.setScalar(idx===1?.45:idx===4?.19:idx<1?1.05:.25);
 globe.rotation.y=t*.11;earth.rotation.y=t*.07;earth.position.set(0,idx===1?-1.7:idx===5?-2.7:-2,idx===5?-1:0);
 layers.position.set(0,idx===5?-1.65:-.9,.2);layers.rotation.y=.14*Math.sin(t*.45);planet.position.set(1.05,.3,0);planet.rotation.y=t*.2;
 const a=beamGeo.attributes.position;for(let i=0;i<120;i++){let q=i/119;let wiggle=Math.sin(q*24+t*7)*.12*q;a.setXYZ(i,wiggle,2.9-q*4.3,.6);}a.needsUpdate=true;
 let pulse=.88+.12*Math.sin(t*9)*Math.sin(t*4.1);star.material.emissiveIntensity=.25+.2*pulse;star.rotation.y=t*.3;glow.material.opacity=.1+.09*pulse;
 camera.position.set(.25*Math.sin(t*.31),.16*Math.sin(t*.24),idx===5?10:9.5);camera.lookAt(0,0,0);renderer.render(scene,camera);
};window.RENDER_READY=true;
