"""Load the existing hyphenated test modules explicitly; never accept zero tests."""
import importlib.util,sys,unittest
from pathlib import Path
root=Path(sys.argv[1]).resolve();suite=unittest.TestSuite();loader=unittest.TestLoader();loaded=[]
sys.path.insert(0,str(root))
for path in sorted(root.glob('test-*.py')):
    name='candidate_'+path.stem.replace('-','_')
    spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec);sys.modules[name]=module
    spec.loader.exec_module(module)
    cases=loader.loadTestsFromModule(module);loaded.append({'module':path.name,'cases':cases.countTestCases()});suite.addTests(cases)
assert suite.countTestCases()>0,'No controller tests selected'
print('Controller test modules:',loaded,flush=True)
result=unittest.TextTestRunner(verbosity=2).run(suite)
sys.exit(0 if result.wasSuccessful() else 1)
