// Ordinary keyword search (BM25). This is finder/keywords.py once more, for the browser.
import English from "./stem/english-stemmer.js";
import German from "./stem/german-stemmer.js";

const STOP = new Set(
  `i my me them you your he she his her a an and are as at be by can could do does did for from had has have how if in into is it its
may must of on or our other should that the their there they this to up us was we what when where which who with would will am not no any than
aber alle als also am an auch auf aus bei beim bis da dann darf das dass dem den denn der des die dies diese diesem diesen dieser dieses doch du durch ein eine einem
einen einer eines er es etwas für haben hat hatte ich ihm ihn ihr ihre im in ist ja kann kein keine können man mein meine meinem meinen meiner mich mir mit muss nach
nicht noch nun nur ob oder ohne sein seine sich sie sind so soll über um und uns unser unsere vom von vor war was wenn wer werden wie wir wird wo zu zum zur zwischen
abs absatz satz nr nummer`.split(/\s+/),
);
const german = new German();
const english = new English();
const known = new Map<string, string>();

// Whole words, cut back to their German or English stem.
export function words(text: string): string[] {
  const found = text.toLowerCase().match(/\p{L}{2,}/gu) ?? [];
  return found.filter((w) => !STOP.has(w)).map((w) => {
    if (!known.has(w)) known.set(w, english.stemWord(german.stemWord(w)));
    return known.get(w)!;
  });
}

export class Keywords {
  private index = new Map<string, [number, number][]>(); // word: which texts, and how much it counts there
  private count: number;

  constructor(texts: string[], k = 1.2, b = 0.75) {
    this.count = texts.length;
    const cut = texts.map(words);
    const mean = cut.reduce((sum, own) => sum + own.length, 0) / cut.length;
    cut.forEach((own, text) => {
      const tally = new Map<string, number>();
      for (const word of own) tally.set(word, (tally.get(word) ?? 0) + 1);
      for (const [word, n] of tally) {
        if (!this.index.has(word)) this.index.set(word, []);
        this.index.get(word)!.push([text, (n * (k + 1)) / (n + k * (1 - b + (b * own.length) / mean))]);
      }
    });
  }

  // One score per text, scaled so that the best has 1.
  score(query: string): Float64Array {
    const out = new Float64Array(this.count);
    for (const word of words(query)) {
      const places = this.index.get(word) ?? [];
      const rarity = Math.log(1 + (this.count - places.length + 0.5) / (places.length + 0.5));
      for (const [text, weight] of places) out[text] += weight * rarity;
    }
    const top = out.reduce((a, b) => Math.max(a, b), 0);
    return top ? out.map((value) => value / top) : out;
  }
}
