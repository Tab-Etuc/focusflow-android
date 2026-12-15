import { useEffect, useState } from "react";
import {
  BookOpen,
  Clapperboard,
  FileVideo,
  Users,
  Sparkles,
} from "lucide-react";
import {
  Api,
  Course,
  Video,
  Enrollment,
  Script,
  ScriptDetail,
  Asset,
  RenderJob,
  label,
} from "./api";
import {
  Card,
  Title,
  Empty,
  Feedback,
  Pager,
  Field,
  Submit,
  useLoad,
  useAction,
  formAction,
} from "./ui";
import { Media } from "./media";
import { CourseInsights } from "./feature_parity";
import { SceneEditor, FlowReview, GenerationQueue, RecutPanel } from "./short_studio";
import { CourseGrid } from "./student";
import {
  CourseOptions,
  RosterImport,
  ReissueInvite,
  BatchUpload,
  BatchHistory,
  AttachVideo,
  VideoOptions,
  ManualShort,
} from "./teacher_extra";

export function ManageCourses({
  api,
  choose,
}: {
  api: Api;
  choose: (c: Course) => void;
}) {
  const [name, setName] = useState(""),
    [description, setDescription] = useState(""),
    [revision, setRevision] = useState(0),
    [open, setOpen] = useState(false);
  const action = useAction();
  return (
    <>
      <Title title="課程管理" subtitle="建立課程、上傳教材，讓學生開始學習" />
      <div className="row">
        <button className="primary" onClick={() => setOpen((v) => !v)}>
          {open ? "取消" : "新增課程"}
        </button>
      </div>
      {open && (
        <Card title="新增課程">
          <form
            className="stack"
            onSubmit={(e) =>
              formAction(
                e,
                () =>
                  void action.run(async () => {
                    await api.json("/courses", "POST", {
                      name,
                      description,
                      status: "draft",
                    });
                    setName("");
                    setDescription("");
                    setOpen(false);
                    setRevision((v) => v + 1);
                  }, "課程已建立"),
              )
            }
          >
            <Field label="課程名稱" value={name} onChange={setName} />
            <Field
              label="課程說明"
              value={description}
              onChange={setDescription}
              required={false}
            />
            <Submit busy={action.busy}>儲存課程</Submit>
          </form>
        </Card>
      )}
      <Feedback {...action} />
      <CourseGrid key={revision} api={api} choose={choose} />
    </>
  );
}
function CourseSettings({
  api,
  course,
  onUpdate,
}: {
  api: Api;
  course: Course;
  onUpdate: (c: Course) => void;
}) {
  const [name, setName] = useState(course.name),
    [description, setDescription] = useState(course.description),
    [status, setStatus] = useState(course.status);
  const action = useAction();
  return (
    <Card title="課程設定">
      <form
        className="stack"
        onSubmit={(e) =>
          formAction(
            e,
            () =>
              void action.run(
                async () =>
                  onUpdate(
                    await api.json<Course>("/courses/" + course.id, "PUT", {
                      name,
                      description,
                      status,
                    }),
                  ),
                "課程已儲存",
              ),
          )
        }
      >
        <Field label="課程名稱" value={name} onChange={setName} />
        <Field
          label="課程說明"
          value={description}
          onChange={setDescription}
          required={false}
        />
        <label className="field">
          <span>發布狀態</span>
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            {["draft", "published", "archived"].map((s) => (
              <option key={s} value={s}>
                {label(s)}
              </option>
            ))}
          </select>
        </label>
        <Submit busy={action.busy}>儲存</Submit>
      </form>
      <Feedback {...action} />
    </Card>
  );
}
function Enrollments({ api, root }: { api: Api; root: string }) {
  const [email, setEmail] = useState(""),
    [refresh, setRefresh] = useState(0);
  const action = useAction();
  return (
    <>
      <Card title="指派學生">
        <form
          className="stack"
          onSubmit={(e) =>
            formAction(
              e,
              () =>
                void action.run(async () => {
                  await api.json(root + "/enrollments", "POST", { email });
                  setEmail("");
                  setRefresh((x) => x + 1);
                }, "已指派修課"),
            )
          }
        >
          <Field
            label="學生完整 Email"
            value={email}
            onChange={setEmail}
            type="email"
          />
          <Submit busy={action.busy}>指派修課</Submit>
        </form>
        <Feedback {...action} />
      </Card>
      <RosterImport
        api={api}
        root={root}
        reload={() => setRefresh((x) => x + 1)}
      />
      <Card title="修課名單">
        <Pager<Enrollment>
          key={refresh}
          api={api}
          path={root + "/enrollments"}
          render={(items) => (
            <div className="stack">
              {items.map((student) => (
                <div className="row spread data-row" key={student.id}>
                  <div>
                    <strong>{student.name}</strong>
                    <p>
                      {student.email} · {student.active ? "修課中" : "已撤銷"}
                    </p>
                  </div>
                  <button
                    className="secondary"
                    disabled={action.busy}
                    onClick={() =>
                      void action.run(async () => {
                        if (student.active)
                          await api.json(
                            root + "/enrollments/" + student.id,
                            "DELETE",
                          );
                        else
                          await api.json(root + "/enrollments", "POST", {
                            email: student.email,
                          });
                        setRefresh((x) => x + 1);
                      })
                    }
                  >
                    {student.active ? "撤銷修課" : "重新指派"}
                  </button>
                  {student.active && student.account_active === 0 && (
                    <ReissueInvite api={api} root={root} id={student.id} />
                  )}
                </div>
              ))}
            </div>
          )}
        />
      </Card>
    </>
  );
}
function Videos({ api, root }: { api: Api; root: string }) {
  const [title, setTitle] = useState(""),
    [file, setFile] = useState<File>(),
    [youtube, setYoutube] = useState(""),
    [consent, setConsent] = useState(false),
    [publishYoutube, setPublishYoutube] = useState(false),
    [youtubeDisclosed, setYoutubeDisclosed] = useState(false),
    [percent, setPercent] = useState(0),
    [refresh, setRefresh] = useState(0);
  const action = useAction();
  const [preview, setPreview] = useState<number>();
  return (
    <>
      <Card title="新增影片">
        <form
          className="stack"
          onSubmit={(e) =>
            formAction(
              e,
              () =>
                void action.run(async () => {
                  setPercent(0);
                  const source = file
                    ? { upload_id: await api.upload(root, file, setPercent) }
                    : { youtube_url: youtube };
                  const batch = await api.json<{ items: { error?: string }[] }>(
                    root + "/video-batches",
                    "POST",
                    { items: [{ title, ...source, authorized: true, publish_youtube: !!file && publishYoutube, youtube_ai_disclosed: !!file && publishYoutube && youtubeDisclosed }] },
                  );
                  if (batch.items[0]?.error)
                    throw new Error(batch.items[0].error);
                  setFile(undefined);
                  setYoutube("");
                  setPublishYoutube(false);
                  setYoutubeDisclosed(false);
                  setTitle("");
                  setRefresh((x) => x + 1);
                }, "影片已加入處理佇列"),
            )
          }
        >
          <Field label="影片標題" value={title} onChange={setTitle} />
          <label className="field">
            <span>上傳影片</span>
            <input
              type="file"
              accept="video/*"
              onChange={(e) => setFile(e.target.files?.[0])}
            />
          </label>
          <Field
            label="或 YouTube 網址"
            value={youtube}
            onChange={setYoutube}
            required={false}
            type="url"
          />
          <label className="check">
            <input
              type="checkbox"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
            />
            已取得教材使用授權
          </label>
          {file && <>
            <label className="check"><input type="checkbox" checked={publishYoutube} onChange={(e) => setPublishYoutube(e.target.checked)} />處理完成後自動上傳至 YouTube（不公開，需設定授權）</label>
            {publishYoutube && <label className="check"><input type="checkbox" checked={youtubeDisclosed} onChange={(e) => setYoutubeDisclosed(e.target.checked)} />影片含 AI 生成內容</label>}
          </>}
          <Submit
            busy={action.busy}
            disabled={!consent || (!file && !youtube) || (!!file && !!youtube)}
          >
            建立影片
          </Submit>
          {action.busy && percent > 0 && <progress max={100} value={percent} />}
        </form>
        <Feedback {...action} />
      </Card>
      <BatchUpload
        api={api}
        root={root}
        reload={() => setRefresh((x) => x + 1)}
      />
      <BatchHistory api={api} root={root} revision={refresh} />
      <AttachVideo
        api={api}
        root={root}
        reload={() => setRefresh((x) => x + 1)}
      />
      <Card title="教材處理紀錄">
        <Pager<Video>
          key={refresh}
          api={api}
          path={root + "/videos"}
          render={(videos) => (
            <div className="stack">
              {videos.map((v) => (
                <div className="data-row" key={v.id}>
                  <div className="row spread">
                    <div>
                      <strong>{v.title}</strong>
                      <p>
                        {label(v.status)} {v.error || ""}
                      </p>
                    </div>
                    <div className="row">
                      {v.status === "failed" && (
                        <button
                          className="secondary"
                          disabled={action.busy}
                          onClick={() =>
                            void action.run(async () => {
                              await api.json(
                                root + "/videos/" + v.id + "/retry",
                                "POST",
                              );
                              setRefresh((x) => x + 1);
                            })
                          }
                        >
                          重試
                        </button>
                      )}
                      {v.status === "completed" && (
                        <button
                          className="secondary"
                          onClick={() =>
                            setPreview(preview === v.id ? undefined : v.id)
                          }
                        >
                          預覽
                        </button>
                      )}
                    </div>
                  </div>
                  <VideoOptions
                    api={api}
                    root={root}
                    video={v}
                    reload={() => setRefresh((x) => x + 1)}
                  />
                  {preview === v.id && (
                    <Media
                      api={api}
                      path={root + "/videos/" + v.id + "/media"}
                      youtube={v.playback_youtube_id || v.youtube_id}
                      fallbackLocal={v.source_kind==="local"}
                    />
                  )}
                </div>
              ))}
            </div>
          )}
        />
      </Card>
    </>
  );
}
function ScriptPanel({
  api,
  root,
  id,
  reload,
}: {
  api: Api;
  root: string;
  id: number;
  reload: () => void;
}) {
  const resource = useLoad(
    (signal) =>
      api.json<ScriptDetail>(
        root + "/short-scripts/" + id,
        "GET",
        undefined,
        signal,
      ),
    [api, root, id],
  );
  const [feedback, setFeedback] = useState(""),
    [consent, setConsent] = useState(false),
    [disclose, setDisclose] = useState(false);
  const action = useAction();
  const [mode, setMode] = useState<"narrative" | "retrieval">("narrative");
  const script = resource.data;
  const latest = script?.versions.find(
    (v) => v.version === script.current_version,
  );
  const review = (decision: "approve" | "revise" | "abandon") =>
    void action.run(async () => {
      if (!script) return;
      await api.json(root + "/short-scripts/" + id + "/review", "POST", {
        version: script.current_version,
        action: decision,
        feedback,
        mode,
      });
      resource.reload();
      reload();
      setFeedback("");
    }, "已更新腳本");
  return (
    <Card title={script?.topic || "腳本內容"}>
      <Feedback error={resource.error} busy={resource.loading} />
      <Feedback {...action} />
      {script && latest && (
        <>
          <span className="tag">{label(script.status)}</span>
          <h3>{latest.content.title}</h3>
          <p>{latest.content.hook}</p>
          <div className="stack">
            {latest.content.scenes.map((scene, i) => (
              <div className="scene" key={i}>
                <small>場景 {i + 1}</small>
                <strong>{scene.narration}</strong>
                <p>{scene.visual}</p>
                <small>引用：{scene.cited_ids.join("、")}</small>
                {script.status==="draft"&&<SceneEditor key={latest.version+":"+i} api={api} root={root} id={id} version={latest.version} index={i} scene={scene} reload={()=>{resource.reload();reload()}}/>}
              </div>
            ))}
          </div>
          <details>
            <summary>查看教材證據</summary>
            {latest.evidence.map((e, i) => (
              <p key={i}>
                {e.title} · {e.text}
              </p>
            ))}
          </details>
          <details>
            <summary>腳本版本紀錄</summary>
            {script.versions.map((v) => (
              <div className="scene" key={v.version}>
                <strong>
                  修訂 {v.version}：{v.content.title}
                </strong>
                <p>{v.content.hook}</p>
                {v.content.scenes.map((scene, i) => (
                  <p key={i}>{scene.narration}</p>
                ))}
              </div>
            ))}
          </details>
          {script.status === "draft" && (
            <>
              <FlowReview key={script.current_version} api={api} root={root} id={id} version={script.current_version}/>
              <label className="field">
                <span>修改意見</span>
                <textarea
                  value={feedback}
                  onChange={(e) => setFeedback(e.target.value)}
                />
              </label>
              <label className="field">
                <span>修改模式</span>
                <select
                  value={mode}
                  onChange={(e) =>
                    setMode(e.target.value as "narrative" | "retrieval")
                  }
                >
                  <option value="narrative">調整敘事</option>
                  <option value="retrieval">重新檢索教材</option>
                </select>
              </label>
              <div className="row wrap">
                <button
                  className="primary"
                  disabled={action.busy}
                  onClick={() => review("approve")}
                >
                  核准腳本
                </button>
                <button
                  className="secondary"
                  disabled={action.busy || !feedback.trim()}
                  onClick={() => review("revise")}
                >
                  要求修改
                </button>
                <button
                  className="secondary"
                  disabled={action.busy}
                  onClick={() => review("abandon")}
                >
                  放棄
                </button>
              </div>
            </>
          )}
          {script.status === "approved" && (
            <>
              <label className="check">
                <input
                  type="checkbox"
                  checked={disclose}
                  onChange={(e) => setDisclose(e.target.checked)}
                />
                已揭露 AI 輔助製作
              </label>
              <label className="check">
                <input
                  type="checkbox"
                  checked={consent}
                  onChange={(e) => setConsent(e.target.checked)}
                />
                同意將核准的腳本旁白送至語音服務
              </label>
              <button
                className="primary"
                disabled={action.busy || !consent || !disclose}
                onClick={() =>
                  void action.run(async () => {
                    await api.json(
                      root + "/short-scripts/" + id + "/render",
                      "POST",
                      {
                        version: script.current_version,
                        ai_disclosed: true,
                        consent: true,
                      },
                    );
                    reload();
                  }, "已加入影片生成佇列")
                }
              >
                <Sparkles size={19} /> AI 自動生成影片
              </button>
              <RecutPanel api={api} root={root} scriptId={script.id} version={script.current_version} reload={reload}/>
              <ManualShort
                api={api}
                root={root}
                script={script}
                reload={reload}
              />
            </>
          )}
        </>
      )}
    </Card>
  );
}
function AssetPanel({
  api,
  root,
  asset,
  reload,
}: {
  api: Api;
  root: string;
  asset: Asset;
  reload: () => void;
}) {
  const [preview, setPreview] = useState(false),
    [reason, setReason] = useState("");
  const action = useAction();
  const path = root + "/short-assets/" + asset.id;
  return (
    <div className="data-row stack" data-testid={"asset-" + asset.id}>
      <div className="row spread">
        <div>
          <strong>{asset.title}</strong>
          <p>
            {label(asset.status)} {asset.error || asset.reason || ""}
          </p>
        </div>
        {["uploaded", "published"].includes(asset.status) && (
          <button className="secondary" onClick={() => setPreview((v) => !v)}>
            {preview ? "關閉" : "預覽影片"}
          </button>
        )}
      </div>
      {preview && (
        <Media
          api={api}
          path={path + "/media"}
          youtube={asset.youtube_id}
          vertical
        />
      )}
      {asset.status === "queued" && (
        <button
          className="primary"
          disabled={action.busy}
          onClick={() =>
            void action.run(async () => {
              await api.json(path + "/prepare-local", "POST");
              reload();
            })
          }
        >
          伺服器播放並送審
        </button>
      )}
      {["queued", "upload_failed"].includes(asset.status) && (
        <button
          className="secondary"
          disabled={action.busy}
          onClick={() =>
            void action.run(async () => {
              const result=await api.json<Asset>(path + "/upload", "POST");
              reload();
              if(result.status!=="uploaded")throw new Error(result.error||"YouTube 上傳未完成");
            }, "影片已上傳")
          }
        >
          上傳至 YouTube（不公開）
        </button>
      )}
      {asset.status === "uploaded" && (
        <>
          <button
            className="primary"
            disabled={action.busy}
            onClick={() =>
              void action.run(async () => {
                await api.json(path + "/review", "POST", {
                  version: asset.review_version,
                  decision: "approve",
                });
                reload();
              }, "已發布")
            }
          >
            核准發布
          </button>
          <Field
            label="退回原因"
            value={reason}
            onChange={setReason}
            required={false}
          />
          <button
            className="secondary"
            disabled={action.busy || !reason.trim()}
            onClick={() =>
              void action.run(async () => {
                await api.json(path + "/review", "POST", {
                  version: asset.review_version,
                  decision: "reject",
                  reason,
                });
                reload();
              })
            }
          >
            退回
          </button>
        </>
      )}
      {(asset.status==="published"||asset.can_republish)&&<button className="secondary" disabled={action.busy} onClick={()=>{const unpublish=asset.status==="published";if(window.confirm(unpublish?"下架後學生將無法觀看此成品，確定下架？":"重新發布此短影音？"))void action.run(async()=>{await api.json(path+(unpublish?"/unpublish":"/republish"),"POST",{version:asset.review_version});setPreview(false);reload();},unpublish?"已下架":"已重新發布")}}>{asset.status==="published"?"下架短影音":"重新發布"}</button>}
      <Feedback {...action} />
    </div>
  );
}
function ShortsStudio({ api, root }: { api: Api; root: string }) {
  const [scriptId, setScriptId] = useState<number>(),
    [refresh, setRefresh] = useState(0);
  const action = useAction();
  const scripts = useLoad(
    (signal) =>
      api.json<{ items: Script[] }>(
        root + "/short-scripts",
        "GET",
        undefined,
        signal,
      ),
    [api, root, refresh],
  );
  const topics = useLoad(
    (signal) =>
      api.json<{ items: { topic: string; count: number }[] }>(
        root + "/short-topics",
        "GET",
        undefined,
        signal,
      ),
    [api, root, refresh],
  );
  const assets = useLoad(
    (signal) =>
      api.json<{ items: Asset[]; renders: RenderJob[] }>(
        root + "/short-assets",
        "GET",
        undefined,
        signal,
      ),
    [api, root, refresh],
  );
  const reload = () => setRefresh((r) => r + 1);
  const active = assets.data?.renders.some((r) =>
    ["pending", "rendering"].includes(r.status),
  );
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(assets.reload, 5000);
    return () => clearInterval(timer);
  }, [active, assets.reload]);
  return (
    <>
      <div className="two-col">
        <Card title="推薦主題">
          <Feedback error={topics.error} busy={topics.loading} />
          <Feedback {...action} />
          {!topics.data?.items.length && (
            <Empty>學生提問後會出現候選主題</Empty>
          )}
          {topics.data?.items.map((topic) => (
            <button
              className="list-button"
              key={topic.topic}
              disabled={action.busy}
              onClick={() =>
                void action.run(async () => {
                  const script = await api.json<Script>(
                    root + "/short-scripts",
                    "POST",
                    { topic: topic.topic },
                  );
                  setScriptId(script.id);
                  reload();
                })
              }
            >
              <span className="feature-icon">
                <Sparkles />
              </span>
              <div>
                <strong>{topic.topic}</strong>
                <p>{topic.count} 次提問</p>
              </div>
            </button>
          ))}
        </Card>
        <Card title="腳本紀錄">
          <Feedback error={scripts.error} busy={scripts.loading} />
          {scripts.data?.items.map((s) => (
            <button
              className="list-button"
              key={s.id}
              onClick={() => setScriptId(s.id)}
            >
              <strong>{s.topic}</strong>
              <span className="tag">{label(s.status)}</span>
            </button>
          ))}
        </Card>
      </div>
      <GenerationQueue api={api} root={root} topics={topics.data?.items||[]} open={setScriptId} reload={reload}/>
      {scriptId && (
        <ScriptPanel
          key={scriptId}
          api={api}
          root={root}
          id={scriptId}
          reload={reload}
        />
      )}
      <Card title="影片生成進度">
        <Feedback error={assets.error} busy={assets.loading} />
        {!assets.data?.renders.length && <Empty>目前沒有生成工作</Empty>}
        {assets.data?.renders.map((job) => (
          <div className="row spread data-row" key={job.id}>
            <div>
              <strong>{job.topic}</strong>
              <p>{job.render_mode==="recut"?"原片剪輯":"AI 配音短片"} · {job.error || ""}</p>
            </div>
            <span className="tag">{label(job.status)}</span>
          </div>
        ))}
        <button className="link" onClick={assets.reload}>
          更新進度
        </button>
      </Card>
      <Card title="短影音成品">
        {!assets.data?.items.length && <Empty>目前沒有成品</Empty>}
        {assets.data?.items.map((asset) => (
          <AssetPanel
            key={asset.id}
            api={api}
            root={root}
            asset={asset}
            reload={assets.reload}
          />
        ))}
      </Card>
    </>
  );
}
export function ManageCourse({
  api,
  course,
  onUpdate,
  back,
}: {
  api: Api;
  course: Course;
  onUpdate: (c: Course) => void;
  back: () => void;
}) {
  const [tab, setTab] = useState("settings"),
    root = "/courses/" + course.id;
  const tabs = [
    ["settings", "課程設定", BookOpen],
    ["videos", "影片管理", FileVideo],
    ["students", "修課名單", Users],
    ["shorts", "AI 短影音", Clapperboard],
    ["insights", "學習分析 / FAQ", Sparkles],
  ] as const;
  return (
    <>
      <Title title={course.name} subtitle="教師工作台" back={back} />
      <div className="tabs">
        {tabs.map(([id, name, Icon]) => (
          <button
            key={id}
            className={tab === id ? "selected" : ""}
            onClick={() => setTab(id)}
          >
            <Icon size={17} />
            {name}
          </button>
        ))}
      </div>
      {tab === "settings" ? (
        <>
          <CourseSettings api={api} course={course} onUpdate={onUpdate} />
          <CourseOptions api={api} course={course} back={back} />
        </>
      ) : tab === "videos" ? (
        <Videos api={api} root={root} />
      ) : tab === "students" ? (
        <Enrollments api={api} root={root} />
      ) : tab === "insights" ? (
        <CourseInsights api={api} root={root}/>
      ) : (
        <ShortsStudio api={api} root={root} />
      )}
    </>
  );
}
