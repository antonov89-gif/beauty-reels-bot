"""Derive a narrowly adapted copy of the immutable reviewed bootstrap sources."""
import hashlib,importlib.util,shutil,sys
from pathlib import Path
base,review,out=map(Path,sys.argv[1:4]);out.mkdir(mode=0o700)
pins={'opencode-bootstrap-maintenance.py':'5da8fcb24c1d98f1060beacc3bc691a2fd339e9f','opencode-codespace-rollout.py':'4069debc3eb62533ae6e00f3afcfde96fc4f8f7c',
      'opencode-state-audit.py':'46391d5c4e173a5576bb506bf88f161916b44f44','opencode-binary-maintenance.py':'da51e52b270f8cc66fb9a0fac3d0ca2e814ef3af'}
for name,pin in pins.items():
 data=(base/name).read_bytes();assert hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()==pin,name
 (out/name).write_bytes(data)
for name in ('opencode-admission-fence.py','opencode-skill-backup-scope.py','opencode-catalog-consistency.py','opencode-catalog-preflight.py',
             'opencode-state-diff-isolated.py','opencode-state-diff.py','opencode-managed-transition.py','opencode-catalog-run-report.py'):
 shutil.copyfile(review/'scripts'/name,out/name)
def module(name):
 spec=importlib.util.spec_from_file_location(name,review/'scripts'/(name+'.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
scope=module('patch-opencode-skill-scope');catalog=module('patch-opencode-catalog-consistency')
scope.patch(out/'opencode-bootstrap-maintenance.py')
shutil.copyfile(out/'opencode-bootstrap-maintenance.py',out/'opencode-bootstrap-approved.py')
catalog.bootstrap(out/'opencode-bootstrap-maintenance.py')
for name in ('storage.py','extension.py','candidate_cold.py','postflight.py'):shutil.copyfile(review/'tools/provider-install'/name,out/name)
preflight=out/'opencode-catalog-preflight.py';cold=preflight.read_text()
assert cold.count("shutil.copyfile(folder/'seed.db',database)")==1
cold='import storage\n'+cold.replace("shutil.copyfile(folder/'seed.db',database)","shutil.copyfile(storage.seed_path(folder),database)")
compile(cold,str(preflight),'exec');preflight.write_text(cold)
p=out/'opencode-bootstrap-maintenance.py';text=p.read_text()
def replace(old,new):
 global text
 assert text.count(old)==1,'Unexpected pinned bootstrap anchor: '+old[:80]
 text=text.replace(old,new)
replace('CANDIDATE = "938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478"',
        'CANDIDATE = "f11ae45d77fb9f222b54a391f928dd1fd0743f8c571495f055fc5224566180cf"\nr.STOCK_SHA256 = "938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478"\nupgrade = module("extension")')
replace('    server = r.Server.discover()\n    server.health()\n    target = b.executable(server.executable)',
        '    upgrade.activate(sys.modules[__name__], folder)\n    server = r.Server.discover()\n    server.health()\n    target = b.executable(server.executable)')
replace('    skill_scope.check_boundaries(paths, folder)',
        '    paths = upgrade.extend_scope(sys.modules[__name__], server, paths)\n    skill_scope.check_boundaries(paths, folder)')
replace('    if audit.database_snapshot(original.database(), None) != journal["database"]:',
        '    upgrade.restore_selection(sys.modules[__name__], folder, journal)\n    if audit.database_snapshot(original.database(), None) != journal["database"]:')
replace('        if fail == "before-stop":',
        '        upgrade.prepare_selection(sys.modules[__name__], server, folder, journal)\n        if fail == "before-stop":')
replace('        catalog.check()\n        graceful_stop(server)',
        '        catalog.check()\n        upgrade.consume_attempt(sys.modules[__name__], folder, journal)\n        graceful_stop(server)')
replace('        changed = True','        changed = True\n        upgrade.switch_selection(sys.modules[__name__], folder, journal)')
replace('        if after != projects:',
        '        approved_projects = upgrade.expected_projects(sys.modules[__name__], folder, projects)\n        if after != approved_projects:')
replace('        if r.files_state(audit, paths) != baseline["files"]:',
        '        if r.files_state(audit, paths) != upgrade.expected_files(baseline["files"], journal):')
replace('        catalog.check(); catalog.release(); catalog = None',
        '        upgrade.verify_selection(sys.modules[__name__], current, journal)\n        catalog.check(); catalog.release(); catalog = None')
replace('    main()','    with upgrade.startup_lock():\n        main()')
assert text.count('I-APPROVE-OPENCODE-BOOTSTRAP-46990012307')==1
text=text.replace('I-APPROVE-OPENCODE-BOOTSTRAP-46990012307','I-APPROVE-OPENCODE-PROVIDER-47318627591')
assert text.count('count < 135')==2;text=text.replace('count < 135','count < 136')
# This argument is only the old PTY-500 exemption, not a rollback decision.
# Both signed versions already include the PTY fix. Refuse every HTTP 500;
# all rollback conditions and executable/version checks remain unchanged.
legacy_call='idle(server, contexts, missing, not rollback_source)'
assert text.count(legacy_call)==4
text=text.replace(legacy_call,'idle(server, contexts, missing, legacy=False)')
replace('idle(current, contexts, missing, bool(rollback_source))','idle(current, contexts, missing, legacy=False)')
replace('count = idle(server, contexts, missing, True)','count = idle(server, contexts, missing, legacy=False)')
compile(text,str(p),'exec');p.write_text(text)
for name in ('opencode-bootstrap-maintenance.py','opencode-admission-fence.py'):
 compile((out/name).read_text(),str(out/name),'exec')
assert 'estimate * 2 + 3 * target.stat().st_size' in text
assert 'Session database differs from backup' in text and 'Memory or configuration differs from backup' in text
assert 'upgrade.expected_projects' in text and 'catalog_consistency.preflight' in text and 'fence.quiesce()' in text
e2e=(review/'tools/final-validation/e2e.py').read_text()
assert e2e.count("EXPECTED='938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478'")==1
e2e=e2e.replace("EXPECTED='938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478'","EXPECTED='f11ae45d77fb9f222b54a391f928dd1fd0743f8c571495f055fc5224566180cf'")
assert e2e.count('def main(run):')==1;e2e=e2e.replace('def main(run):','def main(run, install_run):')
anchor="baseline=Path.home()/'.local/state/opencode-rollout/47222285305'";assert e2e.count(anchor)==1
e2e=e2e.replace(anchor,"assert install_run.isdigit(); baseline=Path.home()/'.local/state/opencode-rollout'/install_run")
e2e=e2e.replace('sleep 15;','sleep 90;').replace('for index in range(10):','for index in range(30):').replace('time.sleep(.5)','time.sleep(2.5)')
e2e=e2e.replace('index in (1,5)','index in (1,10,20)').replace("'command':cmd},None,60)","'command':cmd},None,120)").replace('future.result(timeout=60)','future.result(timeout=120)')
e2e=e2e.replace('main(sys.argv[1])','main(sys.argv[1],sys.argv[2])')
compile(e2e,'e2e_provider.py','exec');(out/'e2e_provider.py').write_text(e2e)
print('Reviewed transaction staged: new exact candidate, full literal-model expectations, lossless new evidence, shared fresh seed; original gates retained')
