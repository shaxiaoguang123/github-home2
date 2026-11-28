SCHEMA='''
CREATE TABLE IF NOT EXISTS admin(id INTEGER PRIMARY KEY CHECK(id=1), username TEXT UNIQUE NOT NULL, password TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, csrf TEXT NOT NULL, expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS failures(ip TEXT PRIMARY KEY, count INTEGER NOT NULL, until REAL NOT NULL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS categories(id INTEGER PRIMARY KEY,parent INTEGER REFERENCES categories(id) ON DELETE RESTRICT,name TEXT NOT NULL,sort INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS entries(id INTEGER PRIMARY KEY,kind TEXT NOT NULL,title TEXT NOT NULL,body TEXT NOT NULL DEFAULT '',category INTEGER REFERENCES categories(id) ON DELETE SET NULL,tags TEXT NOT NULL DEFAULT '',visibility TEXT NOT NULL DEFAULT 'private',status TEXT NOT NULL DEFAULT 'draft',extra TEXT NOT NULL DEFAULT '{}',private TEXT NOT NULL DEFAULT '{}',pinned INTEGER NOT NULL DEFAULT 0,created TEXT NOT NULL,updated TEXT NOT NULL,deleted INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS entries_kind ON entries(kind,deleted,visibility,status); CREATE INDEX IF NOT EXISTS entries_category ON entries(category);
CREATE TABLE IF NOT EXISTS revisions(id INTEGER PRIMARY KEY,entry INTEGER REFERENCES entries(id) ON DELETE CASCADE,snapshot TEXT NOT NULL,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reviews(entry INTEGER PRIMARY KEY REFERENCES entries(id) ON DELETE CASCADE,due TEXT NOT NULL,state TEXT NOT NULL DEFAULT '{}',mastery INTEGER DEFAULT 0,paused INTEGER DEFAULT 0,wrong INTEGER DEFAULT 0,favorite INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS review_logs(id INTEGER PRIMARY KEY,entry INTEGER REFERENCES entries(id) ON DELETE CASCADE,rating INTEGER NOT NULL,created TEXT NOT NULL,previous TEXT,new TEXT);
CREATE TABLE IF NOT EXISTS practice(id INTEGER PRIMARY KEY,items TEXT NOT NULL,answers TEXT NOT NULL DEFAULT '{}',position INTEGER DEFAULT 0,created TEXT,finished TEXT);
CREATE TABLE IF NOT EXISTS study(id INTEGER PRIMARY KEY,start TEXT NOT NULL,end TEXT,seconds INTEGER DEFAULT 0,active_since TEXT,category INTEGER REFERENCES categories(id) ON DELETE SET NULL);
CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY,name TEXT NOT NULL,sha TEXT UNIQUE NOT NULL,ext TEXT NOT NULL,size INTEGER NOT NULL,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS imports(id INTEGER PRIMARY KEY,file INTEGER REFERENCES files(id),status TEXT NOT NULL,pages TEXT NOT NULL DEFAULT '[]',error TEXT,created TEXT NOT NULL,confirmed INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,action TEXT,entity TEXT,created TEXT);
CREATE VIRTUAL TABLE IF NOT EXISTS entry_fts USING fts5(title,body,tags,content='entries',content_rowid='id',tokenize='trigram');
CREATE TRIGGER IF NOT EXISTS fts_insert AFTER INSERT ON entries BEGIN INSERT INTO entry_fts(rowid,title,body,tags) VALUES(new.id,new.title,new.body,new.tags); END;
CREATE TRIGGER IF NOT EXISTS fts_delete AFTER DELETE ON entries BEGIN INSERT INTO entry_fts(entry_fts,rowid,title,body,tags) VALUES('delete',old.id,old.title,old.body,old.tags); END;
CREATE TRIGGER IF NOT EXISTS fts_update AFTER UPDATE ON entries BEGIN INSERT INTO entry_fts(entry_fts,rowid,title,body,tags) VALUES('delete',old.id,old.title,old.body,old.tags); INSERT INTO entry_fts(rowid,title,body,tags) VALUES(new.id,new.title,new.body,new.tags); END;
PRAGMA user_version=1;
'''
