#!/usr/bin/env python3
"""Recovery adapter for the managed-path transition's independent keeper.

The approved bootstrap source is retained unchanged as opencode-bootstrap-approved.py.
"""
import os,sys
from pathlib import Path
from importlib.util import spec_from_file_location,module_from_spec
spec=spec_from_file_location('managed_transition',Path(__file__).with_name('opencode-managed-transition.py'))
m=module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
if __name__=='__main__':
 os.umask(0o077)
 if sys.argv[1]!='recover':raise SystemExit('Only keeper recovery is accepted by this adapter')
 m.recover(Path(sys.argv[2]))
