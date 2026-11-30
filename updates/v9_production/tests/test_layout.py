import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from layout import discover, LayoutError

class Discovery(unittest.TestCase):
    def fill(self, base):
        s=base/'scripts/studio'; s.mkdir(parents=True)
        for n in ('media.py','reverse_video.py','subtitle_check.py','color_check.py'): (s/n).write_text('# fixture')
    def test_v87_nested(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); base=root/'integrations/arena-v8'; self.fill(base)
            self.assertEqual(discover(root), (base,base/'scripts/studio'))
            self.assertEqual(discover(base), (base,base/'scripts/studio'))
    def test_root_and_ambiguous(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); self.fill(root); self.assertEqual(discover(root)[0],root)
            self.fill(root/'integrations/arena-v8')
            with self.assertRaises(LayoutError): discover(root)
    def test_optional_tools_not_required_for_discovery(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); studio=root/'scripts/studio'; studio.mkdir(parents=True)
            for n in ('media.py','subtitle_check.py'): (studio/n).write_text('# core fixture')
            self.assertEqual(discover(root), (root,studio))
    def test_missing(self):
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(LayoutError): discover(t)
