// Original Three.js SVGRenderer produces vector 3D scenes; camera motion is added in FFmpeg.
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import path from 'node:path';
const [depRoot, sceneFile, out] = process.argv.slice(2);
if (!depRoot || !sceneFile || !out) throw Error('usage: node visuals.mjs <npm-prefix> <scenes.json> <new-output-dir>');
const req=createRequire(path.resolve(depRoot,'package.json'));
const {parseHTML}=req('linkedom'); const {document,window}=parseHTML('<html><body></body></html>');
globalThis.window=window; globalThis.document=document; globalThis.self=window;
const THREE=await import(pathToFileURL(path.resolve(depRoot,'node_modules/three/build/three.module.js')));
const {SVGRenderer}=await import(pathToFileURL(path.resolve(depRoot,'node_modules/three/examples/jsm/renderers/SVGRenderer.js')));
const {Resvg}=req('@resvg/resvg-js');
await mkdir(out,{recursive:false});
const scenes=JSON.parse(await readFile(sceneFile,'utf8'));
for(let n=0;n<scenes.length;n++){
 const scene=new THREE.Scene(); const camera=new THREE.PerspectiveCamera(42,1080/1920,.1,100); camera.position.set(0,0,11);
 const renderer=new SVGRenderer(); renderer.setSize(1080,1920); renderer.setClearColor(new THREE.Color('#060b1b')); renderer.setQuality('high');
 scene.add(new THREE.AmbientLight(0x62778c,1.3)); const light=new THREE.DirectionalLight(0xffdf9c,3); light.position.set(4,6,8); scene.add(light);
 // Deterministic depth-distributed stars, using Three's real 3D projection.
 let seed=2026+n; const rnd=()=>{seed=(seed*16807)%2147483647;return seed/2147483647};
 const geo=new THREE.BufferGeometry(); const coords=[]; for(let i=0;i<130;i++)coords.push((rnd()-.5)*22,(rnd()-.5)*25,-rnd()*12-4);
 geo.setAttribute('position',new THREE.Float32BufferAttribute(coords,3));
 scene.add(new THREE.Points(geo,new THREE.PointsMaterial({color:0x8ca9c7,size:.035})));
 const group=new THREE.Group(); scene.add(group); group.rotation.set(.2,.25+n*.16,.05);
 const sphere=(size,color,detail,x=0,y=0,z=0)=>{const m=new THREE.Mesh(new THREE.IcosahedronGeometry(size,detail),new THREE.MeshLambertMaterial({color,flatShading:true}));m.position.set(x,y,z);group.add(m);return m};
 if(n===0||n===1||n===3){sphere(n===0?1.7:1.3,0xffc57e,2,-.3,.4);const halo=new THREE.Mesh(new THREE.IcosahedronGeometry(2.15,1),new THREE.MeshBasicMaterial({color:0xb67c48,wireframe:true,transparent:true,opacity:.32}));group.add(halo);}
 if(n===2){for(let j=0;j<5;j++){let m=new THREE.Mesh(new THREE.TorusGeometry(1.45+j*.25,.035,5,55),new THREE.MeshBasicMaterial({color:j%2?0x40c5df:0xeeaa78}));m.rotation.x=1.05;m.position.y=(j-2)*.25;group.add(m);}sphere(.46,0xffe5b5,1,0,1.5);}
 if(n===4||n===5){sphere(1.85,0x267da0,2,0,.1);const rings=new THREE.Mesh(new THREE.TorusGeometry(2.24,.025,5,64),new THREE.MeshBasicMaterial({color:0x80d4de}));rings.rotation.x=1.08;group.add(rings);sphere(.42,0xffd08a,1,3,2,-2);}
 renderer.render(scene,camera);
 let svg=renderer.domElement.outerHTML.replace('<svg ', '<svg xmlns="http://www.w3.org/2000/svg" ');
 const png=new Resvg(svg,{fitTo:{mode:'width',value:1080}}).render().asPng();
 await writeFile(path.join(out,`scene${n}.png`),png,{flag:'wx'});
}
console.log(`Rendered ${scenes.length} original Three.js 3D scenes via SVGRenderer.`);
