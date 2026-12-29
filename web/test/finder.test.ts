import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import test from "node:test";
import { Model, type Packed } from "../src/model.ts";
import { Finder, type Data } from "../src/search.ts";

const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const data = <T>(name: string): T => JSON.parse(read(`../../docs/data/${name}.js`).replace(/^[^=]*=/, "").replace(/;\s*$/, ""));
const packed = data<Packed>("model");
const model = new Model(packed);
const finder = new Finder(data<Data>("laws"), packed);
const shared: { cases: { text: string; pieces: string[]; vector: number[] }[]; tops: { question: string; ids: string[] }[] } = JSON.parse(read("shared_case.json"));
const id = (hit: { section: { law: string; number: string } }) => `${hit.section.law} ${hit.section.number}`;

test("words are split as in Python", () => {
  for (const { text, pieces } of shared.cases) assert.deepEqual(model.words.split(text).ids.map((i) => packed.pieces[i]), pieces);
});

test("meanings are the same as in Python", () => {
  for (const { text, vector } of shared.cases) assert.ok(model.meaning(text).reduce((sum, value, i) => sum + value * vector[i], 0) > 0.99999, text);
});

test("the first section is the same as in Python", () => {
  const same = shared.tops.filter(({ question, ids }) => id(finder.search(question).hits[0]) === ids[0]).length;
  assert.ok(same >= shared.tops.length - 1, `${same} of ${shared.tops.length}`); // two sections can be equally close up to rounding
});

test("the page is as good as the published numbers say", () => {
  const lines = read("../../questions/fresh.txt").split("\n").filter((line) => line && !/^[#-]/.test(line)).map((line) => line.split("|").map((part) => part.trim()));
  const published = JSON.parse(read("../../results/fresh.json")).shipped;
  for (const [column, language] of [[1, "en"], [2, "de"]] as const) {
    const found = lines.filter((line) => finder.search(line[column], 5).hits.some((hit) => line[0].split(";").map((r) => r.trim()).includes(id(hit)))).length;
    assert.ok(Math.abs(found - published[`written_${language}`].in_5 * lines.length) <= 1.01, `${language}: ${found}`);
  }
});

test("a typed reference opens that section", () => {
  assert.equal(id(finder.search("§ 573C bgb").hits[0]), "BGB 573c");
  assert.equal(id(finder.search("2 FreizügG/EU").hits[0]), "FreizügG/EU 2");
  assert.equal(finder.named("in 3 Monaten"), undefined);
});

test("a question about cooking is turned away", () => {
  assert.equal(finder.search("How do I cook good potato salad?").sure, false);
});

test("the command line answers", () => {
  const cli = new URL("../src/cli.ts", import.meta.url).pathname;
  const out = execFileSync("node", [cli, "Wie viele Tage Urlaub habe ich?", "--count", "2"], { encoding: "utf8" });
  assert.equal(out.match(/gesetze-im-internet\.de/g)?.length, 2);
});
