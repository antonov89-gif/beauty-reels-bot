"""Passive evidence for the installed server; no model calls or task execution."""
import hashlib
import http.client
import importlib.util
import json
import os
import re
import sqlite3
import stat
import sys
import time
import tarfile
from pathlib import Path

EXPECTED = 'f11ae45d77fb9f222b54a391f928dd1fd0743f8c571495f055fc5224566180cf'
INSTALL = '47406879305'


def history_delta(backup, live):
    """Compare old IDs and parent links; report content changes without classifying them."""
    result = {}
    with sqlite3.connect(live.resolve(strict=True).as_uri() + '?mode=ro', uri=True, timeout=10) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('ATTACH DATABASE ? AS baseline', (backup.resolve(strict=True).as_uri() + '?mode=ro',))
        db.execute('BEGIN')
        if db.execute('PRAGMA main.quick_check').fetchall() != [('ok',)]:
            raise ValueError('Live database quick_check failed')
        if db.execute('PRAGMA baseline.quick_check').fetchall() != [('ok',)]:
            raise ValueError('Backup database quick_check failed')
        keys = {'session': ('id',), 'message': ('id',), 'part': ('id',),
                'session_message': ('id',), 'session_input': ('id',),
                'todo': ('session_id', 'position'), 'session_context_epoch': ('session_id',)}
        for table, key in keys.items():
            old_cols = [x[1] for x in db.execute('PRAGMA baseline.table_info("' + table + '")')]
            new_cols = [x[1] for x in db.execute('PRAGMA main.table_info("' + table + '")')]
            if old_cols != new_cols or any(k not in old_cols for k in key):
                raise ValueError('Unsupported history schema for ' + table)
            if not all(re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', c) for c in old_cols):
                raise ValueError('Unexpected history column')
            on = ' AND '.join('c."{0}" IS b."{0}"'.format(k) for k in key)
            join = ' FROM baseline."' + table + '" b LEFT JOIN main."' + table + '" c ON ' + on + ' '
            original = db.execute('SELECT count(*) FROM baseline."' + table + '"').fetchone()[0]
            current = db.execute('SELECT count(*) FROM main."' + table + '"').fetchone()[0]
            present = 'c."' + key[0] + '" IS NOT NULL'
            missing = db.execute('SELECT count(*)' + join + 'WHERE c."' + key[0] + '" IS NULL').fetchone()[0]
            links = [c for c in ('session_id', 'message_id') if c in old_cols and c not in key]
            links_changed = 0
            if links:
                condition = ' OR '.join('b."{0}" IS NOT c."{0}"'.format(c) for c in links)
                links_changed = db.execute('SELECT count(*)' + join + 'WHERE ' + present + ' AND (' + condition + ')').fetchone()[0]
            condition = ' OR '.join('b."{0}" IS NOT c."{0}"'.format(c) for c in old_cols)
            changed = db.execute('SELECT count(*)' + join + 'WHERE ' + present + ' AND (' + condition + ')').fetchone()[0]
            result[table] = {'original': original, 'current': current, 'missing_ids': missing,
                             'changed_parent_links': links_changed, 'changed_rows_unclassified': changed}
    return result


def snapshot_files(expected, path):
    """Preserve missing/type/changed evidence; changed content is not assumed corrupt."""
    counts = {'files': 0, 'missing': 0, 'type_changed': 0, 'link_changed': 0, 'content_changed': 0}
    def visit(node, target):
        if target.is_symlink():
            if node.get('link') is None or str(target.resolve()) != node.get('link'):
                counts['link_changed'] += 1
                return
        elif node.get('link') is not None:
            counts['link_changed'] += 1
            return
        if not target.exists():
            counts['missing'] += 1
            return
        if 'sha256' in node:
            if not target.is_file():
                counts['type_changed'] += 1
                return
            counts['files'] += 1
            with target.open('rb') as handle:
                if hashlib.file_digest(handle, 'sha256').hexdigest() != node['sha256']:
                    counts['content_changed'] += 1
            return
        if not target.is_dir() or 'files' not in node:
            counts['type_changed'] += 1
            return
        for name, child in node['files'].items():
            if name in ('.', '..') or '/' in name:
                raise ValueError('Invalid baseline file name')
            visit(child, target / name)
    visit(expected, Path(path))
    return counts


def managed_selection(journal, home):
    """Compare the selected launcher and policy with the committed installation."""
    expected = {
        str(home / '.local/bin/opencode-guardian.sh'): 'guardian',
        str(home / '.local/share/opencode-managed/policy.json'): 'policy',
    }
    entries = journal['managed_selection']
    if len(entries) != 2 or {entry['path'] for entry in entries} != set(expected):
        raise ValueError('Unexpected managed selection manifest')
    result = {}
    for entry in entries:
        path = Path(entry['path'])
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode):
            raise ValueError('Managed selection is not a regular file')
        with path.open('rb') as handle:
            digest = hashlib.file_digest(handle, 'sha256').hexdigest()
        result[expected[entry['path']]] = {
            'hash_matches_installed': digest == entry['after'],
            'metadata_matches_installed': (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode), info.st_nlink)
                == (entry['uid'], entry['gid'], entry['mode'], 1),
        }
    original = journal['npm_original']
    path = Path(original['path'])
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError('Original npm binary is not a regular file')
    with path.open('rb') as handle:
        digest = hashlib.file_digest(handle, 'sha256').hexdigest()
    result['npm_original'] = {
        'hash_matches_installed': digest == original['sha256'],
        # Device and inode may change after a normal Codespace restart.
        'metadata_matches_installed': (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode), info.st_nlink)
            == (original['uid'], original['gid'], original['mode'], original['nlink']),
        'nlink': info.st_nlink,
    }
    return result


def startup_evidence(home):
    """Record bounded metadata and fixed log categories; raw log text stays private."""
    result = {'files': {}, 'logs': {}, 'proves_autostart': False}
    for path in (home / '.local/bin/opencode-guardian.sh', Path('/workspaces/.opencode-recovery/start-opencode.sh'),
                 Path('/usr/local/share/ssh-init.sh')):
        try:
            info = path.lstat()
            if stat.S_ISREG(info.st_mode):
                with path.open('rb') as handle:
                    digest = hashlib.file_digest(handle, 'sha256').hexdigest()
                result['files'][str(path)] = {'sha256': digest, 'mode': oct(stat.S_IMODE(info.st_mode))}
        except FileNotFoundError:
            result['files'][str(path)] = {'state': 'missing'}
    for path in (home / '.opencode-serve.log', home / '.opencode-guardian.log',
                 Path('/workspaces/.opencode-recovery/start-opencode.log'),
                 home / '.local/state/opencode-startup/container.log',
                 home / '.local/state/opencode-startup/freellmapi.log',
                 home / '.local/state/opencode-startup/omniroute.log'):
        try:
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
                result['logs'][str(path)] = {'state': 'unsafe-or-not-owned'}
                continue
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, 'rb') as handle:
                actual = os.fstat(handle.fileno())
                if (info.st_dev, info.st_ino) != (actual.st_dev, actual.st_ino):
                    raise ValueError('Startup log changed during open')
                handle.seek(max(0, actual.st_size - 131072))
                tail = handle.read(131072).decode(errors='replace')
            lines = tail.splitlines()
            error_indices = {j for i, line in enumerate(lines) if re.search(r'error|fatal|ошибка|EADDRINUSE|ENOSPC', line, re.I)
                             for j in range(max(0, i-2), min(len(lines), i+4))}
            error_text = '\n'.join(lines[i] for i in sorted(error_indices))
            result['logs'][str(path)] = {
                'bytes': info.st_size, 'mtime_ns': info.st_mtime_ns,
                'error_lines_in_tail': len(re.findall(r'(?im)^.*(?:error|fatal|ошибка|EADDRINUSE|ENOSPC).*$' , tail)),
                'guardian_launch_markers': tail.count('Запуск: '),
                'guardian_ready_markers': tail.count('OK: OpenCode запущен и отвечает JSON'),
                'guardian_already_running_markers': tail.count('OK: OpenCode уже работает на порту'),
                'guardian_auth_markers': tail.count('OK: Basic auth активен'),
                'error_vocabulary': [word for word in re.findall(r'[a-z]+', error_text.lower()) if word in {
                    'npm', 'error', 'fatal', 'failed', 'failure', 'start', 'server', 'process', 'signal', 'sigterm',
                    'sigkill', 'sigint', 'killed', 'exit', 'code', 'update', 'upgrade', 'version', 'outdated',
                    'command', 'option', 'unknown', 'invalid', 'argument', 'usage', 'help', 'config', 'parse',
                    'syntax', 'bun', 'node', 'listen', 'timeout', 'fetch', 'connect', 'response', 'abort',
                    'package', 'missing', 'port', 'permission', 'deprecated', 'warning', 'unexpected',
                    'already', 'running', 'address', 'use', 'pid', 'lock', 'busy', 'interrupted', 'cancelled',
                    'shutdown', 'closed', 'status', 'log', 'logs', 'found', 'not', 'engine', 'sqlite',
                }][:160],
                'error_categories': {name: len(re.findall(pattern, error_text, re.I)) for name, pattern in {
                    'missing_path': r'ENOENT|no such file', 'address_conflict': r'EADDRINUSE',
                    'disk_full': r'ENOSPC|no space left', 'sqlite': r'SQLITE_[A-Z_]+|database is locked',
                    'permission': r'EACCES|EPERM|permission denied', 'model_fetch': r'models\\.dev|models fetch',
                    'connection': r'ECONNREFUSED|ECONNRESET|fetch failed|connection refused',
                    'timeout': r'ETIMEDOUT|timed out', 'encryption': r'ENCRYPTION_KEY|decrypt|encrypt',
                    'missing_module': r'MODULE_NOT_FOUND|ERR_MODULE_NOT_FOUND|Cannot find module',
                    'auth_failure': r'unauthorized|invalid.token|invalid.key|authentication failed',
                }.items()},
            }
        except FileNotFoundError:
            result['logs'][str(path)] = {'state': 'missing'}
    return result


def auth_change(root, home):
    path = home / '.local/share/opencode/auth.json'
    sources = json.loads((root / 'private-files-index.json').read_text())
    candidates = [(len(Path(source).parts), i, Path(source)) for i, source in enumerate(sources)
                  if path == Path(source) or Path(source) in path.parents]
    if not candidates:
        raise ValueError('Auth baseline not indexed')
    _, index, source = max(candidates)
    member = str(index)
    if path != source:
        member += '/' + path.relative_to(source).as_posix()
    with tarfile.open(root / 'private-files.tar') as archive:
        entry = archive.getmember(member)
        if not entry.isfile() or entry.size > 1048576:
            raise ValueError('Unsafe auth baseline')
        before = json.loads(archive.extractfile(entry).read())
    if path.is_symlink() or path.stat().st_size > 1048576:
        raise ValueError('Unsafe current auth file')
    after = json.loads(path.read_text())
    rows = []
    for name in sorted(set(before) | set(after)):
        old, new = before.get(name), after.get(name)
        if old == new:
            continue
        def kind(value):
            return value.get('type') if isinstance(value, dict) and value.get('type') in ('api', 'oauth', 'wellknown') else 'other'
        fields = ('type', 'key', 'access', 'refresh', 'expires', 'token', 'url')
        rows.append({'provider': name if re.fullmatch(r'[A-Za-z0-9_.-]{1,80}', name) else 'redacted',
                     'added': name not in before, 'removed': name not in after,
                     'old_type': kind(old), 'new_type': kind(new),
                     'changed_fields': [key for key in fields if isinstance(old, dict) and isinstance(new, dict) and old.get(key) != new.get(key)],
                     'other_fields_changed': isinstance(old, dict) and isinstance(new, dict) and any(old.get(k) != new.get(k) for k in (set(old) | set(new)) - set(fields))})
    return {'changes': rows, 'mtime_ns': path.stat().st_mtime_ns, 'actor_proven': False}


def main(run):
    if not re.fullmatch(r'[0-9]{1,20}', run):
        raise ValueError('Invalid report ID')
    os.umask(0o077)
    home = Path.home()
    inputs = home / '.local/state/opencode-cold-inputs/47229952449'
    def load(name):
        spec = importlib.util.spec_from_file_location(name, inputs / (name + '.py'))
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module
    r, a, e = (load(name) for name in ('opencode-codespace-rollout', 'opencode-state-audit', 'e2e'))
    out = {'mode': 'passive-current-state-verification', 'writes_to_live_database': False,
           'model_inference_calls': 0, 'services': {}, 'contexts': [], 'errors': {}}
    folder = home / '.local/state/opencode-archive-diagnostics' / run
    folder.mkdir(mode=0o700, exist_ok=False)
    def capture(name, function):
        try:
            out[name] = function()
        except Exception as error:
            out['errors'][name] = {'error_class': type(error).__name__, 'private_error': str(error)}
    try:
        server = r.Server.discover()
        server.health()
        path = Path('/proc') / str(server.pid) / 'exe'
        info = server.executable.lstat()
        actual = r.digest(path)
        out['managed'] = {'pid': server.pid, 'path': str(server.executable), 'sha256': actual,
                          'uid': info.st_uid, 'nlink': info.st_nlink, 'mode': oct(stat.S_IMODE(info.st_mode))}
        if (actual != EXPECTED or server.executable != home / '.local/share/opencode-managed/opencode'
                or info.st_uid != os.getuid() or info.st_nlink != 1 or info.st_mode & 0o6022):
            raise ValueError('Running executable identity or ownership is unexpected')
        out['auth_401_200'] = True
        processes = []
        for proc in Path('/proc').glob('[0-9]*'):
            try:
                if proc.stat().st_uid != os.getuid():
                    continue
                args = (proc / 'cmdline').read_bytes().split(b'\0')
                if args and Path(os.fsdecode(args[0])).name in ('opencode', 'opencode.exe') and b'serve' in args:
                    processes.append(int(proc.name))
            except (FileNotFoundError, ProcessLookupError):
                continue
        out['serve_pids'] = sorted(processes)
        if out['serve_pids'] != [server.pid]:
            raise ValueError('Unexpected duplicate OpenCode server processes')
        root = home / '.local/state/opencode-rollout' / INSTALL
        def baseline():
            sums = json.loads((root / 'backup-checksums.json').read_text())
            if set(sums) != {'opencode.db', 'private-files.tar', 'private-files-index.json'}:
                raise ValueError('Unexpected backup checksum manifest')
            if not all(r.digest(root / name) == digest for name, digest in sums.items()):
                raise ValueError('Installation backup checksum mismatch')
            journal = json.loads((root / 'journal.json').read_text())
            if journal.get('committed') is not True:
                raise ValueError('Installation journal not committed')
            return journal
        journal = baseline()
        out['backup_checksums_verified'] = True
        capture('auth_change', lambda: auth_change(root, home))
        capture('managed_selection', lambda: managed_selection(journal, home))
        capture('history', lambda: history_delta(root / 'opencode.db', server.database()))
        def file_inventory():
            return {kind: {path: snapshot_files(node, path) for path, node in paths.items()}
                    for kind, paths in journal['files'].items()}
        capture('baseline_file_inventory', file_inventory)
        def snapshots():
            old = json.loads((home / '.local/state/opencode-cold-validation/47229952449/journal.json').read_text())
            previous = set(old['snapshots'])
            current = {p.name for p in (Path('/workspaces/.arena-shared-memory') / 'snapshots').iterdir()}
            return {'original_count': len(previous), 'current_count': len(current),
                    'missing_original_names': sorted(previous - current), 'at_least_seven': len(current) >= 7}
        capture('memory_snapshots', snapshots)
        capture('startup', lambda: startup_evidence(home))
        capture('gateway_metadata', e.gateway_audit)
        contexts = r.inventory(server)
        for context in contexts:
            query = r.query_for(context)
            row = {'directory': context[0], 'exists': Path(context[0]).is_dir()}
            for route in ('/pty', '/command', '/session/status'):
                try:
                    code, value = server.get(route, query)
                    row[route] = {'status': code, 'count': len(value)}
                except Exception as error:
                    row[route] = {'error_class': type(error).__name__, 'private_error': str(error)}
            if row['exists']:
                try:
                    row['skills'] = sorted(x['name'] for x in server.get('/skill', query)[1])
                    row['agents'] = sorted(x['name'] for x in server.get('/agent', query)[1])
                    row['mcp'] = {k: v.get('status') for k, v in server.get('/mcp', query)[1].items()}
                except Exception as error:
                    row['inventory_error'] = type(error).__name__
            out['contexts'].append(row)
        capture('sse', lambda: [e.sse(server, {'directory': '/home/codespace/youtube-factory'}) for _ in range(2)])
        for port, route in ((3001, '/v1/models'), (20128, '/api/health'), (4097, '/')):
            connection = http.client.HTTPConnection('127.0.0.1', port, timeout=6)
            try:
                connection.request('GET', route, headers={'Connection': 'close'})
                response = connection.getresponse()
                out['services'][str(port)] = {'status': response.status}
                response.read(65536)
            except Exception as error:
                out['services'][str(port)] = {'error_class': type(error).__name__}
            finally:
                connection.close()
        out['status'] = 'collected-review-required'
    except Exception as error:
        out.update(status='stopped', error_class=type(error).__name__, private_error=str(error))
    out['created_ns'] = time.time_ns()
    path = folder / 'report.json'
    with path.open('x') as handle:
        json.dump(out, handle, ensure_ascii=False)
    path.chmod(0o600)
    print(json.dumps({'status': out['status'], 'report_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                      'history_checked': 'history' in out, 'section_errors': sorted(out['errors'])}))
    return 0 if out['status'] == 'collected-review-required' else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
