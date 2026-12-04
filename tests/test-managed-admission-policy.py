"""Unprivileged policy test: refuse npm replacement before any root commands."""
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

path=Path(__file__).resolve().parents[1]/'scripts/opencode-admission-fence.py'
spec=importlib.util.spec_from_file_location('admission',path)
admission=importlib.util.module_from_spec(spec)
spec.loader.exec_module(admission)

class ManagedAdmissionPolicy(unittest.TestCase):
    def test_npm_target_is_rejected_before_privileged_actions(self):
        with tempfile.TemporaryDirectory() as value:
            root=Path(value);root.chmod(0o700)
            (root/'journal.json').write_text(json.dumps({
                'server':{'env':{'HOME':value},'executable':value+'/npm/opencode.exe'},
                'original':'stock','intended':'candidate'}))
            config={'folder':value,'uid':os.getuid(),'gid':os.getgid(),
                    'ports':[4096,4097],'mark':123}
            with patch.object(admission.os,'geteuid',return_value=0), \
                 patch.object(admission.sys,'stdin',io.StringIO(json.dumps(config)+'\n')), \
                 patch.object(admission.subprocess,'run') as commands:
                with self.assertRaisesRegex(RuntimeError,'restricted to the approved managed path'):
                    admission.main()
                commands.assert_not_called()

if __name__=='__main__':unittest.main()
