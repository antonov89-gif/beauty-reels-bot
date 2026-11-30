// Real offline eSpeak NG WASM, GPL-3.0-or-later; dependency root is supplied externally.
import { pathToFileURL } from 'node:url';
import { readFile, writeFile, mkdir } from 'node:fs/promises';
import path from 'node:path';
const [depRoot,sceneFile,out] = process.argv.slice(2);
if (!depRoot || !sceneFile || !out) throw Error('usage: node voice.mjs <npm-prefix> <scenes.json> <new-output-dir>');
await mkdir(out,{recursive:false});
const espeak=(await import(pathToFileURL(path.resolve(depRoot,'node_modules/espeak-ng/dist/espeak-ng.js')))).default;
const scenes=JSON.parse(await readFile(sceneFile,'utf8'));
for(let i=0;i<scenes.length;i++) {
  const m=await espeak({arguments:['-v','en-us','-s','155','-p','46','-w','voice.wav',scenes[i].text]});
  await writeFile(path.join(out,`voice${i}.wav`),m.FS.readFile('voice.wav'),{flag:'wx'});
}
console.log(`Generated ${scenes.length} English voice clips locally.`);
