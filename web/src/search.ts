// From a question to sections of law. This is finder/search.py once more, for the browser. A test keeps the two in step.
import { Keywords } from "./keywords.ts";
import { Model, bytes, type Packed } from "./model.ts";

const WIDTH = 384;

export interface Data {
  settings: { words: number; enough: number };
  date: string;
  laws: Record<string, { page: string; name: string; german: string }>;
  sections: [law: string, number: string, title: string, english: string, passages: string[], plain?: [en: string, de: string]][];
  vectors: string; // base64, one row of small whole numbers per passage and per everyday line
}

export interface Section {
  law: string;
  number: string;
  title: string;
  english: string; // a rough title made by a translation model, or nothing
  passages: string[];
  plain?: [en: string, de: string]; // what it is about in everyday words, for the 908 sections that have such a line
}

export interface Hit {
  section: Section;
  passage: number; // the passage that fits best
  likeness: number;
  score: number;
}

export interface Answer {
  hits: Hit[];
  sure: boolean; // false if nothing comes close enough, so these laws probably do not settle it
}

export class Finder {
  data: Data;
  sections: Section[];
  private model: Model;
  private table: Float32Array;
  private keywords?: Keywords;
  private last: { question: string; meaning: Float32Array } = { question: "", meaning: new Float32Array() };

  constructor(data: Data, packed: Packed) {
    this.data = data;
    this.model = new Model(packed);
    this.table = rows(data.vectors);
    this.sections = data.sections.map(([law, number, title, english, passages, plain]) => ({ law, number, title, english, passages, plain }));
    // Keywords are only built if they count.
    if (data.settings.words) {
      this.keywords = new Keywords(this.sections.map((s) => `${s.title} ${s.title} ${(s.plain ?? []).join(" ")} ${data.laws[s.law].name} ${s.passages.join("\n")}`));
    }
  }

  search(question: string, count = 6): Answer {
    const exact = this.named(question);
    if (exact) return { hits: [{ section: exact, passage: 0, likeness: 1, score: 1 }], sure: true };
    const { words, enough } = this.data.settings;
    const asked = this.meaning(question);
    const shared = this.keywords?.score(question);
    let at = 0;
    let best = -1;
    const hits = this.sections.map((section, i) => {
      const hit: Hit = { section, passage: 0, likeness: -1, score: 0 };
      const row = () => {
        let likeness = 0;
        for (let c = 0; c < WIDTH; c++) likeness += this.table[at++] * asked[c];
        return likeness;
      };
      section.passages.forEach((_, passage) => {
        const likeness = row();
        if (likeness > hit.likeness) [hit.likeness, hit.passage] = [likeness, passage];
      });
      section.plain?.forEach(() => (hit.likeness = Math.max(hit.likeness, row())));
      best = Math.max(best, hit.likeness);
      hit.score = hit.likeness + (shared ? words * shared[i] : 0);
      return hit;
    });
    return { hits: hits.sort((a, b) => b.score - a.score).slice(0, count), sure: best >= enough };
  }

  private meaning(question: string): Float32Array {
    if (question !== this.last.question) this.last = { question, meaning: this.model.meaning(question) };
    return this.last.meaning;
  }

  // "§ 573c BGB" typed as it is: the section itself.
  named(question: string): Section | undefined {
    const match = question.match(/^\s*(?:§\s*)?(\d+[a-z]?)\s+([\p{L}/]+\d?)\s*$/iu);
    return match ? this.sections.find((s) => s.number === match[1].toLowerCase() && s.law.toLowerCase() === match[2].toLowerCase()) : undefined;
  }

  link(section: Section): string {
    return `https://www.gesetze-im-internet.de/${this.data.laws[section.law].page}/__${section.number}.html`;
  }
}

// Small whole numbers back to rows of length 1.
function rows(base64: string): Float32Array {
  const whole = new Int8Array(bytes(base64).buffer);
  const out = new Float32Array(whole.length);
  for (let start = 0; start < whole.length; start += WIDTH) {
    let square = 0;
    for (let c = 0; c < WIDTH; c++) square += whole[start + c] ** 2;
    for (let c = 0; c < WIDTH; c++) out[start + c] = whole[start + c] / Math.sqrt(square);
  }
  return out;
}
