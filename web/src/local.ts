import { bridge as vault } from "./device";
import { sha256 } from "@noble/hashes/sha256";
import { bytesToHex } from "@noble/hashes/utils";
import { Api, ApiError, isNative, type Session } from "./api";

const encoder = new TextEncoder(),
  decoder = new TextDecoder();
const CHUNK = 1024 * 1024,
  LIMIT = 512 * CHUNK;
type Enc = { iv: Uint8Array<ArrayBuffer>; data: ArrayBuffer };
type LocalSession = { base: string; session: Session };
type Lease = {
  owner_id: number;
  course_id: number;
  video_id: number;
  course_name: string;
  title: string;
  revision: number;
  policy_version: number;
  attempt: number;
  duration_ms: number;
  size: number;
  digest: string;
  issued_at: number;
  expires_at: number;
  transcript: { id: number; start_ms: number; end_ms: number; text: string }[];
};
export type OfflineLesson = Lease & {
  id: string;
  scope: string;
  saved: number;
  elapsed?: number;
  boot?: number;
};
let connection: Promise<IDBDatabase> | undefined;
let keyPromise: Promise<CryptoKey> | undefined;
function database() {
  if (!connection)
    connection = new Promise((resolve, reject) => {
      const request = indexedDB.open("focusflow-local", 1);
      request.onupgradeneeded = () => request.result.createObjectStore("kv");
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
  return connection;
}
async function transaction<T>(
  mode: IDBTransactionMode,
  operation: (store: IDBObjectStore) => IDBRequest<T>,
): Promise<T> {
  const db = await database();
  return new Promise((resolve, reject) => {
    const tx = db.transaction("kv", mode),
      req = operation(tx.objectStore("kv"));
    tx.oncomplete = () => resolve(req.result);
    tx.onerror = () => reject(tx.error);
    tx.onabort = () => reject(tx.error || new Error("本機儲存已中斷"));
  });
}
const get = <T>(key: string) =>
  transaction("readonly", (s) => s.get(key)) as Promise<T | undefined>;
const put = (key: string, value: unknown) =>
  transaction("readwrite", (s) => s.put(value, key));
const prefixRange = (prefix: string) =>
  IDBKeyRange.bound(prefix, prefix + "\uffff");
const keys = (prefix: string) =>
  transaction("readonly", (s) => s.getAllKeys(prefixRange(prefix))) as Promise<
    string[]
  >;
const purge = (prefix: string) =>
  transaction("readwrite", (s) => s.delete(prefixRange(prefix)));
async function localKey() {
  if (!keyPromise)
    keyPromise = (async () => {
      if (!crypto.subtle) throw new Error("本機加密儲存需要 HTTPS");
      if (isNative) {
        const existing = await get<string>("native-wrapped-key");
        const purpose = "focusflow-local-key";
        if (existing) {
          const result = await vault.unseal({ purpose, value: existing });
          return crypto.subtle.importKey(
            "raw",
            Uint8Array.from(atob(result.value), (c) => c.charCodeAt(0)),
            "AES-GCM",
            false,
            ["encrypt", "decrypt"],
          );
        }
        const raw = crypto.getRandomValues(new Uint8Array(32));
        const sealed = await vault.seal({
          purpose,
          value: btoa(String.fromCharCode(...raw)),
        });
        await put("native-wrapped-key", sealed.value);
        const key = await crypto.subtle.importKey(
          "raw",
          raw,
          "AES-GCM",
          false,
          ["encrypt", "decrypt"],
        );
        raw.fill(0);
        return key;
      }
      const existing = await get<CryptoKey>("web-key");
      if (existing) return existing;
      const key = await crypto.subtle.generateKey(
        { name: "AES-GCM", length: 256 },
        false,
        ["encrypt", "decrypt"],
      );
      // A concurrent tab may have already initialized the same key.
      try {
        await transaction("readwrite", (s) => s.add(key, "web-key"));
        return key;
      } catch {
        return (await get<CryptoKey>("web-key")) || key;
      }
    })().catch((e) => {
      keyPromise = undefined;
      throw e;
    });
  return keyPromise;
}
async function encrypt(purpose: string, data: BufferSource): Promise<Enc> {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  return {
    iv,
    data: await crypto.subtle.encrypt(
      { name: "AES-GCM", iv, additionalData: encoder.encode(purpose) },
      await localKey(),
      data,
    ),
  };
}
async function decrypt(purpose: string, value: Enc) {
  return crypto.subtle.decrypt(
    { name: "AES-GCM", iv: value.iv, additionalData: encoder.encode(purpose) },
    await localKey(),
    value.data,
  );
}
async function saveJSON(key: string, value: unknown) {
  await put(key, await encrypt(key, encoder.encode(JSON.stringify(value))));
}
async function loadJSON<T>(key: string): Promise<T | undefined> {
  const value = await get<Enc>(key);
  if (!value) return undefined;
  return JSON.parse(decoder.decode(await decrypt(key, value))) as T;
}
const scopeOf = (base: string, session: Session) =>
  bytesToHex(
    sha256(
      encoder.encode(base + "|" + session.user.id + "|" + session.access_token),
    ),
  );
export async function saveSession(base: string, session: Session) {
  const scope = scopeOf(base, session),
    record = await encrypt(
      "session",
      encoder.encode(JSON.stringify({ base, session })),
    );
  const db = await database();
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction("kv", "readwrite"),
      store = tx.objectStore("kv");
    const previous = store.get("active");
    previous.onsuccess = () => {
      if (previous.result !== scope) store.delete(prefixRange("offline:"));
      store.put(record, "session");
      store.put(scope, "active");
    };
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
    tx.onabort = () => reject(tx.error);
  });
}
export async function restoreSession(): Promise<LocalSession | undefined> {
  try {
    const value = await loadJSON<LocalSession>("session");
    if (!value) return undefined;
    if (
      value.session.expires_at * 1000 <= Date.now() ||
      (await get<string>("active")) !== scopeOf(value.base, value.session)
    ) {
      await clearSession();
      return undefined;
    }
    return value;
  } catch {
    await clearSession();
    return undefined;
  }
}
export async function clearSession(base?: string, session?: Session) {
  const expected =
    base !== undefined && session ? scopeOf(base, session) : undefined;
  const db = await database();
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction("kv", "readwrite"),
      store = tx.objectStore("kv");
    const active = store.get("active");
    active.onsuccess = () => {
      if (expected !== undefined && active.result !== expected) return;
      store.delete("active");
      store.delete("session");
      store.delete(prefixRange("offline:"));
    };
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
    tx.onabort = () => reject(tx.error);
  });
}
export const sessionStillActive = async (base: string, session: Session) =>
  (await get<string>("active")) === scopeOf(base, session);
const noteKey = (base: string, owner: number) =>
  "note:" + bytesToHex(sha256(encoder.encode(base + "|" + owner)));
export async function loadNote(base: string, owner: number) {
  return (await loadJSON<string>(noteKey(base, owner))) || "";
}
export async function saveNote(base: string, owner: number, text: string) {
  if (text.length > 20000) throw new Error("筆記最多 20000 字");
  await saveJSON(noteKey(base, owner), text);
}
const lessonPrefix = (scope: string, id: string) =>
  "offline:" + scope + ":" + id + ":";
const lessonPath = (item: Pick<Lease, "course_id" | "video_id">) =>
  "/courses/" + item.course_id + "/videos/" + item.video_id;
async function valid(item: OfflineLesson, scope: string) {
  const now = Date.now();
  if (
    scope !== item.scope ||
    (await get<string>("active")) !== scope ||
    now < item.saved ||
    now >= item.expires_at * 1000 ||
    item.expires_at - item.issued_at > 3600
  )
    return false;
  if (isNative) {
    const clock = await vault.clock();
    if (
      clock.boot < 0 ||
      clock.boot !== item.boot ||
      item.elapsed === undefined ||
      clock.elapsed < item.elapsed ||
      clock.elapsed - item.elapsed >= (item.expires_at - item.issued_at) * 1000
    )
      return false;
  }
  return true;
}
function sameMaterial(a: Lease, b: Lease) {
  return (
    [
      "owner_id",
      "course_id",
      "video_id",
      "revision",
      "policy_version",
      "attempt",
      "size",
      "digest",
    ] as const
  ).every((k) => a[k] === b[k]);
}
export async function deleteOffline(item: OfflineLesson) {
  await purge(lessonPrefix(item.scope, item.id));
}
export async function listOffline(base: string, session: Session) {
  const scope = scopeOf(base, session),
    prefix = "offline:" + scope + ":";
  const result: OfflineLesson[] = [];
  for (const key of (await keys(prefix)).filter((k) => k.endsWith(":meta"))) {
    try {
      const item = await loadJSON<OfflineLesson>(key);
      if (item && (await valid(item, scope))) result.push(item);
      else await purge(key.slice(0, -4));
    } catch {
      await purge(key.slice(0, -4));
    }
  }
  return result.sort((a, b) => a.title.localeCompare(b.title));
}
let downloading = false;
export async function downloadOffline(
  api: Api,
  session: Session,
  course: number,
  video: number,
  onProgress: (n: number) => void,
  signal?: AbortSignal,
) {
  if (downloading) throw new Error("請先完成目前下載");
  downloading = true;
  const scope = scopeOf(api.base, session),
    id = crypto.randomUUID(),
    prefix = lessonPrefix(scope, id);
  try {
    const path = lessonPath({ course_id: course, video_id: video });
    const started = Date.now(),
      clock = isNative ? await vault.clock() : undefined;
    const lease = await api.json<Lease>(
      path + "/offline-lease?include_transcript=true",
      "GET",
      undefined,
      signal,
    );
    if (
      lease.owner_id !== session.user.id ||
      lease.course_id !== course ||
      lease.video_id !== video ||
      !Number.isSafeInteger(lease.size) ||
      lease.size < 1 ||
      lease.size > 500 * CHUNK ||
      !/^[a-f0-9]{64}$/.test(lease.digest) ||
      !Array.isArray(lease.transcript) ||
      lease.expires_at <= lease.issued_at ||
      lease.expires_at - lease.issued_at > 3600
    )
      throw new Error("離線教材授權無效");
    const item: OfflineLesson = {
      ...lease,
      id,
      scope,
      saved: started,
      boot: clock?.boot,
      elapsed: clock?.elapsed,
    };
    if (!(await valid(item, scope))) throw new Error("離線授權已失效");
    const existing = await listOffline(api.base, session),
      replaced = existing.filter(
        (x) => x.course_id === course && x.video_id === video,
      );
    if (
      existing
        .filter((x) => !replaced.includes(x))
        .reduce((n, x) => n + x.size, lease.size) > LIMIT ||
      existing.length - replaced.length >= 8
    )
      throw new Error("離線空間已滿，請刪除舊教材");
    const estimate = await navigator.storage?.estimate?.();
    if (
      estimate?.quota &&
      estimate.quota - (estimate.usage || 0) < lease.size + 32 * CHUNK
    )
      throw new Error("裝置空間不足");
    const digest = sha256.create();
    for (
      let offset = 0, index = 0;
      offset < lease.size;
      offset += CHUNK, index++
    ) {
      signal?.throwIfAborted();
      if (!(await valid(item, scope))) throw new Error("離線授權已失效");
      const end = Math.min(lease.size, offset + CHUNK) - 1;
      const bytes = await api.range(path + "/media", offset, end, signal);
      digest.update(new Uint8Array(bytes));
      const key = prefix + "chunk:" + index;
      await put(key, await encrypt(key, bytes));
      onProgress(Math.round(((end + 1) / lease.size) * 100));
    }
    if (bytesToHex(digest.digest()) !== lease.digest)
      throw new Error("教材完整性驗證失敗");
    const current = await api.json<Lease>(
      path + "/offline-lease",
      "GET",
      undefined,
      signal,
    );
    if (!sameMaterial(lease, current) || !(await valid(item, scope)))
      throw new Error("課程或授權已異動");
    await saveJSON(prefix + "meta", item);
    for (const old of replaced) await deleteOffline(old);
    return item;
  } catch (error) {
    await purge(prefix);
    throw error;
  } finally {
    downloading = false;
  }
}
export async function checkOffline(
  api: Api,
  session: Session,
  item: OfflineLesson,
) {
  const scope = scopeOf(api.base, session);
  if (!(await valid(item, scope))) {
    await deleteOffline(item);
    throw new Error("離線授權已到期");
  }
  try {
    const current = await api.json<Lease>(lessonPath(item) + "/offline-lease");
    if (!sameMaterial(item, current) || current.expires_at < item.expires_at) {
      await deleteOffline(item);
      throw new Error("教材或授權已異動");
    }
  } catch (error) {
    if (
      error instanceof ApiError &&
      [401, 403, 404, 409].includes(error.status)
    )
      await deleteOffline(item);
    // A genuine network failure permits the still-valid offline lease.
    if (!(error instanceof TypeError)) throw error;
  }
  if (!(await valid(item, scope))) throw new Error("離線授權已失效");
}
export async function offlineMedia(
  api: Api,
  session: Session,
  item: OfflineLesson,
  signal: AbortSignal,
) {
  await checkOffline(api, session, item);
  const prefix = lessonPrefix(item.scope, item.id),
    parts: Blob[] = [];
  for (
    let offset = 0, index = 0;
    offset < item.size;
    offset += CHUNK, index++
  ) {
    signal.throwIfAborted();
    if (!(await valid(item, scopeOf(api.base, session))))
      throw new Error("離線授權已失效");
    const key = prefix + "chunk:" + index,
      value = await get<Enc>(key);
    if (!value) throw new Error("離線教材不完整");
    const bytes = await decrypt(key, value);
    if (bytes.byteLength !== Math.min(CHUNK, item.size - offset))
      throw new Error("離線教材驗證失敗");
    parts.push(new Blob([bytes]));
  }
  return URL.createObjectURL(new Blob(parts, { type: "video/mp4" }));
}
export const offlineValid = (
  base: string,
  session: Session,
  item: OfflineLesson,
) => valid(item, scopeOf(base, session));
