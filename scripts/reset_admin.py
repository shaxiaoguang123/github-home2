"""Run locally after stopping the server. Never provide a password as a CLI argument."""
import getpass,sys,os,sqlite3
from pathlib import Path
from argon2 import PasswordHasher
path=Path(os.getenv('WORKSPACE_DATA','data'))/'workspace.sqlite3'
if not path.exists():sys.exit('Database does not exist. Start the application and initialize the administrator.')
u=input('New administrator username: ').strip();p=getpass.getpass('New password (8+ characters): ')
if not u or len(u)>80 or not 8<=len(p)<=200 or p!=getpass.getpass('Repeat password: '):sys.exit('Invalid or mismatched credentials')
with sqlite3.connect(path) as db:
    db.execute('INSERT INTO admin(id,username,password) VALUES(1,?,?) ON CONFLICT(id) DO UPDATE SET username=excluded.username,password=excluded.password',(u,PasswordHasher().hash(p)));db.execute('DELETE FROM sessions')
print('Credentials reset; existing sessions invalidated.')
