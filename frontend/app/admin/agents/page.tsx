"use client";

import { FormEvent, useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

type Agent = {
  id: string;
  name: string;
  status: string;
  last_check_in: string | null;
  paused: boolean;
  revoked: boolean;
  allowed_user_ids: string[];
  allowed_boards: string[];
  serves: string;
  packets_claimed: number;
  packets_applied: number;
  packets_failed: number;
};

type UserRow = { id: string; email: string; full_name: string; auto_apply_enabled?: boolean };

const BOARDS = ["greenhouse", "lever", "ashby", "workday", "adzuna", "fixture"];

export default function AdminAgentsPage() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [users, setUsers] = useState<UserRow[]>([]);
  const [name, setName] = useState("");
  const [instructions, setInstructions] = useState("");
  const [note, setNote] = useState("");
  const [denied, setDenied] = useState(false);

  async function load() {
    const data = await api<{ agents: Agent[] }>("/api/admin/agents");
    setAgents(data.agents);
    const people = await api<{ users: UserRow[] }>("/api/admin/users");
    setUsers(people.users);
  }

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial fetch
    load().catch((err) => {
      setDenied(true);
      setNote(err instanceof Error ? err.message : "Agents are managed by an administrator");
    });
  }, []);

  async function create(e: FormEvent) {
    e.preventDefault();
    const created = await api<{ instructions: string }>("/api/admin/agents", {
      method: "POST",
      body: JSON.stringify({ name }),
    });
    setInstructions(created.instructions);
    setName("");
    setNote("Copy the instructions now. The token is shown only this once.");
    await load();
  }

  async function act(path: string) {
    const result = await api<{ instructions?: string }>(path, { method: "POST" });
    if (result.instructions) {
      setInstructions(result.instructions);
      setNote("Copy the new instructions now. The token is shown only this once.");
    }
    await load();
  }

  if (denied) {
    return (
      <Shell>
        <h1 className="font-display text-4xl">Agents</h1>
        <p className="mt-4">{note || "Admin role required"}</p>
      </Shell>
    );
  }

  return (
    <Shell>
      <p className="text-mute text-sm">Admin</p>
      <h1 className="font-display text-4xl mt-2 tracking-tight">Agents</h1>
      <p className="mt-3 text-sm text-mute">
        Name an agent, copy the instructions into that Grok Bot, and it can pick up packets for people who turned on auto-apply and accepted the terms. Job-site passwords are never stored here.
      </p>
      <form onSubmit={create} className="mt-6 flex flex-wrap gap-3">
        <label className="text-sm text-mute">
          Agent name
          <input value={name} onChange={(e) => setName(e.target.value)} className="mt-1 block px-3 py-2" placeholder="Grok Bot" required />
        </label>
        <button className="self-end rounded-full bg-ink text-bg px-4 py-2">Create agent</button>
      </form>
      {instructions && (
        <label className="mt-4 block text-sm text-mute">
          Copy and paste this into the Grok Bot
          <textarea className="mt-1 w-full px-3 py-2 h-40" readOnly value={instructions} />
        </label>
      )}
      {note && <p className="mt-3 text-sm">{note}</p>}
      <ul className="mt-8 space-y-4">
        {agents.map((agent) => (
          <li key={agent.id} className="panel p-4 space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg">{agent.name}</h2>
              <span className="rounded-full border border-raised px-2 py-0.5 text-xs">{agent.status}</span>
            </div>
            <p className="text-sm text-mute">
              Last check-in {agent.last_check_in || "none yet"}. Claimed {agent.packets_claimed}. Applied {agent.packets_applied}. Failed {agent.packets_failed}. Serves {agent.serves}.
            </p>
            {!agent.revoked && (
              <div className="flex flex-wrap gap-3 text-sm">
                <button className="underline" onClick={() => act(`/api/admin/agents/${agent.id}/pause`)}>
                  {agent.paused ? "Resume" : "Pause"}
                </button>
                <button className="underline" onClick={() => act(`/api/admin/agents/${agent.id}/regenerate`)}>Regenerate</button>
                <button className="underline" onClick={() => act(`/api/admin/agents/${agent.id}/test-packet`)}>Send test packet</button>
                <button className="underline" onClick={() => act(`/api/admin/agents/${agent.id}/revoke`)}>Revoke</button>
              </div>
            )}
            {!agent.revoked && (
              <form
                className="grid gap-3 md:grid-cols-2"
                onSubmit={async (e) => {
                  e.preventDefault();
                  const form = new FormData(e.currentTarget);
                  await api(`/api/admin/agents/${agent.id}/policy`, {
                    method: "PUT",
                    body: JSON.stringify({
                      allowed_user_ids: form.getAll("users"),
                      allowed_boards: form.getAll("boards"),
                    }),
                  });
                  setNote("Saved who this agent serves.");
                  await load();
                }}
              >
                <fieldset className="text-sm">
                  <legend className="text-mute">Users (none selected means every opted-in user)</legend>
                  {users.map((user) => (
                    <label key={user.id} className="mt-1 flex gap-2">
                      <input type="checkbox" name="users" value={user.id} defaultChecked={agent.allowed_user_ids.includes(user.id)} />
                      {user.full_name || user.email}
                    </label>
                  ))}
                </fieldset>
                <fieldset className="text-sm">
                  <legend className="text-mute">Boards (none selected means every board)</legend>
                  {BOARDS.map((board) => (
                    <label key={board} className="mt-1 flex gap-2">
                      <input type="checkbox" name="boards" value={board} defaultChecked={agent.allowed_boards.includes(board)} />
                      {board}
                    </label>
                  ))}
                </fieldset>
                <button className="rounded-full border border-raised px-4 py-2 text-sm md:col-span-2">Save assignment</button>
              </form>
            )}
          </li>
        ))}
      </ul>
    </Shell>
  );
}
