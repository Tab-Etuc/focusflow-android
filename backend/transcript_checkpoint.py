"""Versioned transcript checkpoints and deterministic terminology normalization."""
import hashlib
import json
import os
import re
import unicodedata
from pathlib import Path

from backend.processing import Span, ProcessingError


def profile():
    # The dictionary is optional and contains literal substitutions, never code.
    mapping={"left join":"LEFT JOIN","right join":"RIGHT JOIN","inner join":"INNER JOIN",
             "full outer join":"FULL OUTER JOIN","group by":"GROUP BY","order by":"ORDER BY",
             "sql":"SQL","null":"NULL"}
    path=os.getenv("FOCUSFLOW_TERM_DICTIONARY","")
    if path:
        try:
            file=Path(path)
            if file.stat().st_size>1000000:
                raise ValueError
            custom=json.loads(file.read_text(encoding="utf-8"))
            if not isinstance(custom,dict) or len(custom)>5000 or any(not isinstance(k,str) or not k or len(k)>100 or not isinstance(v,str) or len(v)>100 for k,v in custom.items()):
                raise ValueError
            mapping.update(custom)
        except (OSError,ValueError):
            raise ProcessingError("invalid_term_dictionary") from None
    contract={"version":1,"model":os.getenv("FOCUSFLOW_WHISPER_MODEL","small"),
              "language":os.getenv("FOCUSFLOW_WHISPER_LANGUAGE","zh"),"beam":5,"block_seconds":900,"dictionary":mapping}
    key=hashlib.sha256(json.dumps(contract,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    return key,mapping


def normalize_spans(spans,mapping):
    lookup={unicodedata.normalize("NFKC",k).casefold():v for k,v in mapping.items()}
    if not lookup:
        return spans
    patterns=[]
    for word in sorted(lookup,key=len,reverse=True):
        escaped=re.escape(word)
        if word.isascii():
            escaped=r"(?<![A-Za-z0-9_])"+escaped+r"(?![A-Za-z0-9_])"
        patterns.append(escaped)
    expression=re.compile("|".join(patterns),re.I)
    def rewrite(text):
        normalized=unicodedata.normalize("NFKC",text)
        return expression.sub(lambda m:lookup.get(m.group(0).casefold(),m.group(0)),normalized).strip()
    return [Span(span.start_ms,span.end_ms,rewrite(span.text)) for span in spans]


class TranscriptCheckpoint:
    def __init__(self,db,job):
        self.db=db
        self.job=job
        self.key,self.mapping=profile()
        with db.snapshot() as conn:
            self.blocks={row["block_index"]:json.loads(row["spans"]) for row in conn.execute(
                "SELECT block_index,spans FROM transcript_checkpoints WHERE video_id=? AND source_key=? AND profile=?",
                (job["id"],job["source_key"],self.key))}
    def load(self,index):
        if index not in self.blocks:
            return None
        return [Span(**item) for item in self.blocks[index]]
    def save(self,index,spans):
        payload=json.dumps([{"start_ms":s.start_ms,"end_ms":s.end_ms,"text":s.text} for s in spans],ensure_ascii=False)
        with self.db.transaction() as conn:
            if not conn.execute("SELECT 1 FROM videos WHERE id=? AND attempt=? AND status='processing'",(self.job["id"],self.job["attempt"])).fetchone():
                raise ProcessingError("worker_lease_expired")
            conn.execute("DELETE FROM transcript_checkpoints WHERE video_id=? AND (source_key!=? OR profile!=?)",
                         (self.job["id"],self.job["source_key"],self.key))
            conn.execute("""INSERT INTO transcript_checkpoints(video_id,source_key,profile,block_index,spans)
                VALUES(?,?,?,?,?) ON CONFLICT(video_id,source_key,profile,block_index) DO UPDATE SET spans=excluded.spans""",
                (self.job["id"],self.job["source_key"],self.key,index,payload))
