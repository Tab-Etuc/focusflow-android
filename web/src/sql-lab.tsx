import { useMemo, useState } from "react";
import { ArrowDown, ArrowLeftRight, Check, Database, Filter, GitMerge, Layers3, RotateCcw, Table2 } from "lucide-react";
import "./sql-lab.css";

type Mode = "join" | "filter" | "aggregate";
type Join = "INNER" | "LEFT" | "RIGHT" | "FULL" | "CROSS";
type Placement = "ON" | "WHERE";
type Student = { id: number; name: string };
type Enrollment = { id: number; student: number; course: string };
type Pair = { student: Student | null; enrollment: Enrollment | null };
type Selection = { table: "students" | "enrollments"; id: number };

function matchesSelection(pair: Pair, selection: Selection | null) {
  if (!selection) return false;
  return selection.table === "students" ? pair.student?.id === selection.id : pair.enrollment?.id === selection.id;
}
function isSelected(selection: Selection | null, table: Selection["table"], id: number) {
  return selection?.table === table && selection.id === id;
}
const students: Student[] = [{ id: 1, name: "小宇" }, { id: 2, name: "小林" }, { id: 3, name: "小安" }];
const base: Enrollment[] = [{ id: 101, student: 1, course: "SQL 基礎" }, { id: 102, student: 2, course: "SQL 進階" }];
const optional: Enrollment[] = [{ id: 103, student: 3, course: "SQL 基礎" }, { id: 104, student: 1, course: "SQL 進階" }, { id: 105, student: 4, course: "SQL 基礎" }];
const joins: Join[] = ["INNER", "LEFT", "RIGHT", "FULL", "CROSS"];

export function joinRows(left: Student[], right: Enrollment[], kind: Join, placement?: Placement): Pair[] {
  const pairs: Pair[] = [];
  const matched = new Set<number>();
  for (const student of left) {
    const matches = right.filter(e => (kind === "CROSS" || e.student === student.id) && (placement !== "ON" || e.course === "SQL 基礎"));
    if (matches.length) {
      for (const enrollment of matches) {
        pairs.push({ student, enrollment });
        matched.add(enrollment.id);
      }
    } else if (kind === "LEFT" || kind === "FULL") pairs.push({ student, enrollment: null });
  }
  if (kind === "RIGHT" || kind === "FULL") {
    for (const enrollment of right) if (!matched.has(enrollment.id)) pairs.push({ student: null, enrollment });
  }
  return placement === "WHERE" ? pairs.filter(p => p.enrollment?.course === "SQL 基礎") : pairs;
}

const experiments = [
  { id: "join" as const, label: "JOIN 關聯", description: "五種 JOIN 實際比較", Icon: GitMerge },
  { id: "filter" as const, label: "ON vs WHERE", description: "外部連接的篩選陷阱", Icon: Filter },
  { id: "aggregate" as const, label: "GROUP BY", description: "COUNT 與 NULL 的差異", Icon: Layers3 },
];

function SqlResult({ rows, aggregate, countAll, selected, onSelect }: { rows: Pair[]; aggregate: boolean; countAll: boolean; selected: Selection | null; onSelect: (table: Selection["table"], id: number) => void }) {
  const counts = aggregate ? students.map(s => ({
    student: s,
    count: rows.filter(p => p.student?.id === s.id && (countAll || p.enrollment !== null)).length,
  })) : [];
  const activeStudents = new Set(rows.filter(p => matchesSelection(p, selected)).map(p => p.student?.id));
  return <section className="sql-result" aria-label="查詢結果" aria-live="polite">
    <div className="sql-panel-head"><span><Table2 size={18}/> 查詢結果</span><strong>{aggregate ? counts.length : rows.length} 筆</strong></div>
    <table><thead><tr><th>student_id</th><th>name</th><th>{aggregate ? "count" : "course"}</th></tr></thead>
      <tbody>{aggregate ? counts.map(({ student, count }) => <tr key={student.id} className={activeStudents.has(student.id) ? "sql-highlight" : ""}><td><button className="sql-row-key" onClick={() => onSelect("students", student.id)}>{student.id}</button></td><td>{student.name}</td><td>{count}</td></tr>) : rows.map((p, i) => <tr key={i} className={(p.student === null || p.enrollment === null ? "sql-unmatched " : "") + (matchesSelection(p, selected) ? "sql-highlight" : "")}>
        <td>{p.student ? <button className="sql-row-key" onClick={() => onSelect("students", p.student!.id)}>{p.student.id}</button> : <em>NULL</em>}</td><td>{p.student?.name ?? <em>NULL</em>}</td><td>{p.enrollment?.course ?? <em>NULL</em>}</td>
      </tr>)}</tbody></table>
    {!aggregate && !rows.length && <p className="sql-empty">沒有符合條件的資料列。</p>}
  </section>;
}

export function SqlLab({ embedded = false }: { embedded?: boolean }) {
  const [mode, setMode] = useState<Mode>("join");
  const [kind, setKind] = useState<Join>("LEFT");
  const [placement, setPlacement] = useState<Placement>("ON");
  const [countAll, setCountAll] = useState(false);
  const [extras, setExtras] = useState<number[]>([]);
  const [selected, setSelected] = useState<Selection | null>(null);
  const right = useMemo(() => [...base, ...optional.filter(e => extras.includes(e.id))], [extras]);
  const effective = mode === "join" ? kind : "LEFT";
  const rows = useMemo(() => joinRows(students, right, effective, mode === "filter" ? placement : undefined), [right, effective, mode, placement]);
  const query = [
    mode === "aggregate" ? `SELECT s.id, s.name, COUNT(${countAll ? "*" : "e.id"}) AS count` : "SELECT s.id, s.name, e.course",
    "FROM students AS s",
    `${effective === "FULL" ? "FULL OUTER" : effective} JOIN enrollments AS e`,
    ...(effective === "CROSS" ? [] : ["  ON s.id = e.student_id" + (mode === "filter" && placement === "ON" ? "\n  AND e.course = 'SQL 基礎'" : "")]),
    ...(mode === "filter" && placement === "WHERE" ? ["WHERE e.course = 'SQL 基礎'"] : []),
    ...(mode === "aggregate" ? ["GROUP BY s.id, s.name"] : []),
  ].join("\n") + ";";
  const explanation = mode === "aggregate" ? countAll ? "COUNT(*) 計算群組中的所有資料列，LEFT JOIN 補出的 NULL 列也算一筆。" : "COUNT(e.id) 只計算非 NULL 的選課 ID，因此沒有選課的學生會得到 0。" : mode === "filter" ? placement === "ON" ? "ON 先限制配對條件，LEFT JOIN 仍保留所有左表學生。" : "WHERE 在 JOIN 完成後篩選。沒有配對的 NULL 列及 SQL 進階選課都會被排除。" : {
    INNER: "只保留左右表有相同 student_id 的配對。",
    LEFT: "保留全部左表學生；沒有配對時右表欄位顯示 NULL。",
    RIGHT: "保留全部右表選課；沒有對應學生時左表欄位顯示 NULL。",
    FULL: "保留左右表全部資料，未配對的另一側填入 NULL。",
    CROSS: "每位學生與每筆選課資料兩兩配對，結果筆數為兩表筆數相乘。",
  }[kind];
  const selectedPairs = rows.filter(pair => matchesSelection(pair, selected));
  const activeStudents = new Set(selectedPairs.map(pair => pair.student?.id));
  const activeEnrollments = new Set(selectedPairs.map(pair => pair.enrollment?.id));
  function trace(table: Selection["table"], id: number) {
    setSelected(previous => isSelected(previous, table, id) ? null : { table, id });
  }
  function toggle(id: number) {
    setExtras(previous => previous.includes(id) ? previous.filter(x => x !== id) : [...previous, id]);
    if (isSelected(selected, "enrollments", id)) setSelected(null);
  }
  function reset() { setKind("LEFT"); setPlacement("ON"); setCountAll(false); setExtras([]); setSelected(null); }
  function choose(next: Mode) { setMode(next); setSelected(null); }
  return <section className={"sql-studio" + (embedded ? " sql-embedded" : "")}>
    {!embedded && <header className="sql-hero"><div><span className="sql-eyebrow"><Database size={15}/> SQL / INTERACTIVE LAB</span><h1>SQL 實驗室</h1><p>按下查詢條件，修改資料，親眼看見 SQL 如何運作。</p></div><div className="sql-hero-mark" aria-hidden="true"><Database size={48}/><span>SELECT</span></div></header>}
    <div className="sql-experiments" aria-label="SQL 實驗主題">
      {experiments.map(({id, label, description, Icon}) => <button key={id} type="button" aria-pressed={mode === id} onClick={() => choose(id)}><Icon size={21}/><span><b>{label}</b><small>{description}</small></span></button>)}
    </div>
    <div className="sql-control-panel">
      <div className="sql-input">
      <div className="sql-section-label"><span><ArrowLeftRight size={18}/> 操作查詢</span><button type="button" className="sql-reset" onClick={reset}><RotateCcw size={15}/> 重置資料</button></div>
      <div className="sql-choices" aria-label="查詢條件">
        {mode === "join" ? joins.map(j => <button key={j} type="button" aria-pressed={kind === j} onClick={() => setKind(j)}>{j} JOIN</button>) : mode === "filter" ? (["ON","WHERE"] as const).map(p => <button key={p} type="button" aria-pressed={placement === p} onClick={() => setPlacement(p)}>條件放在 {p}</button>) : <><button type="button" aria-pressed={!countAll} onClick={() => setCountAll(false)}>COUNT(e.id)</button><button type="button" aria-pressed={countAll} onClick={() => setCountAll(true)}>COUNT(*)</button></>}
      </div>
      <div className="sql-section-label sql-data-label"><span><Database size={17}/> 改變右表資料</span><small>按鈕可重複開關</small></div>
      <div className="sql-data-actions">{optional.map((e,i) => <button key={e.id} type="button" aria-pressed={extras.includes(e.id)} onClick={() => toggle(e.id)}>{extras.includes(e.id) ? <Check size={15}/> : <span className="sql-plus">+</span>}{["小安選修 SQL 基礎", "小宇再選 SQL 進階", "新增無對應學生的選課"][i]}</button>)}</div>
      <div className="sql-tables">
        <section className="sql-source"><div className="sql-panel-head"><span><Database size={16}/> students</span><small>左表 · {students.length} 筆</small></div><table><thead><tr><th>id</th><th>name</th></tr></thead><tbody>{students.map(s => <tr key={s.id} className={isSelected(selected, "students", s.id) || activeStudents.has(s.id) ? "sql-highlight" : ""}><td><button className="sql-row-key" aria-label={`追蹤學生 ${s.name}`} aria-pressed={isSelected(selected, "students", s.id)} onClick={() => trace("students", s.id)}>{s.id}</button></td><td>{s.name}</td></tr>)}</tbody></table></section>
        <section className="sql-source"><div className="sql-panel-head"><span><Database size={16}/> enrollments</span><small>右表 · {right.length} 筆</small></div><table><thead><tr><th>id</th><th>student_id</th><th>course</th></tr></thead><tbody>{right.map(e => <tr key={e.id} className={isSelected(selected, "enrollments", e.id) || activeEnrollments.has(e.id) ? "sql-highlight" : ""}><td><button className="sql-row-key" aria-label={`追蹤選課 ${e.id}`} aria-pressed={isSelected(selected, "enrollments", e.id)} onClick={() => trace("enrollments", e.id)}>{e.id}</button></td><td>{e.student}</td><td>{e.course}</td></tr>)}</tbody></table></section>
      </div>
      <div className="sql-flow"><span/><ArrowDown size={20}/><b>{effective} JOIN</b><span/></div>
      </div>
      <div className="sql-output">
        <section className="sql-code"><div className="sql-panel-head"><span><span className="sql-code-dot"/> SQL 語句</span><small>即時更新</small></div><pre aria-label="SQL 語句">{query}</pre></section>
        <SqlResult rows={rows} aggregate={mode === "aggregate"} countAll={countAll} selected={selected} onSelect={trace}/>
      </div>
      <div className="sql-insight" role="status"><span>觀察重點</span><p>{explanation}</p><small>點擊資料列的 ID，可以追蹤對應資料。</small></div>
    </div>
  </section>;
}
