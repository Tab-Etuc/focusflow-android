"""Bound course metadata and transcript context for interactive learning."""
from backend.courses import require_course
from backend.retrieval import BASE, _keyword_ranks, citation_map


def course_context(conn, user, course_id, topic):
    course = require_course(conn, user, course_id)
    if topic:
        ids = _keyword_ranks(conn, course_id, topic)[:12]
    else:
        ids = [row["id"] for row in conn.execute(
            "SELECT s.id " + BASE + " ORDER BY s.id LIMIT 12", (course_id,),
        )]
    citations = citation_map(conn, course_id, ids)
    return course, [citations[i] for i in ids if i in citations]


def generation_context(conn, user, course_id, topic):
    if course_id is None:
        return {}
    course, evidence = course_context(conn, user, course_id, topic)
    return {"course": course["name"], "description": course["description"], "evidence": evidence}
