"use client";

import { useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

type Note = { id: string; title: string; body: string; kind: string; read: boolean; created_at: string };

export default function NotificationsPage() {
  const [notes, setNotes] = useState<Note[]>([]);

  async function load() {
    setNotes(await api<Note[]>("/api/notifications"));
  }

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial fetch
    void load();
  }, []);

  async function mark(id: string) {
    await api(`/api/notifications/${id}/read`, { method: "POST" });
    await load();
  }

  return (
    <Shell>
      <p className="text-mute text-sm">Notification center</p>
      <h1 className="font-display text-4xl mt-2 tracking-tight">Notifications</h1>
      <div className="mt-8 space-y-3">
        {notes.length === 0 && <p className="text-mute">No signals yet.</p>}
        {notes.map((n) => (
          <article key={n.id} className={`panel p-5 ${n.read ? "opacity-70" : ""}`}>
            <div className="flex justify-between gap-4">
              <h2 className="text-lg">{n.title}</h2>
              {!n.read && (
                <button onClick={() => mark(n.id)} className="text-sm underline">
                  Mark read
                </button>
              )}
            </div>
            <p className="text-sm text-mute mt-2 whitespace-pre-wrap">{n.body}</p>
          </article>
        ))}
      </div>
    </Shell>
  );
}
