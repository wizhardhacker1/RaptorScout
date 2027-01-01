"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

function BookmarkInner() {
  const params = useSearchParams();
  const [token, setToken] = useState("");
  const [status, setStatus] = useState("");
  const url = params.get("url") || "";
  const title = params.get("title") || "";

  useEffect(() => {
    if (!url) return;
    api<{ token: string }>("/api/bookmark/token", { method: "POST" })
      .then(async (issued) => {
        await api("/api/bookmark/save", {
          method: "POST",
          body: JSON.stringify({ token: issued.token, url, title }),
        });
        setStatus("Saved. SierraX-RaptorScout stored the URL and title only. The page was not scraped.");
      })
      .catch((err) => setStatus(err instanceof Error ? err.message : "Could not save"));
  }, [url, title]);

  async function issue() {
    const issued = await api<{ token: string }>("/api/bookmark/token", { method: "POST" });
    setToken(issued.token);
  }

  const origin = typeof window === "undefined" ? "https://localhost" : window.location.origin;
  const bookmarklet = `javascript:(()=>{const u=location.href;const t=document.title;window.open(${JSON.stringify(origin)}+'/bookmark?url='+encodeURIComponent(u)+'&title='+encodeURIComponent(t),'_blank');})()`;

  return (
    <Shell>
      <p className="text-mute text-sm">Capture</p>
      <h1 className="font-display text-4xl mt-2 tracking-tight">Send to SierraX-RaptorScout</h1>
      <p className="mt-4 text-mute max-w-xl">
        Drag this link to your bookmarks bar. It saves the current page URL and title after you sign in. The server does not scrape the page.
      </p>
      <a className="inline-block mt-6 rounded-full bg-ink text-bg px-5 py-2" href={bookmarklet}>
        Send to SierraX-RaptorScout
      </a>
      <div className="mt-6">
        <button className="rounded-full border border-raised px-4 py-2 text-sm" onClick={issue}>
          Issue a one-time save token
        </button>
        {token && <p className="mt-3 text-sm break-all">Token issued. It can be used once.</p>}
      </div>
      {status && <p className="mt-4">{status}</p>}
    </Shell>
  );
}

export default function BookmarkPage() {
  return (
    <Suspense>
      <BookmarkInner />
    </Suspense>
  );
}
