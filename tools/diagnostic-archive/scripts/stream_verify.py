"""Verify GNU/PAX gzip tar against a source manifest without extracting files.
Fail closed on unknown metadata, duplicate paths, special files and ACLs.
"""
import decimal
import hashlib
import posixpath
import struct
import tarfile

class VerificationError(Exception): pass


def _acl_binary(raw):
    if len(raw)<4 or struct.unpack_from('<I',raw)[0] != 2 or (len(raw)-4)%8:
        raise VerificationError('invalid POSIX ACL binary')
    tags={1:'user:',2:'user',4:'group:',8:'group',16:'mask:',32:'other:'}
    result=[]
    for off in range(4,len(raw),8):
        tag,perm,qual=struct.unpack_from('<HHI',raw,off)
        if tag not in tags or perm>7: raise VerificationError('unknown ACL entry')
        label=tags[tag]
        if tag in (2,8):
            if qual==0xffffffff: raise VerificationError('missing ACL qualifier')
            label += ':'+str(qual)
        elif qual!=0xffffffff: raise VerificationError('unexpected ACL qualifier')
        result.append((label,perm))
    if len(result)!=len(set(k for k,_ in result)): raise VerificationError('duplicate ACL')
    return dict(result)

def _acl_text(text):
    result={}
    for line in text.splitlines():
        fields=line.split(':')
        if len(fields)!=3 or fields[0] not in ('user','group','mask','other'):
            raise VerificationError('unsupported ACL text')
        typ,qual,perms=fields
        if len(perms)!=3 or any(c not in 'rwx-' for c in perms): raise VerificationError('invalid ACL perms')
        if any(c not in (expected,'-') for c,expected in zip(perms,'rwx')): raise VerificationError('invalid ACL perms')
        if qual and (typ not in ('user','group') or not qual.isdecimal()): raise VerificationError('non-numeric ACL qualifier')
        key=typ+':'+qual
        if key in result: raise VerificationError('duplicate ACL text')
        result[key]=sum(v for c,v in zip(perms,(4,2,1)) if c!='-')
    return result

def _verify_acl(m, record):
    attrs=record['xattrs']; mode=record['mode']
    basic={'user:':(mode>>6)&7,'group:':(mode>>3)&7,'other:':mode&7}
    for kind in ('access','default'):
        key='system.posix_acl_'+kind
        expected=_acl_binary(bytes.fromhex(attrs[key])) if key in attrs else (basic if kind=='access' and record['kind']!='l' else None)
        text=m.pax_headers.get('SCHILY.acl.'+kind)
        if expected is not None and text is not None and _acl_text(text)!=expected:
            raise VerificationError('POSIX ACL mismatch')
        if key in attrs and text is None:
            raise VerificationError('POSIX ACL missing from archive')
        if expected is None and text is not None:
            raise VerificationError('unexpected POSIX ACL')

def verify(archive, basename, expected):
    records, expected_links = expected
    if not basename or '/' in basename or basename in ('.', '..'):
        raise VerificationError('invalid root')
    seen = {}
    data_links = {}
    try:
        with tarfile.open(archive, mode='r|gz', encoding='utf-8', errors='surrogateescape') as tf:
            for m in tf:
                name = m.name.removesuffix('/')
                if name != basename and not name.startswith(basename + '/'):
                    raise VerificationError('outside source root')
                if posixpath.normpath(name) != name or name.startswith('/'):
                    raise VerificationError('unsafe name')
                rel = '' if name == basename else name[len(basename)+1:]
                if rel in seen or rel not in records:
                    raise VerificationError('duplicate or unknown member')
                r = records[rel]
                kind = 'd' if m.isdir() else 'f' if m.isreg() or m.islnk() else 'l' if m.issym() else None
                if kind != r['kind'] or kind is None:
                    raise VerificationError('member type mismatch')
                if (m.mode & 0o7777, m.uid, m.gid) != (r['mode'], r['uid'], r['gid']):
                    raise VerificationError('permission or owner mismatch')
                ts = m.pax_headers.get('mtime', str(m.mtime))
                if int(decimal.Decimal(ts) * 1000000000) != r['mtime_ns']:
                    raise VerificationError('timestamp mismatch')
                if not m.islnk(): _verify_acl(m, r)
                allowed = {'mtime', 'path', 'linkpath', 'size', 'uid', 'gid', 'uname', 'gname'}
                for k in m.pax_headers:
                    if k not in allowed and not k.startswith('SCHILY.xattr.') and k not in ('SCHILY.acl.access','SCHILY.acl.default'):
                        raise VerificationError('unsupported PAX metadata')
                attrs = {k[len('SCHILY.xattr.'):]: v.encode('utf-8','surrogateescape').hex()
                         for k,v in m.pax_headers.items() if k.startswith('SCHILY.xattr.')}
                if m.islnk():
                    link = m.linkname
                    if not link.startswith(basename + '/') or posixpath.normpath(link) != link:
                        raise VerificationError('unsafe hardlink')
                    target = link[len(basename)+1:]
                    if target not in seen or seen[target] != 'data' or records[target] != r:
                        raise VerificationError('hardlink target mismatch')
                    if attrs and attrs != r['xattrs']:
                        raise VerificationError('hardlink xattr mismatch')
                    data_links[rel] = target
                    seen[rel] = 'hardlink'
                else:
                    if attrs != r['xattrs']:
                        raise VerificationError('xattr mismatch')
                    if kind == 'l' and m.linkname != r['target']:
                        raise VerificationError('symlink mismatch')
                    if kind == 'f':
                        if m.size != r['size']: raise VerificationError('size mismatch')
                        stream = tf.extractfile(m)
                        if stream is None: raise VerificationError('missing file payload')
                        h = hashlib.sha256()
                        for block in iter(lambda: stream.read(1024*1024), b''): h.update(block)
                        if h.hexdigest() != r['sha256']: raise VerificationError('content mismatch')
                        data_links[rel] = rel
                        seen[rel] = 'data'
                    else:
                        seen[rel] = kind
        if set(seen) != set(records): raise VerificationError('missing member')
        groups = {}
        for path, target in data_links.items(): groups.setdefault(target, []).append(path)
        if sorted(sorted(g) for g in groups.values() if len(g)>1) != expected_links:
            raise VerificationError('hardlink groups mismatch')
        # tarfile may stop after end-of-archive blocks, so force verification of
        # the gzip trailer and all concatenated members separately without storing.
        import gzip
        with gzip.open(archive, 'rb') as gz:
            while gz.read(1024*1024): pass
    except (tarfile.TarError, OSError, EOFError, UnicodeError, decimal.InvalidOperation, ValueError) as exc:
        raise VerificationError('invalid or truncated archive') from exc
