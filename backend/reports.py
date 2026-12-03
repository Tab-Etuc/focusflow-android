import time
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel, Field

from backend.courses import record
from backend.images import validated_image
from backend.session import get_user, require_role

router=APIRouter(tags=["reports"])
Severity=Literal["low","medium","high","critical"]
Status=Literal["open","processing","resolved","closed"]


class Review(BaseModel):
    status: Status
    note: str=Field(default="",max_length=2000)


def allowed_report(conn,user,identifier):
    row=conn.execute("SELECT * FROM reports WHERE id=?",(identifier,)).fetchone()
    if not row or (user["role"]!="admin" and row["user_id"]!=user["id"]):
        raise HTTPException(404,{"code":"report_not_found"})
    return row


@router.post("/reports",status_code=201)
def create_report(request: Request,category: str=Form(min_length=1,max_length=80),severity: Severity=Form(),
                  description: str=Form(min_length=1,max_length=5000),files: list[UploadFile]=File(default=[]),
                  user=Depends(require_role("student","teacher"))):
    if not category.strip() or not description.strip() or len(files)>3:
        raise HTTPException(422,{"code":"invalid_report"})
    images=[validated_image(file,10*1024**2) for file in files]
    now=int(time.time())
    with request.app.state.db.transaction() as conn:
        identifier=conn.execute("INSERT INTO reports(user_id,category,severity,description,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                                (user["id"],category.strip(),severity,description.strip(),now,now)).lastrowid
        conn.executemany("INSERT INTO report_images(report_id,content) VALUES(?,?)",[(identifier,image) for image in images])
        record(conn,user,f"report_created:{identifier}")
    return {"id":identifier,"status":"open"}


@router.get("/reports")
def list_reports(request: Request,user=Depends(get_user),before: int|None=Query(None,gt=0),limit: int=Query(30,ge=1,le=100),
                 status: Status|None=None,severity: Severity|None=None,category: str|None=Query(None,max_length=80)):
    where=["1=1"]
    args=[]
    if user["role"]!="admin":
        where.append("r.user_id=?")
        args.append(user["id"])
    for field,value in (("status",status),("severity",severity),("category",category)):
        if value is not None:
            where.append("r."+field+"=?")
            args.append(value)
    if before:
        where.append("r.id<?")
        args.append(before)
    with request.app.state.db.snapshot() as conn:
        rows=conn.execute("SELECT r.*,u.name AS reporter,(SELECT count(*) FROM report_images i WHERE i.report_id=r.id) AS images "
                          "FROM reports r JOIN users u ON u.id=r.user_id WHERE "+" AND ".join(where)+" ORDER BY r.id DESC LIMIT ?",
                          (*args,limit+1)).fetchall()
    return {"items":[dict(row) for row in rows[:limit]],"next_cursor":rows[limit-1]["id"] if len(rows)>limit else None}


@router.get("/reports/{identifier}")
def detail(identifier: int,request: Request,user=Depends(get_user)):
    with request.app.state.db.snapshot() as conn:
        row=allowed_report(conn,user,identifier)
        ids=[image["id"] for image in conn.execute("SELECT id FROM report_images WHERE report_id=? ORDER BY id",(identifier,))]
    return {**dict(row),"images":ids}


@router.get("/reports/{identifier}/images/{image_id}")
def image(identifier: int,image_id: int,request: Request,user=Depends(get_user)):
    with request.app.state.db.snapshot() as conn:
        allowed_report(conn,user,identifier)
        row=conn.execute("SELECT content FROM report_images WHERE id=? AND report_id=?",(image_id,identifier)).fetchone()
        if not row:
            raise HTTPException(404,{"code":"image_not_found"})
    return Response(row["content"],media_type="image/webp",headers={"Cache-Control":"private, no-store"})


@router.patch("/reports/{identifier}")
def review(identifier: int,body: Review,request: Request,user=Depends(require_role("admin"))):
    with request.app.state.db.transaction() as conn:
        allowed_report(conn,user,identifier)
        conn.execute("UPDATE reports SET status=?,note=?,updated_at=? WHERE id=?",
                     (body.status,body.note.strip(),int(time.time()),identifier))
        record(conn,user,f"report_reviewed:{identifier}")
        return dict(allowed_report(conn,user,identifier))
