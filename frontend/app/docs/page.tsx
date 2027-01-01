import { readFile } from "fs/promises";
import path from "path";
import { DocsView } from "./view";

const PAGES = [
  { id: "getting-started", file: "getting-started.md", label: "Getting started" },
  { id: "how-it-works", file: "how-it-works.md", label: "How it works" },
  { id: "admin", file: "admin.md", label: "Admin guide" },
  { id: "connect-agent", file: "connect-agent.md", label: "Agents" },
];

export default async function DocsPage({ searchParams }: { searchParams: Promise<{ page?: string }> }) {
  const params = await searchParams;
  const current = PAGES.find((page) => page.id === params.page) || PAGES[0];
  const file = path.join(process.cwd(), "content", "help", current.file);
  const source = await readFile(file, "utf8");
  return <DocsView pages={PAGES} current={current.id} source={source} />;
}
