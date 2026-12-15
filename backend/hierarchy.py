"""Course-scoped parent/child retrieval built from ordered leaf embeddings."""
import heapq
import os

import numpy as np

from backend.ai import ProviderError


def build_parents(conn,video_id):
    rows=conn.execute("SELECT id,start_ms,end_ms,vector,model,dimension FROM segments WHERE video_id=? ORDER BY start_ms,id",(video_id,)).fetchall()
    conn.execute("DELETE FROM segment_parents WHERE video_id=?",(video_id,))
    for offset in range(0,len(rows),3):
        group=rows[offset:offset+3]
        if len({(row["model"],row["dimension"]) for row in group})!=1:
            raise ProviderError("embedding_contract_mismatch")
        vectors=np.stack([np.frombuffer(row["vector"],dtype="<f4") for row in group])
        if not np.isfinite(vectors).all() or vectors.shape[1]!=group[0]["dimension"]:
            raise ProviderError("invalid_stored_embedding")
        parent=vectors.mean(axis=0)
        norm=float(np.linalg.norm(parent))
        if norm<=1e-8:
            continue
        identifier=conn.execute(
            "INSERT INTO segment_parents(video_id,start_ms,end_ms,vector,model,dimension) VALUES(?,?,?,?,?,?)",
            (video_id,group[0]["start_ms"],max(row["end_ms"] for row in group),
             (parent/norm).astype("<f4").tobytes(),group[0]["model"],group[0]["dimension"])).lastrowid
        conn.executemany("INSERT INTO segment_parent_children(parent_id,segment_id,position) VALUES(?,?,?)",
                         [(identifier,row["id"],i) for i,row in enumerate(group)])
    conn.execute("INSERT OR REPLACE INTO hierarchy_indexed(video_id) VALUES(?)",(video_id,))


def backfill_one(db):
    """Build at most one legacy video's hierarchy per worker iteration."""
    with db.transaction() as conn:
        row=conn.execute("""SELECT v.id FROM videos v LEFT JOIN hierarchy_indexed h ON h.video_id=v.id
            WHERE v.status='completed' AND h.video_id IS NULL AND EXISTS(SELECT 1 FROM segments s WHERE s.video_id=v.id)
            ORDER BY v.id LIMIT 1""").fetchone()
        if not row:
            return False
        try:
            build_parents(conn,row["id"])
        except (ProviderError,ValueError):
            conn.execute("DELETE FROM segment_parents WHERE video_id=?",(row["id"],))
            conn.execute("INSERT OR REPLACE INTO hierarchy_indexed(video_id) VALUES(?)",(row["id"],))
        return True


def hierarchy_ranks(conn,course_id,vector,model,limit=10):
    if os.getenv("FOCUSFLOW_HIERARCHICAL_RETRIEVAL","1")!="1":
        return []
    cursor=conn.execute("""SELECT p.id,p.vector,p.model,p.dimension FROM segment_parents p
        JOIN course_videos cv ON cv.video_id=p.video_id JOIN videos v ON v.id=p.video_id
        WHERE cv.course_id=? AND v.status='completed'""",(course_id,))
    heap=[]
    while rows:=cursor.fetchmany(128):
        compatible=[r for r in rows if r["model"]==model and r["dimension"]==len(vector) and len(r["vector"])==len(vector)*4]
        if not compatible:
            continue
        scores=np.stack([np.frombuffer(r["vector"],dtype="<f4") for r in compatible])@vector
        for row,score in zip(compatible,scores):
            if not np.isfinite(score):
                continue
            candidate=(float(score),-row["id"])
            if len(heap)<limit:
                heapq.heappush(heap,candidate)
            else:
                heapq.heappushpop(heap,candidate)
    parents=[-i for _,i in sorted(heap,reverse=True)]
    if not parents:
        return []
    placeholders=",".join("?" for _ in parents)
    children=conn.execute(f"""SELECT pc.parent_id,pc.segment_id,s.vector FROM segment_parent_children pc
        JOIN segments s ON s.id=pc.segment_id JOIN segment_parents p ON p.id=pc.parent_id
        JOIN course_videos cv ON cv.video_id=s.video_id AND cv.course_id=?
        WHERE pc.parent_id IN ({placeholders}) AND s.video_id=p.video_id""",(course_id,*parents)).fetchall()
    grouped={}
    for child in children:
        score=float(np.frombuffer(child["vector"],dtype="<f4")@vector)
        grouped.setdefault(child["parent_id"],[]).append((score,child["segment_id"]))
    return [i for p in parents for _,i in sorted(grouped.get(p,[]),key=lambda x:(-x[0],x[1]))]
