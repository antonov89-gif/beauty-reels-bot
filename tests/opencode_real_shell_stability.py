"""Run against an isolated OpenCode 1.19.6 executable. Shell only, no inference."""
import argparse, base64, concurrent.futures, hashlib, http.client, json, os, shlex, shutil, socket, sqlite3, subprocess, sys, time
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode

THIS_FILE = Path(__file__).resolve()
SCRIPTS = THIS_FILE.parents[1] / 'scripts'
CREDS = {'upstream': 'isolated-upstream-password', 'gateway': 'isolated-gateway-fixture-password'}

def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]

def auth(peer):
    return 'Basic ' + base64.b64encode(('opencode:' + CREDS[peer]).encode()).decode()

def call(port, path, peer, method='GET', body=None, disconnect=False, started=None):
    timeout = 3 if path == '/global/health' else 60 if '/shell?' in path else 25
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=timeout)
    start = time.monotonic()
    try:
        c.request(method, path, json.dumps(body) if body is not None else None, {
            'Authorization': auth(peer), 'Connection': 'close', 'Accept': '*/*', **({'Content-Type': 'application/json'} if body is not None else {}),
        })
        if disconnect:
            wait_for(started.exists)
            return None
        r = c.getresponse()
        return r.status, r.read(), round((time.monotonic() - start) * 1000)
    finally:
        c.close()

def wait_for(check, timeout=15):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            v = check()
            if v:
                return v
        except (OSError, ValueError):
            pass
        time.sleep(.04)
    raise RuntimeError('condition timed out')

def mock_mcp(marker):
    for line in sys.stdin:
        msg = json.loads(line)
        if 'id' not in msg:
            continue
        method = msg['method']
        if method == 'initialize':
            out = {'protocolVersion': msg['params']['protocolVersion'], 'capabilities': {'tools': {}, 'prompts': {}}, 'serverInfo': {'name': 'local-fixture', 'version': '1'}}
        elif method == 'tools/list':
            out = {'tools': []}
        elif method == 'prompts/list':
            marker.write_text('started')
            time.sleep(2)
            out = {'prompts': []}
        else:
            out = {}
        print(json.dumps({'jsonrpc':'2.0', 'id':msg['id'], 'result':out}), flush=True)

def stop(process):
    process.terminate()
    try:
        process.wait(timeout=4)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()

def digest(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()

def check_maintenance(root, project, port, env, installed, candidate, processes, start_upstream):
    candidate_digest = digest(candidate)
    original_digest = digest(installed)
    original_mode = installed.stat().st_mode
    alias = installed.with_name('cli')
    alias.symlink_to(installed.name)
    maintenance = [sys.executable, SCRIPTS / 'opencode-binary-maintenance.py']
    executable = ['--installed', alias]
    inputs = ['--candidate', candidate, '--candidate-sha256', candidate_digest]
    backup = root / 'backup-binary'
    common = [*executable, '--backup-dir', backup]
    subprocess.run([*maintenance, 'check', *executable, *inputs], check=True)
    bad_digest = [*inputs[:-1], '0' * 64]
    rejected = subprocess.run([*maintenance, 'check', *executable, *bad_digest], capture_output=True, text=True)
    assert rejected.returncode != 0 and 'Candidate SHA-256' in rejected.stderr, rejected.stderr
    wrong_version = Path(shutil.which('true')).resolve(strict=True)
    rejected = subprocess.run([
        *maintenance, 'check', *executable, '--candidate', wrong_version, '--candidate-sha256', digest(wrong_version),
    ], capture_output=True, text=True)
    assert rejected.returncode != 0 and 'report exactly 1.19.6' in rejected.stderr, rejected.stderr
    rejected = subprocess.run([*maintenance, 'apply', *common, *inputs], capture_output=True, text=True)
    assert rejected.returncode != 0 and 'still in use' in rejected.stderr, rejected.stderr
    assert digest(installed) == original_digest and not backup.exists()

    audit = [sys.executable, SCRIPTS / 'opencode-state-audit.py']
    database = env['OPENCODE_DB']
    memory = root / 'memory.md'
    skill = project / '.opencode' / 'skills' / 'preserved'
    config = project / 'opencode.json'
    tracked = ['--database', database, '--port', str(port), '--project', project,
               '--memory', memory, '--skills', skill, '--mcp-config', config]
    before = root / 'before'
    subprocess.run([*audit, 'capture', before, *tracked, '--backup-db'], env=env, check=True)
    baseline = json.loads((before / 'state.json').read_text())
    assert all(baseline['sessions'][name]['count'] for name in ('session', 'message', 'part'))
    project_data = baseline['projects'][str(project)]
    assert project_data['sessions'] and 'preserved' in project_data['skills']
    assert project_data['mcp'] == {'fixture': 'connected'}
    assert (before / 'opencode.db').stat().st_mode & 0o077 == 0
    with sqlite3.connect(before / 'opencode.db') as saved:
        assert saved.execute('PRAGMA quick_check').fetchone() == ('ok',)

    for action, args, expected_digest in (
        ('apply', inputs, candidate_digest), ('rollback', [], original_digest),
    ):
        stop(processes.pop(0))
        if action == 'rollback':
            saved_binary = backup / 'opencode.original'
            with saved_binary.open('ab') as handle:
                original_size = handle.tell()
                handle.write(b'corrupt')
            rejected = subprocess.run([*maintenance, 'rollback', *common], capture_output=True, text=True)
            assert rejected.returncode != 0 and 'failed SHA-256' in rejected.stderr, rejected.stderr
            assert digest(installed) == candidate_digest
            with saved_binary.open('r+b') as handle:
                handle.truncate(original_size)
        subprocess.run([*maintenance, action, *common, *args], check=True)
        assert alias.is_symlink() and digest(alias) == expected_digest
        assert installed.stat().st_mode == original_mode
        assert digest(backup / 'opencode.original') == original_digest
        processes.insert(0, start_upstream())
        wait_for(lambda: call(port, '/global/health', 'upstream')[0] == 200)
        after = root / f'after-{action}'
        subprocess.run([*audit, 'capture', after, *tracked], env=env, check=True)
        subprocess.run([*audit, 'compare', before, after], check=True)

    memory.write_text('altered fixture')
    changed = root / 'after-memory-change'
    subprocess.run([*audit, 'capture', changed, *tracked], env=env, check=True)
    rejected = subprocess.run([*audit, 'compare', before, changed], capture_output=True, text=True)
    assert rejected.returncode != 0 and 'differences in memory' in rejected.stderr, rejected.stderr
    print('REAL INSTALLATION: live swap refused; apply and rollback retained sessions, memory, Skills, MCP and Basic auth.', flush=True)

def run(binary, mode, candidate=None):
    with TemporaryDirectory(prefix='oc-isolated-') as tmp:
        root = Path(tmp)
        project = root / 'project'
        project.mkdir()
        tool = root / 'tool-started'
        release_tool = root / 'tool-release'
        mcp = root / 'mcp-started'
        query = '?' + urlencode({'directory': str(project)})
        (project / 'opencode.json').write_text(json.dumps({
            'mcp': {'fixture': {'type': 'local', 'command': [sys.executable, str(THIS_FILE), '--mock-mcp', str(mcp)], 'timeout': 8000}},
            'autoupdate': False, 'shell': '/bin/bash',
        }))
        if candidate:
            (root / 'memory.md').write_text('memory fixture')
            skill = project / '.opencode' / 'skills' / 'preserved'
            skill.mkdir(parents=True)
            (skill / 'SKILL.md').write_text('---\nname: preserved\ndescription: Preservation fixture\n---\n\nDo nothing.\n')
            binary = Path(shutil.copy2(binary, root / 'opencode'))
        ports = {name: free_port() for name in CREDS}
        env = {'PATH': os.environ['PATH'],
               'HOME': tmp, 'XDG_CONFIG_HOME': str(root/'config'), 'XDG_DATA_HOME': str(root/'data'),
               'XDG_STATE_HOME': str(root/'state'), 'XDG_CACHE_HOME': str(root/'cache'),
               'OPENCODE_SERVER_PASSWORD': CREDS['upstream'], 'OPENCODE_DISABLE_AUTOUPDATE': '1',
               'OPENCODE_DISABLE_MODELS_FETCH': '1', 'OPENCODE_DISABLE_DEFAULT_PLUGINS': '1',
               'OPENCODE_DISABLE_LSP_DOWNLOAD': '1', 'OPENCODE_DISABLE_EXTERNAL_SKILLS': '1',
               'OPENCODE_DB': str(root / 'history.db')}
        with (root / 'opencode.log').open('w+') as log, (root/'gateway.log').open('w+') as gateway_log:
            def start_upstream():
                return subprocess.Popen([binary, '--print-logs', '--log-level', 'DEBUG', 'serve',
                                         '--hostname', '127.0.0.1', '--port', str(ports['upstream'])],
                                        cwd=project, env=env, stdout=log, stderr=log, start_new_session=True)
            processes = [start_upstream()]
            try:
                def await_health():
                    result = call(ports['upstream'], '/global/health', 'upstream')
                    if result[0] != 200:
                        raise RuntimeError((result[0], result[1][:120]))
                    return True
                time.sleep(1)
                wait_for(await_health)
                route = '/command' + query
                if mode in ('stock', 'patched'):
                    call(ports['upstream'], route, 'upstream', disconnect=True, started=mcp)
                    time.sleep(.25)
                    first = call(ports['upstream'], route, 'upstream')
                    second = call(ports['upstream'], route, 'upstream')
                    print(f'REAL {mode.upper()} after one cancelled lookup:',
                          [(r[0], len(r[1]), r[2]) for r in (first, second)], flush=True)
                    if mode == 'stock':
                        assert [first[:2], second[:2]] == [(499, b''), (499, b'')], first[:2]
                    else:
                        assert all(r[0] == 200 and isinstance(json.loads(r[1]), list) for r in (first, second)), first[:2]
                    return
                expiry = root / 'public_until'
                expiry.write_text(f'EXPIRY={int(time.time())+500}\n')
                processes.append(subprocess.Popen(['node', SCRIPTS / 'opencode-browser-gateway.js'], cwd=project, env={
                    **env, 'GATEWAY_PASSWORD':CREDS['gateway'], 'GATEWAY_ORIGIN':'https://localhost.invalid',
                    'GATEWAY_PORT':str(ports['gateway']), 'OPENCODE_PORT':str(ports['upstream']),
                    'GATEWAY_BIND':'127.0.0.1', 'GATEWAY_EXPIRY_FILE':str(expiry),
                }, stdout=gateway_log, stderr=gateway_log))
                wait_for(lambda: call(ports['gateway'], '/global/health', 'gateway')[0] == 200)
                status, data, _ = call(ports['upstream'], '/session' + query, 'upstream', 'POST', {'title':'Isolated shell fixture'})
                assert status == 200, (status, data)
                session = json.loads(data)['id']
                with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
                    command = (
                        f"touch {shlex.quote(str(tool))}; "
                        f"for waited in {{1..100}}; do if test -f {shlex.quote(str(release_tool))}; "
                        "then printf test-completed; exit 0; fi; sleep 0.2; done; exit 1"
                    )
                    shell = pool.submit(call, ports['upstream'], f'/session/{session}/shell' + query, 'upstream', 'POST', {
                        'agent':'build', 'model':{'providerID':'openai','modelID':'gpt-4o'},
                        'command': command,
                    })
                    wait_for(tool.exists)
                    call(ports['gateway'], route, 'gateway', disconnect=True, started=mcp)
                    result = call(ports['gateway'], route, 'gateway')
                    direct = call(ports['upstream'], route, 'upstream')
                    print('REAL DURING SHELL:', 'gateway', (result[0], result[2]), 'direct', (direct[0], direct[2]),
                          'shell still running', not shell.done(), flush=True)
                    assert result[0] == direct[0] == 200 and isinstance(json.loads(result[1]), list)
                    assert not shell.done()
                    release_tool.touch()
                    complete = shell.result()
                    assert complete[0] == 200 and b'test-completed' in complete[1], complete[:2]
                    print('REAL SHELL COMPLETED:', complete[0], complete[2], 'ms', flush=True)
                if candidate:
                    check_maintenance(root, project, ports['upstream'], env, binary, candidate, processes, start_upstream)
            except BaseException:
                log.seek(0)
                gateway_log.seek(0)
                print(log.read()[-6000:], gateway_log.read()[-2000:], file=sys.stderr)
                raise
            finally:
                for process in reversed(processes):
                    stop(process)

if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--mock-mcp':
        mock_mcp(Path(sys.argv[2]))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument('binary', type=Path, help='Path to an existing OpenCode 1.19.6 executable')
        parser.add_argument('--candidate', type=Path, help='Path to the patched 1.19.6 executable')
        parser.add_argument('--http-only', action='store_true', help='Skip maintenance and state fixtures after HTTP checks')
        args = parser.parse_args()
        binary = args.binary.resolve(strict=True)
        candidate = args.candidate.resolve(strict=True) if args.candidate else None
        run(binary, 'stock')
        if candidate:
            run(candidate, 'patched')
        run(binary, 'gateway', None if args.http_only else candidate)
