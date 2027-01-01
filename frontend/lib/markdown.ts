export function renderMarkdown(source: string): string {
  const escaped = source
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
  const lines = escaped.split("\n");
  const html: string[] = [];
  let list = false;
  for (const line of lines) {
    if (line.startsWith("## ")) {
      if (list) html.push("</ol>");
      list = false;
      html.push(`<h2>${line.slice(3)}</h2>`);
    } else if (line.startsWith("# ")) {
      if (list) html.push("</ol>");
      list = false;
      html.push(`<h1>${line.slice(2)}</h1>`);
    } else if (/^\d+\.\s/.test(line)) {
      if (!list) html.push("<ol>");
      list = true;
      html.push(`<li>${line.replace(/^\d+\.\s/, "")}</li>`);
    } else if (line.trim() === "") {
      if (list) html.push("</ol>");
      list = false;
    } else {
      if (list) html.push("</ol>");
      list = false;
      html.push(`<p>${line}</p>`);
    }
  }
  if (list) html.push("</ol>");
  return html.join("");
}
