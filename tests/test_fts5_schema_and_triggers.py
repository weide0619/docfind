from app.store import initialize, search


def test_insert_update_rebuild_and_delete(tmp_path):
    db = initialize(tmp_path / "s.db", tmp_path)
    db.execute("INSERT INTO documents(id,workspace_id,rel_path,acl_tag_dir) VALUES(1,1,'x','')")
    db.execute("INSERT INTO doc_locations VALUES(1,1,'text','L1','old','old','filename')")

    def hits(q):
        return search(db, "staff", q)["total"]

    assert hits("old") == hits("filename") == 1
    db.execute("UPDATE doc_locations SET tokenized_text='fresh', file_name_tokens='renamed'")
    assert hits("old") == hits("filename") == 0
    assert hits("fresh") == hits("renamed") == 1
    db.execute("INSERT INTO fts_locations(fts_locations) VALUES('rebuild')")
    assert hits("fresh") == 1
    db.execute("DELETE FROM documents")
    assert hits("fresh") == 0
    db.execute("INSERT INTO fts_locations(fts_locations) VALUES('rebuild')")
    assert hits("fresh") == 0
    db.close()


def test_content_precedes_repeated_filename(tmp_path):
    db = initialize(tmp_path / "rank.db", tmp_path)
    db.execute(
        "INSERT INTO documents(id,workspace_id,rel_path,acl_tag_dir) VALUES(1,1,'price.xlsx',''),(2,1,'notes.txt','')"
    )
    for i in range(30):
        db.execute(
            "INSERT INTO doc_locations(document_id,loc_type,loc_label,raw_text,tokenized_text,file_name_tokens) VALUES(1,'excel_cell',?,'5','5','price')",
            (str(i),),
        )
    db.execute(
        "INSERT INTO doc_locations(document_id,loc_type,loc_label,raw_text,tokenized_text,file_name_tokens) VALUES(2,'text','1','pump price','pump price','notes')"
    )
    results = search(db, "staff", "price")
    assert results["total"] == 31 and results["hits"][0]["rel_path"] == "notes.txt"
    db.close()
