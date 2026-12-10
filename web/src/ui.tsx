import {
  useEffect,
  useState,
  useCallback,
  useRef,
  type ReactNode,
  type FormEvent,
} from "react";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  LoaderCircle,
  RefreshCw,
} from "lucide-react";
import { Api, errorText, type Page } from "./api";

export function useLoad<T>(
  loader: (signal: AbortSignal) => Promise<T>,
  deps: unknown[],
) {
  const [revision, setRevision] = useState(0),
    [data, setData] = useState<T>(),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(true);
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError("");
    loader(controller.signal)
      .then((value) => {
        if (!controller.signal.aborted) setData(value);
      })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setError(errorText(err));
          setData(undefined);
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
    // The caller defines stable resource keys; inline loaders need not be memoized.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, revision]);
  const reload = useCallback(() => setRevision((v) => v + 1), []);
  return { data, error, loading, reload };
}
export function useAction() {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [notice, setNotice] = useState("");
  const running = useRef(false);
  async function run(action: () => Promise<void>, success = "") {
    if (running.current) return;
    running.current = true;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
      setNotice(success);
    } catch (err) {
      setError(errorText(err));
    } finally {
      running.current = false;
      setBusy(false);
    }
  }
  return { busy, error, notice, run };
}
export function Feedback({
  error,
  notice,
  busy,
}: {
  error?: string;
  notice?: string;
  busy?: boolean;
}) {
  return (
    <>
      {busy && (
        <div className="feedback muted" role="status">
          <LoaderCircle className="spin" size={17} /> 正在處理
        </div>
      )}
      {error && (
        <div className="feedback danger" role="alert">
          <AlertCircle size={18} />
          {error}
        </div>
      )}
      {notice && (
        <div className="feedback success" role="status">
          {notice}
        </div>
      )}
    </>
  );
}
export function Card({
  children,
  title,
  side,
  className = "",
}: {
  children: ReactNode;
  title?: string;
  side?: ReactNode;
  className?: string;
}) {
  return (
    <section className={"card " + className}>
      {title && (
        <header className="card-header">
          <h2>{title}</h2>
          {side}
        </header>
      )}
      {children}
    </section>
  );
}
export function Title({
  title,
  subtitle,
  back,
}: {
  title: string;
  subtitle?: string;
  back?: () => void;
}) {
  return (
    <div className="title">
      {back && (
        <button className="link" onClick={back}>
          <ArrowLeft size={18} /> 返回
        </button>
      )}
      <h1>{title}</h1>
      {subtitle && <p>{subtitle}</p>}
    </div>
  );
}
export function Empty({ children = "目前沒有資料" }: { children?: ReactNode }) {
  return <div className="empty">{children}</div>;
}
export function Submit({
  children,
  busy = false,
  disabled = false,
}: {
  children: ReactNode;
  busy?: boolean;
  disabled?: boolean;
}) {
  return (
    <button className="primary" type="submit" disabled={busy || disabled}>
      {busy && <LoaderCircle className="spin" size={16} />} {children}
    </button>
  );
}
export function Field({
  label,
  value,
  onChange,
  type = "text",
  required = true,
  placeholder,
  maxLength,
}: {
  label: string;
  value: string;
  onChange: (s: string) => void;
  type?: string;
  required?: boolean;
  placeholder?: string;
  maxLength?: number;
}) {
  return (
    <label className="field">
      <span>{label}</span>
      <input
        type={type}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        required={required}
        placeholder={placeholder}
        maxLength={maxLength}
      />
    </label>
  );
}
export function formAction(event: FormEvent, action: () => void) {
  event.preventDefault();
  action();
}
export function Pager<T>({
  api,
  path,
  render,
  parameter = "after",
  empty,
}: {
  api: Api;
  path: string;
  render: (items: T[]) => ReactNode;
  parameter?: string;
  empty?: string;
}) {
  const [cursor, setCursor] = useState<string | number | undefined>();
  const [previous, setPrevious] = useState<(string | number | undefined)[]>([]);
  const result = useLoad<Page<T>>(
    (signal) => api.list<T>(path, cursor, parameter, signal),
    [api, path, cursor, parameter],
  );
  useEffect(() => {
    setCursor(undefined);
    setPrevious([]);
  }, [path]);
  return (
    <>
      <Feedback error={result.error} busy={result.loading} />
      {result.data &&
        (!result.data.items.length ? (
          <Empty>{empty || "目前沒有資料"}</Empty>
        ) : (
          render(result.data.items)
        ))}
      <div className="row spread">
        <button className="link" onClick={result.reload}>
          <RefreshCw size={15} /> 更新
        </button>
        <div className="row">
          {previous.length > 0 && (
            <button
              className="secondary"
              disabled={result.loading}
              onClick={() => {
                setCursor(previous.at(-1));
                setPrevious((p) => p.slice(0, -1));
              }}
            >
              上一頁
            </button>
          )}
          {result.data?.next_cursor != null && (
            <button
              className="secondary"
              disabled={result.loading}
              onClick={() => {
                setPrevious((p) => [...p, cursor]);
                setCursor(result.data?.next_cursor ?? undefined);
              }}
            >
              下一頁 <ArrowRight size={15} />
            </button>
          )}
        </div>
      </div>
    </>
  );
}
