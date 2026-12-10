import { useState } from "react";
import { Api, AdminUser, User, Role, label } from "./api";
import { Field, Feedback, Submit, useAction, formAction } from "./ui";

export function AdminUserEditor({
  api,
  item,
  actor,
  reload,
}: {
  api: Api;
  item: AdminUser;
  actor: User;
  reload: () => void;
}) {
  const [open, setOpen] = useState(false),
    [name, setName] = useState(item.name),
    [role, setRole] = useState(item.role);
  const action = useAction();
  return (
    <div className="data-row stack">
      <div className="row spread">
        <div>
          <strong>{item.name}</strong>
          <p>
            {item.email} · {label(item.role)} · {item.active ? "啟用" : "停用"}
          </p>
        </div>
        <div className="row wrap">
          <button className="secondary" onClick={() => setOpen((v) => !v)}>
            {open ? "收合" : "編輯"}
          </button>
          <button
            className="secondary"
            disabled={action.busy || item.id === actor.id}
            onClick={() =>
              void action.run(async () => {
                await api.json("/admin/users/" + item.id, "PATCH", {
                  active: !item.active,
                });
                reload();
              })
            }
          >
            {item.active ? "停用" : "啟用"}
          </button>
        </div>
      </div>
      {open && (
        <form
          className="stack"
          onSubmit={(e) =>
            formAction(
              e,
              () =>
                void action.run(async () => {
                  await api.json("/admin/users/" + item.id, "PATCH", {
                    name,
                    role,
                  });
                  reload();
                }, "帳號已儲存"),
            )
          }
        >
          <Field label="帳號姓名" value={name} onChange={setName} />
          <label className="field">
            <span>帳號角色</span>
            <select
              disabled={item.id === actor.id}
              value={role}
              onChange={(e) => setRole(e.target.value as Role)}
            >
              {(["student", "teacher", "admin"] as const).map((r) => (
                <option key={r} value={r}>
                  {label(r)}
                </option>
              ))}
            </select>
          </label>
          <Submit busy={action.busy}>儲存帳號</Submit>
        </form>
      )}
      <Feedback {...action} />
    </div>
  );
}
