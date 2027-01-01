"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { Shell } from "@/components/Shell";

function blocks(source: string) {
  const lines = source.split("\n");
  const nodes: ReactNode[] = [];
  let items: string[] = [];
  const flush = () => {
    if (!items.length) return;
    nodes.push(
      <ol key={`list-${nodes.length}`} className="list-decimal pl-5 space-y-1">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ol>,
    );
    items = [];
  };
  for (const line of lines) {
    if (line.startsWith("## ")) {
      flush();
      nodes.push(<h2 key={line} className="text-xl mt-4">{line.slice(3)}</h2>);
    } else if (line.startsWith("# ")) {
      flush();
      nodes.push(<h1 key={line} className="font-display text-3xl">{line.slice(2)}</h1>);
    } else if (/^\d+\.\s/.test(line)) {
      items.push(line.replace(/^\d+\.\s/, ""));
    } else if (line.trim()) {
      flush();
      nodes.push(<p key={`${nodes.length}-${line}`} className="text-sm leading-6">{line}</p>);
    } else {
      flush();
    }
  }
  flush();
  return nodes;
}

export function DocsView({
  pages,
  current,
  source,
}: {
  pages: { id: string; label: string }[];
  current: string;
  source: string;
}) {
  return (
    <Shell>
      <p className="text-mute text-sm">Help</p>
      <h1 className="font-display text-4xl mt-2 tracking-tight">Docs</h1>
      <div className="mt-6 flex flex-wrap gap-2">
        {pages.map((page) => (
          <Link
            key={page.id}
            href={`/docs?page=${page.id}`}
            className={`rounded-full px-4 py-2 text-sm ${current === page.id ? "bg-ink text-bg" : "border border-raised"}`}
          >
            {page.label}
          </Link>
        ))}
      </div>
      <article className="panel mt-6 p-6 space-y-3">{blocks(source)}</article>
    </Shell>
  );
}
