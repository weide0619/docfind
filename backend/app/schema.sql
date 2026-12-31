PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS workspaces(id INTEGER PRIMARY KEY, root TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,role TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS acl_rules(workspace_id INTEGER REFERENCES workspaces(id),relative_dir_prefix TEXT NOT NULL,role TEXT NOT NULL,effect TEXT CHECK(effect IN ('ALLOW','DENY')),PRIMARY KEY(workspace_id,relative_dir_prefix,role,effect));
CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY,workspace_id INTEGER REFERENCES workspaces(id),rel_path TEXT NOT NULL,sha256 TEXT,mtime_ns INTEGER,size_bytes INTEGER,acl_tag_dir TEXT,ocr_status TEXT,UNIQUE(workspace_id,rel_path));
CREATE INDEX IF NOT EXISTS digest ON documents(sha256);
CREATE TABLE IF NOT EXISTS doc_locations(id INTEGER PRIMARY KEY AUTOINCREMENT,document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,loc_type TEXT NOT NULL,loc_label TEXT NOT NULL,raw_text TEXT NOT NULL,tokenized_text TEXT NOT NULL,file_name_tokens TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS doc_idx ON doc_locations(document_id);
CREATE VIRTUAL TABLE IF NOT EXISTS fts_locations USING fts5(tokenized_text,file_name_tokens,content='doc_locations',content_rowid='id',tokenize='unicode61 remove_diacritics 2');
CREATE TRIGGER IF NOT EXISTS doc_locations_ai AFTER INSERT ON doc_locations BEGIN
 INSERT INTO fts_locations(rowid,tokenized_text,file_name_tokens) VALUES(new.id,new.tokenized_text,new.file_name_tokens);
END;
CREATE TRIGGER IF NOT EXISTS doc_locations_ad AFTER DELETE ON doc_locations BEGIN
 INSERT INTO fts_locations(fts_locations,rowid,tokenized_text,file_name_tokens) VALUES('delete',old.id,old.tokenized_text,old.file_name_tokens);
END;
CREATE TRIGGER IF NOT EXISTS doc_locations_au AFTER UPDATE ON doc_locations BEGIN
 INSERT INTO fts_locations(fts_locations,rowid,tokenized_text,file_name_tokens) VALUES('delete',old.id,old.tokenized_text,old.file_name_tokens);
 INSERT INTO fts_locations(rowid,tokenized_text,file_name_tokens) VALUES(new.id,new.tokenized_text,new.file_name_tokens);
END;
CREATE TABLE IF NOT EXISTS ocr_blocks(id INTEGER PRIMARY KEY,location_id INTEGER REFERENCES doc_locations(id) ON DELETE CASCADE,text TEXT,confidence REAL,bbox_json TEXT,image_width INTEGER,image_height INTEGER);
CREATE INDEX IF NOT EXISTS block_idx ON ocr_blocks(location_id);
CREATE TABLE IF NOT EXISTS ocr_cache(image_sha256 TEXT PRIMARY KEY,ocr_text TEXT,blocks_json TEXT,image_width INTEGER,image_height INTEGER,engine_version TEXT,created_at INTEGER);
