import html
import re
import time
from dataclasses import dataclass

from backend.ai import ProviderError

MAX_VIDEO_MS = 24 * 60 * 60 * 1000
TIME = re.compile(r"(?:(\d{1,3}):)?(\d{2}):(\d{2})[.,](\d{3})")
WORDS = re.compile(r"[a-zA-Z0-9_]+|[\u3400-\u9fff]+")
CJK = re.compile(r"[\u3400-\u9fff]+")


class ProcessingError(RuntimeError):
    pass


@dataclass(frozen=True)
class Span:
    start_ms: int
    end_ms: int
    text: str


def _timestamp(value):
    match = TIME.fullmatch(value)
    if not match:
        raise ProcessingError("invalid_caption_timestamp")
    hours, minutes, seconds, millis = map(lambda x: int(x or 0), match.groups())
    if minutes >= 60 or seconds >= 60:
        raise ProcessingError("invalid_caption_timestamp")
    return ((hours*60+minutes)*60+seconds)*1000+millis


def parse_captions(content):
    spans = []
    for block in re.split(r"\n\s*\n", content.replace("\r\n", "\n").replace("\r", "\n").strip("\ufeff\n ")):
        lines = block.splitlines()
        if not lines or lines[0].startswith(("WEBVTT", "NOTE", "STYLE", "REGION")):
            continue
        index = next((i for i, line in enumerate(lines[:2]) if "-->" in line), None)
        if index is None:
            raise ProcessingError("invalid_caption_format")
        start, end = (part.strip() for part in lines[index].split("-->", 1))
        if not end.split():
            raise ProcessingError("invalid_caption_timestamp")
        start_ms, end_ms = _timestamp(start), _timestamp(end.split()[0])
        text = html.unescape(re.sub(r"<[^>]+>", "", " ".join(lines[index+1:]))).strip()
        if not 0 <= start_ms < end_ms <= MAX_VIDEO_MS:
            raise ProcessingError("invalid_caption_range")
        if text:
            spans.append(Span(start_ms,end_ms,text))
        if len(spans)>50000:
            raise ProcessingError("too_many_captions")
    if not spans:
        raise ProcessingError("empty_transcript")
    return sorted(spans,key=lambda item: (item.start_ms,item.end_ms))


def terms(text):
    result = []
    for word in WORDS.findall(text.lower()):
        if CJK.fullmatch(word) and len(word)>1:
            result.extend(word[i:i+2] for i in range(len(word)-1))
        else:
            result.append(word)
    return " ".join(result)


def chunk_spans(spans):
    current = []
    length = 0
    chunks = []
    for span in spans:
        text = " ".join(span.text.split())
        if not text:
            continue
        if span.start_ms < 0 or span.end_ms <= span.start_ms:
            raise ProcessingError("invalid_transcript_range")
        if current and (len(current)>=6 or length+len(text)+1>220 or span.end_ms-current[0].start_ms>45000):
            chunks.append(Span(current[0].start_ms, max(s.end_ms for s in current), " ".join(s.text for s in current)))
            current, length = [], 0
        current.append(Span(span.start_ms,span.end_ms,text))
        length += len(text)+1
    if current:
        chunks.append(Span(current[0].start_ms,max(s.end_ms for s in current)," ".join(s.text for s in current)))
    if not chunks:
        raise ProcessingError("empty_transcript")
    return chunks


def claim_job(db):
    with db.transaction() as conn:
        row = conn.execute("SELECT * FROM videos WHERE status='queued' ORDER BY id LIMIT 1").fetchone()
        if not row:
            return None
        conn.execute("UPDATE videos SET status='processing',attempt=attempt+1,error=NULL,updated_at=? WHERE id=?",
                     (int(time.time()),row["id"]))
        return dict(conn.execute("SELECT * FROM videos WHERE id=?", (row["id"],)).fetchone())


def heartbeat(db, job):
    with db.transaction() as conn:
        return conn.execute("UPDATE videos SET updated_at=? WHERE id=? AND attempt=? AND status='processing'",
                            (int(time.time()),job["id"],job["attempt"])).rowcount == 1


def recover_stale(db, age=600):
    with db.transaction() as conn:
        return conn.execute("UPDATE videos SET status='failed',error='worker_lease_expired',updated_at=? WHERE status='processing' AND updated_at<?",
                            (int(time.time()),int(time.time())-age)).rowcount


def finish_job(db, job, spans, duration_ms, ai):
    if not 0<duration_ms<=MAX_VIDEO_MS:
        raise ProcessingError("invalid_video_duration")
    chunks = chunk_spans(sorted(spans,key=lambda s: (s.start_ms,s.end_ms)))
    if any(span.start_ms>=duration_ms or span.end_ms>duration_ms+1000 for span in chunks):
        raise ProcessingError("transcript_exceeds_duration")
    with db.connect() as conn:
        current = conn.execute("SELECT status,attempt FROM videos WHERE id=?", (job["id"],)).fetchone()
    if not current or current["status"]!="processing" or current["attempt"]!=job["attempt"]:
        return False
    vectors = []
    for offset in range(0,len(chunks),32):
        vectors.extend(ai.embed([span.text for span in chunks[offset:offset+32]]))
    if len(vectors)!=len(chunks) or len({len(vector) for vector in vectors})!=1:
        raise ProcessingError("embedding_dimension_mismatch")
    now = int(time.time())
    with db.transaction() as conn:
        current = conn.execute("SELECT status,attempt FROM videos WHERE id=?", (job["id"],)).fetchone()
        if not current or current["status"]!="processing" or current["attempt"]!=job["attempt"]:
            return False
        conn.execute("DELETE FROM segments WHERE video_id=?", (job["id"],))
        conn.execute("DELETE FROM multimodal_jobs WHERE video_id=?",(job["id"],))
        conn.executemany(
            "INSERT INTO segments(video_id,start_ms,end_ms,text,terms,vector,model,dimension) VALUES(?,?,?,?,?,?,?,?)",
            [(job["id"],span.start_ms,min(span.end_ms,duration_ms),span.text,terms(span.text),
              vector.astype("<f4").tobytes(),ai.settings.embedding_model,len(vector))
             for span,vector in zip(chunks,vectors,strict=True)],
        )
        from backend.hierarchy import build_parents
        build_parents(conn,job["id"])
        conn.execute("UPDATE videos SET status='completed',error=NULL,duration_ms=?,updated_at=? WHERE id=?",
                     (duration_ms,now,job["id"]))
        conn.execute("UPDATE courses SET revision=revision+1,updated_at=? WHERE id IN (SELECT course_id FROM course_videos WHERE video_id=?)",
                     (now,job["id"]))
        conn.execute(
            "INSERT OR IGNORE INTO notifications(user_id,course_id,title,body,kind,target_id,created_at) "
            "SELECT e.user_id,cv.course_id,'影片已完成處理',v.title,'video_ready',v.id,? "
            "FROM course_videos cv JOIN videos v ON v.id=cv.video_id JOIN enrollments e ON e.course_id=cv.course_id "
            "JOIN users u ON u.id=e.user_id JOIN courses c ON c.id=cv.course_id "
            "WHERE cv.video_id=? AND e.active=1 AND u.active=1 AND c.status='published'",
            (now,job["id"]),
        )
        return True


def fail_job(db, job, code):
    with db.transaction() as conn:
        return conn.execute(
            "UPDATE videos SET status='failed',error=?,updated_at=? WHERE id=? AND status='processing' AND attempt=?",
            (code,int(time.time()),job["id"],job["attempt"]),
        ).rowcount == 1
