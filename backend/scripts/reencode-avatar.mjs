import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const sharp = require(process.env.SHARP_MODULE || "sharp");

const chunks = [];
for await (const chunk of process.stdin) chunks.push(chunk);
const input = Buffer.concat(chunks);
if (input.length === 0 || input.length > 2 * 1024 * 1024) {
  process.stderr.write("invalid size\n");
  process.exit(2);
}

const output = await sharp(input, { failOn: "error", limitInputPixels: 4096 * 4096 })
  .rotate()
  .resize(512, 512, { fit: "cover", withoutEnlargement: true })
  .jpeg({ quality: 85 })
  .toBuffer();

process.stdout.write(output);
