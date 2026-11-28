"""Offline-only restore. Stop all server processes first; original data is retained."""
import argparse, datetime, hashlib, json, os, re, shutil, sqlite3, tempfile, zipfile
from pathlib import Path


def restore(archive: Path, target: Path, confirm: bool):
    if not confirm: raise ValueError('Pass --confirm only after stopping the server and reviewing the backup.')
    target=target.resolve(); target.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix='margin-restore-',dir=target.parent)); (stage/'uploads').mkdir()
    try:
        with zipfile.ZipFile(archive) as z:
            names=z.namelist()
            if len(names)!=len(set(names)) or not {'manifest.json','workspace.sqlite3'}<=set(names):raise ValueError('Invalid archive manifest')
            if sum(x.file_size for x in z.infolist())>2*1024**3:raise ValueError('Archive exceeds 2 GiB restore limit')
            if json.loads(z.read('manifest.json')).get('version')!=1:raise ValueError('Unsupported backup version')
            for n in names:
                if n=='manifest.json':continue
                if n!='workspace.sqlite3' and not re.fullmatch(r'uploads/[0-9a-f]{64}\.(pdf|png|jpg|webp|txt)',n):raise ValueError('Unsafe or unsupported archive path: '+n)
                data=z.read(n)
                if n.startswith('uploads/') and hashlib.sha256(data).hexdigest()!=Path(n).stem:raise ValueError('Attachment digest mismatch')
                (stage/n).write_bytes(data)
        with sqlite3.connect(stage/'workspace.sqlite3') as db:
            if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('Database integrity check failed')
            if db.execute('PRAGMA user_version').fetchone()[0]!=1:raise ValueError('Unsupported schema version')
            if db.execute('PRAGMA foreign_key_check').fetchone():raise ValueError('Broken foreign keys')
            for sha,ext in db.execute('SELECT sha,ext FROM files'):
                if not re.fullmatch('[0-9a-f]{64}',sha) or ext not in ('pdf','png','jpg','webp','txt') or not (stage/'uploads'/(sha+'.'+ext)).is_file():raise ValueError('Missing or invalid attachment')
            db.execute('DELETE FROM sessions');db.commit()
        original=None
        if target.exists():
            original=target.with_name(target.name+'.before-restore-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'));target.rename(original)
        try:stage.rename(target)
        except Exception:
            if original:original.rename(target)
            raise
        return original
    finally:
        if stage.exists():shutil.rmtree(stage)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('archive',type=Path);p.add_argument('--data',type=Path,default=Path(os.environ.get('WORKSPACE_DATA','data')));p.add_argument('--confirm',action='store_true');a=p.parse_args();print('Previous data retained at:',restore(a.archive,a.data,a.confirm))
