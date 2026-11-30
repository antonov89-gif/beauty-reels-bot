import importlib.util, json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
P=Path(__file__).resolve().parents[1]; ROOT=P.parents[1]
s=importlib.util.spec_from_file_location('v9installer',P/'install_v87.py'); inst=importlib.util.module_from_spec(s); s.loader.exec_module(inst)
class SafeInstall(unittest.TestCase):
    def test_manifest_no_clobber_and_repeat(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); (root/'AGENTS.md').write_text('keep me')
            def fake(cmd,**kw): return subprocess.CompletedProcess(cmd,0,(str(root) if '--show-toplevel' in cmd else inst.TARGET_HEAD)+'\n','')
            with patch.object(inst.subprocess,'run',side_effect=fake):
                self.assertIn('INSTALLED',inst.install(root)); self.assertEqual(inst.install(root),'UNCHANGED')
                (root/'.unified-v9'/'session.py').write_text('user data')
                with self.assertRaises(ValueError): inst.install(root)
            self.assertEqual((root/'AGENTS.md').read_text(),'keep me')
            self.assertEqual((root/'.unified-v9'/'session.py').read_text(),'user data')
    def test_symlink_namespace_refused(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); other=root/'other'; other.mkdir(); (root/'.unified-v9').symlink_to(other,target_is_directory=True)
            def fake(cmd,**kw): return subprocess.CompletedProcess(cmd,0,(str(root) if '--show-toplevel' in cmd else inst.TARGET_HEAD)+'\n','')
            with patch.object(inst.subprocess,'run',side_effect=fake):
                with self.assertRaises(ValueError): inst.install(root)
            self.assertEqual(list(other.iterdir()),[])
    def test_wrong_head(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            subprocess.run(['git','init','-q',str(root)],check=True)
            subprocess.run(['git','-C',str(root),'-c','user.name=Test','-c','user.email=test@example.invalid','commit','--allow-empty','-qm','test'],check=True)
            with self.assertRaises(ValueError): inst.install(root)
            self.assertFalse((root/'.unified-v9').exists())
    def test_no_reinstall(self):
        modules=['numpy','PIL','imageio_ffmpeg']
        if not all(importlib.util.find_spec(x) for x in modules): self.skipTest('media runtime not installed')
        r=subprocess.run([sys.executable,str(P/'recover.py'),'--restore'],capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(r.stdout)['action'],'NONE')
class RealSyntheticMedia(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('V9_SYNTHETIC_SMOKE') == '1', 'synthetic smoke test disabled by default')
    def test_real_reference_to_mp4(self):
        if not all(importlib.util.find_spec(x) for x in ('numpy','PIL','imageio_ffmpeg')): self.skipTest('media runtime not installed')
        import imageio_ffmpeg
        ff=imageio_ffmpeg.get_ffmpeg_exe()
        with tempfile.TemporaryDirectory() as t:
            d=Path(t); ref=d/'ref.mp4'; voice=d/'voice.wav'; output=d/'out'
            subprocess.run([ff,'-hide_banner','-loglevel','error','-n','-f','lavfi','-i','testsrc2=size=180x320:rate=10:duration=4','-f','lavfi','-i','sine=frequency=440:duration=4','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-shortest',str(ref)],check=True)
            subprocess.run([ff,'-hide_banner','-loglevel','error','-n','-f','lavfi','-i','sine=frequency=440:duration=31','-c:a','pcm_s16le',str(voice)],check=True)
            (d/'script.txt').write_text('synthetic script'); (d/'storyboard.txt').write_text('synthetic storyboard')
            (d/'captions.srt').write_text('1\n00:00:00,000 --> 00:00:29,000\nSynthetic caption\n')
            cmd=[sys.executable,str(P/'orchestrator.py'),'--studio-root',str(ROOT),'--out',str(output),'--reference',str(ref),'--visual',str(ref),'--voice',str(voice),'--script',str(d/'script.txt'),'--storyboard',str(d/'storyboard.txt'),'--subtitles',str(d/'captions.srt'),'--seconds','30','--width','180','--height','320']
            r=subprocess.run(cmd,capture_output=True,text=True,timeout=300)
            self.assertEqual(r.returncode,2,r.stdout+r.stderr)
            report=json.loads((output/'report.json').read_text())
            self.assertEqual(report['status'],'PARTIAL'); self.assertFalse(report['E2E_VERIFIED'])
            for name in ('reference_analysis','render','subtitles','color_exposure','audio_measurement'): self.assertEqual(report['stages'][name]['status'],'PASS')
            self.assertEqual(report['stages']['lip_sync']['status'],'BLOCKED')
            self.assertTrue((output/'short.mp4').is_file())
            prev=(output/'short.mp4').read_bytes()
            again=subprocess.run(cmd,capture_output=True,text=True,timeout=30)
            self.assertNotEqual(again.returncode,0); self.assertEqual((output/'short.mp4').read_bytes(),prev)
if __name__=='__main__': unittest.main()
