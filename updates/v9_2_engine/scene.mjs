// Three.js original WebGL renderer. Geometry, lights, camera and DOF all change per frame.
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { BokehPass } from 'three/addons/postprocessing/BokehPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { RGBELoader } from 'three/addons/loaders/RGBELoader.js';

const cfg=window.RENDER_CONFIG;
const renderer=new THREE.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});
renderer.setPixelRatio(1); renderer.setSize(cfg.width,cfg.height);
renderer.shadowMap.enabled=true; renderer.shadowMap.type=THREE.PCFSoftShadowMap;
renderer.toneMapping=THREE.ACESFilmicToneMapping; renderer.toneMappingExposure=1.3;
renderer.outputColorSpace=THREE.SRGBColorSpace;
document.body.style.margin='0'; document.body.appendChild(renderer.domElement);
const label=document.createElement('div');
Object.assign(label.style,{position:'absolute',top:'4%',left:'5%',color:'#d4eaff',fontFamily:'sans-serif',fontSize:`${Math.max(10,Math.round(cfg.width*.035))}px`,letterSpacing:'0.1em',textShadow:'0 2px 6px #000'});
label.textContent='AI VOICE · KOKORO';document.body.appendChild(label);
const captions=document.createElement('div');
Object.assign(captions.style,{position:'absolute',bottom:'14%',left:'5%',right:'5%',textAlign:'center',fontFamily:'sans-serif',fontWeight:'bold',fontSize:`${Math.max(16,Math.round(cfg.width*.09))}px`,color:'#fff',textShadow:'0 2px 8px #000,0 0 3px #000'});
document.body.appendChild(captions);
const headline=document.createElement('div');
Object.assign(headline.style,{position:'absolute',top:'12%',left:'6%',right:'6%',textAlign:'center',fontFamily:'sans-serif',fontWeight:'bold',fontSize:`${Math.max(12,Math.round(cfg.width*.055))}px`,color:'#ffffff',textShadow:'0 2px 8px #000',overflowWrap:'anywhere'});
document.body.appendChild(headline);
const scene=new THREE.Scene(); scene.background=new THREE.Color(0x060b18);
const camera=new THREE.PerspectiveCamera(40,cfg.width/cfg.height,.1,100);
const pmrem=new THREE.PMREMGenerator(renderer);
if(cfg.hdr) {
  const hdr=await new RGBELoader().loadAsync(cfg.hdr); scene.environment=pmrem.fromEquirectangular(hdr).texture; hdr.dispose();
} else scene.environment=pmrem.fromScene(new RoomEnvironment(),.04).texture;
const floor=new THREE.Mesh(new THREE.PlaneGeometry(40,40),new THREE.MeshStandardMaterial({color:0x202c40,roughness:.42,metalness:.35}));
floor.rotation.x=-Math.PI/2; floor.position.y=-1.5; floor.receiveShadow=true; scene.add(floor);
const knot=new THREE.Mesh(new THREE.TorusKnotGeometry(1,.34,128,16,2,3),new THREE.MeshStandardMaterial({color:0xe3a749,metalness:.82,roughness:.2}));
knot.castShadow=true; knot.receiveShadow=true; scene.add(knot);
const orb=new THREE.Mesh(new THREE.SphereGeometry(.35,32,24),new THREE.MeshStandardMaterial({color:0x69d9e5,metalness:.5,roughness:.22})); orb.castShadow=true; scene.add(orb);
const cube=new THREE.Mesh(new THREE.BoxGeometry(1.7,1.7,1.7),new THREE.MeshStandardMaterial({color:0xaaddff,metalness:.5,roughness:.25}));cube.castShadow=true;scene.add(cube);
const ring=new THREE.Mesh(new THREE.TorusGeometry(1.05,.3,20,72),new THREE.MeshStandardMaterial({color:0xaaddff,metalness:.65,roughness:.23}));ring.castShadow=true;scene.add(ring);
const globe=new THREE.Mesh(new THREE.SphereGeometry(1,36,24),new THREE.MeshStandardMaterial({color:0xaaddff,metalness:.3,roughness:.38}));globe.castShadow=true;scene.add(globe);
const key=new THREE.DirectionalLight(0xffedc8,4); key.position.set(3,7,5); key.castShadow=true; key.shadow.mapSize.set(1024,1024); key.shadow.camera.left=-8; key.shadow.camera.right=8; key.shadow.camera.top=8; key.shadow.camera.bottom=-8; scene.add(key);
const fill=new THREE.PointLight(0x2378ff,40,20); fill.position.set(-4,2,1); scene.add(fill);
// Deterministic bounded particle field; no external assets or scripts.
const coords=[];for(let i=0;i<300;i++){const a=i*2.399963, r=1.8+(i%17)*.16;coords.push(Math.cos(a)*r,((i*37)%101)/20-2.5,Math.sin(a)*r);}
const particleGeometry=new THREE.BufferGeometry();particleGeometry.setAttribute('position',new THREE.Float32BufferAttribute(coords,3));
const particles=new THREE.Points(particleGeometry,new THREE.PointsMaterial({color:0xb7eaff,size:.055}));particles.visible=false;scene.add(particles);
const composer=new EffectComposer(renderer); composer.addPass(new RenderPass(scene,camera));
composer.addPass(new BokehPass(scene,camera,{focus:7,aperture:.00006,maxblur:.004})); composer.addPass(new OutputPass());
window.renderFrame=(frame)=>{
 const t=frame/cfg.fps; const all=cfg.captions||[]; let lo=0,hi=all.length; while(lo<hi){const mid=(lo+hi)>>1; if(all[mid].start<=t)lo=mid+1;else hi=mid;} const cue=lo>0&&t<all[lo-1].end?all[lo-1]:null; captions.textContent=cue?cue.text:''; knot.rotation.set(.23+t*.35,t*.52,.08+t*.12);
 const selected=(cfg.shots||[]).find(s=>t>=s.start && t<s.end);
 if(cfg.shots){
   const kind=selected?.visual?.kind||'';headline.textContent=selected?.title||'';
   knot.visible=kind==='knot';cube.visible=kind==='cube';ring.visible=kind==='torus';globe.visible=kind==='sphere';orb.visible=false;
   const obj=kind==='knot'?knot:kind==='cube'?cube:kind==='torus'?ring:globe;
   if(selected){const v=selected.visual;obj.material.color.set(v.color);obj.material.metalness=v.metalness??.5;obj.material.roughness=v.roughness??.3;obj.rotation.set(.2+t*.24,t*(v.rotation_speed??.5),t*.12);key.intensity=v.light_intensity??4;particles.visible=(v.particles??0)>0;particleGeometry.setDrawRange(0,v.particles??0);particles.rotation.y=t*.08;}
   else particles.visible=false;
 } else {headline.textContent='';knot.visible=true;orb.visible=true;cube.visible=ring.visible=globe.visible=particles.visible=false;key.intensity=4;}
 orb.position.set(2.2*Math.cos(t*.8),.35+.45*Math.sin(t*1.4),2.2*Math.sin(t*.8));
 const cameraSpeed=selected?.visual?.camera_speed??.22;camera.position.set(6.0*Math.sin(t*cameraSpeed),2.2+.35*Math.sin(t*.4),6.0*Math.cos(t*cameraSpeed)); camera.lookAt(0,0,0);
 composer.render();
};
window.RENDER_READY=true;
