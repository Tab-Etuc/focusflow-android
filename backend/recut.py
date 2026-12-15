"""Produce a portrait short from complete, frozen source segments and original audio."""
import json
import subprocess
from pathlib import Path

from PIL import Image,ImageDraw

from backend.short_render import RenderError,font,lines
from backend.videos import storage_path


def select_clips(conn,settings,job):
    version=conn.execute("SELECT content,evidence FROM short_versions WHERE script_id=? AND version=?",(job["script_id"],job["script_version"])).fetchone()
    if not version:
        raise RenderError("script_not_found")
    script=json.loads(version["content"])
    evidence={item["id"]:item for item in json.loads(version["evidence"])}
    ids=list(dict.fromkeys(i for scene in script["scenes"] for i in scene["cited_ids"]))
    if not ids or any(i not in evidence for i in ids):
        raise RenderError("no_script_evidence")
    marks=",".join("?" for _ in ids)
    rows=conn.execute(f"""SELECT s.id,s.video_id,s.start_ms,s.end_ms,s.text,v.storage_id,v.duration_ms,v.title
        FROM segments s JOIN videos v ON v.id=s.video_id JOIN course_videos cv ON cv.video_id=v.id
        WHERE cv.course_id=? AND v.status='completed' AND v.source_kind='local' AND s.id IN ({marks})""",
        (job["course_id"],*ids)).fetchall()
    available={r["id"]:dict(r) for r in rows}
    clips=[]
    total=0
    last={}
    for i in ids:
        frozen=evidence[i]
        row=available.get(i)
        if not row or any(row[k]!=frozen[k] for k in ("video_id","start_ms","end_ms","text")):
            continue
        length=row["end_ms"]-row["start_ms"]
        if length<1500 or length>65000 or total+length>65000 or row["end_ms"]>row["duration_ms"]:
            continue
        if any(row["start_ms"]<end and row["end_ms"]>start for start,end in last.get(row["video_id"],[])):
            continue
        path=storage_path(settings.data_dir,row["storage_id"])
        if not path.is_file():
            continue
        last.setdefault(row["video_id"],[]).append((row["start_ms"],row["end_ms"]))
        clips.append({**row,"path":path})
        total+=length
        if total>=30000:
            break
    if not clips:
        raise RenderError("recut_local_evidence_missing")
    return script["title"],clips


def caption_image(clip,path):
    image=Image.new("RGBA",(720,1280),(0,0,0,0))
    draw=ImageDraw.Draw(image)
    draw.rounded_rectangle((30,36,690,126),radius=22,fill=(14,52,46,235))
    face=font(30)
    title=lines(clip["title"],face,620)[0]
    draw.text((52,50),title,font=face,fill="white")
    start=clip["start_ms"]//1000
    draw.text((52,90),f"原課程片段 · {start//60:02d}:{start%60:02d}",font=font(22),fill="#b9ebe1")
    text=clip["text"]
    # Keep verbatim text. Long passages are broken into separate subtitle images by time below.
    wrapped=lines(text,font(31),610)
    pages=[wrapped[i:i+5] for i in range(0,len(wrapped),5)] or [[]]
    result=[]
    for i,page in enumerate(pages):
        frame=image.copy()
        canvas=ImageDraw.Draw(frame)
        height=50+max(1,len(page))*43
        top=1215-height
        canvas.rounded_rectangle((32,top,688,1215),radius=20,fill=(8,28,26,225))
        for j,line in enumerate(page):
            canvas.text((54,top+21+j*43),line,font=font(31),fill="white")
        target=path.with_name(path.stem+f"-{i}.png")
        frame.save(target)
        result.append(target)
    return result


def render_recut(clips,output):
    import imageio_ffmpeg
    executable=imageio_ffmpeg.get_ffmpeg_exe()
    workdir=Path(output).parent
    paths=[]
    for index,clip in enumerate(clips):
        duration=(clip["end_ms"]-clip["start_ms"])/1000
        overlays=caption_image(clip,workdir/f"caption-{index}.png")
        # Caption pages occupy consecutive equal windows across the actual cited segment.
        # The original course audio is copied semantically unchanged (only re-encoded).
        args=[executable,"-nostdin","-v","error","-ss",str(clip["start_ms"]/1000),"-i",str(clip["path"])]
        for overlay in overlays:
            args.extend(["-loop","1","-i",str(overlay)])
        filters=["[0:v]scale=720:1280:force_original_aspect_ratio=decrease,pad=720:1280:(ow-iw)/2:(oh-ih)/2:color=0x10231f,setsar=1,fps=30[v0]"]
        for j in range(len(overlays)):
            low=j*duration/len(overlays)
            high=(j+1)*duration/len(overlays)
            filters.append(f"[v{j}][{j+1}:v]overlay=enable='gte(t,{low})*lt(t,{high})'[v{j+1}]")
        path=workdir/f"recut-{index}.mp4"
        args.extend(["-filter_complex_threads","1","-filter_complex",";".join(filters),"-map",f"[v{len(overlays)}]","-map","0:a:0",
                     "-t",str(duration),"-c:v","libx264","-pix_fmt","yuv420p","-preset","fast","-threads","2","-c:a","aac","-ar","48000","-ac","2","-movflags","+faststart","-y",str(path)])
        try:
            subprocess.run(args,check=True,timeout=180,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        except (OSError,subprocess.SubprocessError):
            raise RenderError("recut_media_failed") from None
        paths.append(path)
    manifest=workdir/"recut-concat.txt"
    manifest.write_text("".join(f"file {path.name}\n" for path in paths))
    try:
        subprocess.run([executable,"-nostdin","-v","error","-f","concat","-safe","1","-i",str(manifest),"-c","copy","-movflags","+faststart","-y",str(output)],
                       check=True,timeout=60,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    except (OSError,subprocess.SubprocessError):
        raise RenderError("recut_media_failed") from None
    if not output.is_file() or output.stat().st_size<1024:
        raise RenderError("recut_media_failed")
