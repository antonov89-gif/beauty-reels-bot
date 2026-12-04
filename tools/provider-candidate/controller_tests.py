"""Load the existing hyphenated test modules explicitly; never accept zero tests."""
import hashlib,importlib.util,shutil,subprocess,sys,tempfile,unittest
from pathlib import Path
review=Path(sys.argv[1]).resolve();fixtures=Path(sys.argv[2]).resolve()
temporary=tempfile.TemporaryDirectory(prefix='candidate-controller-tests-')
stage=Path(temporary.name)
for name in ('scripts','tests'):shutil.copytree(review/name,stage/name,ignore=shutil.ignore_patterns('__pycache__'))
pins={'opencode-bootstrap-maintenance':'5da8fcb24c1d98f1060beacc3bc691a2fd339e9f',
      'opencode-codespace-rollout':'4069debc3eb62533ae6e00f3afcfde96fc4f8f7c',
      'opencode-state-audit':'46391d5c4e173a5576bb506bf88f161916b44f44',
      'opencode-binary-maintenance':'da51e52b270f8cc66fb9a0fac3d0ca2e814ef3af'}
for name,expected in pins.items():
    data=(fixtures/(name+'.py')).read_bytes()
    assert hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()==expected,name
    dest='opencode-bootstrap-approved' if name=='opencode-bootstrap-maintenance' else name
    (stage/'scripts'/(dest+'.py')).write_bytes(data)
# Mirror the existing reviewed staging. Patch tests require an untouched
# controller; runtime Skill inventory requires only its reviewed source patch.
data=(stage/'scripts/opencode-managed-transition.py').read_bytes()
assert hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()=='1b40976f4fcfd5a12f2f3f10219b96c5028a5b90'
subprocess.run([sys.executable,str(stage/'scripts/patch-opencode-skill-scope.py'),str(stage/'scripts/opencode-bootstrap-approved.py')],check=True)
shutil.copyfile(stage/'scripts/opencode-bootstrap-approved.py',stage/'scripts/opencode-bootstrap-maintenance.py')
root=stage/'tests';suite=unittest.TestSuite();loader=unittest.TestLoader();loaded=[]
sys.path.insert(0,str(root))
standalone={'test-catalog-native.py','test-managed-transition.py','test-orphan-production-driver.py','test-orphan-reconciliation.py','test-orphan-schema2.py'}
for path in sorted(root.glob('test-*.py')):
    name='candidate_'+path.stem.replace('-','_')
    spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec);sys.modules[name]=module
    spec.loader.exec_module(module)
    cases=loader.loadTestsFromModule(module);count=cases.countTestCases()
    assert count>0 or path.name in standalone,'Unexpected zero-test module: '+path.name
    loaded.append({'module':path.name,'cases':count,'kind':'unittest' if count else 'separate native/private-plan harness, not executed by unit loader'});suite.addTests(cases)
assert suite.countTestCases()>0,'No controller tests selected'
print('Controller test modules:',loaded,flush=True)
result=unittest.TextTestRunner(verbosity=2).run(suite)
temporary.cleanup()
sys.exit(0 if result.wasSuccessful() else 1)
