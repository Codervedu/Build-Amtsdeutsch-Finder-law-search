// Ask from the command line: node web/src/cli.ts "How much notice do I have to give when I move out?"
import { readFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { Finder, type Data } from "./search.ts";
import type { Packed } from "./model.ts";

const { values, positionals } = parseArgs({ allowPositionals: true, options: { count: { type: "string", default: "3" } } });
const question = positionals.join(" ").trim();
if (!question) {
  console.error('Usage: node web/src/cli.ts "your question in English or German" [--count 3]');
  process.exit(1);
}
const read = <T>(name: string): T => {
  const text = readFileSync(new URL(`../../docs/data/${name}.js`, import.meta.url), "utf8");
  return JSON.parse(text.slice(text.indexOf("=") + 1, text.lastIndexOf(";")));
};
const finder = new Finder(read<Data>("laws"), read<Packed>("model"));
const { hits, sure } = finder.search(question, Number(values.count));
if (!sure) console.log("These 32 laws probably do not answer this. The closest sections are:\n");
for (const { section, passage } of hits) {
  const title = [section.title, section.english && `(${section.english})`].filter(Boolean).join(" ");
  console.log(`§ ${section.number} ${section.law}  ${title}`);
  if (section.plain) console.log(`  In everyday words: ${section.plain[0]}`);
  console.log(`  ${section.passages[section.passages.length > 4 ? passage : 0].replaceAll("\n", "\n  ")}`);
  console.log(`  ${finder.link(section)}\n`);
}
console.log(`Text of ${finder.data.date}. Information, not legal advice.`);
