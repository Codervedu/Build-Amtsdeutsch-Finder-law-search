// Record docs/demo.gif: node tools/record.mjs  (needs Chrome and ffmpeg)
import { execFileSync } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
const { chromium } = createRequire(new URL("../web/package.json", import.meta.url))("playwright-core");
const folder = mkdtempSync(`${tmpdir()}/finder-`);
const browser = await chromium.launch({ executablePath: process.env.CHROME ?? "/usr/bin/google-chrome" });
const page = await browser.newPage({ viewport: { width: 1200, height: 900 } });
await page.goto(new URL("../docs/index.html", import.meta.url).href);
await page.waitForSelector("#go:enabled", { timeout: 60000 });
const frames = [];
async function shot(seconds) {
  const path = `${folder}/${frames.length}.png`;
  await page.screenshot({ path });
  frames.push(`file '${path}'\nduration ${seconds}`);
}
async function type(text) {
  for (let i = 8; i < text.length; i += 9) {
    await page.fill("#question", text.slice(0, i));
    await shot(0.12);
  }
  await page.fill("#question", text);
  await shot(0.6);
  await page.click("#go");
  await page.waitForTimeout(900);
  await page.evaluate(() => document.querySelector(".hall").scrollIntoView({ block: "end" }));
  await shot(3.5);
}
await type("How much notice do I have to give when I want to move out of my flat?");
await page.evaluate(() => scrollTo(0, 0));
await type("Darf mein Chef mich am Sonntag arbeiten lassen?");
await page.evaluate(() => scrollTo(0, 0));
await type("Do I have to pay tax for my dog?");
writeFileSync(`${folder}/list.txt`, `${[...frames, frames.at(-1)].join("\n")}\n`);
const target = new URL("../docs/demo.gif", import.meta.url).pathname;
execFileSync("ffmpeg", ["-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", `${folder}/list.txt`, "-vf",
  "fps=8,scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96:stats_mode=full[p];[b][p]paletteuse=dither=none:diff_mode=rectangle", target]);
await browser.close();
