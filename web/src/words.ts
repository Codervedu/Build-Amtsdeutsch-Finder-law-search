// Split text into word pieces, exactly as the model's own tokenizer does (byte-pair encoding).
// Start from single letters and keep joining the pair that was learned first, until no known pair is left.

const START = 2;
const END = 1;

export class Words {
  private ids = new Map<string, number>();
  private rank = new Map<number, number>();
  private pieces: string[];

  // pairs holds the known joins in the order they were learned: left piece, right piece, left piece, ...
  constructor(pieces: string[], pairs: Uint16Array) {
    this.pieces = pieces;
    pieces.forEach((piece, id) => this.ids.set(piece, id));
    for (let i = 0; i < pairs.length; i += 2) {
      const key = pairs[i] * 65536 + pairs[i + 1];
      if (!this.rank.has(key)) this.rank.set(key, i);
    }
  }

  // The pieces of a text, and for each piece the number of the word it came from (-1 for the start and end marks).
  split(text: string, limit = 256): { ids: number[]; from: number[] } {
    const ids: number[] = [];
    const from: number[] = [];
    text.trim().split(/\s+/).forEach((word, number) => {
      // The model marks the start of each word with ▁ in place of the space before it.
      for (const id of this.join(`▁${word}`)) {
        ids.push(id);
        from.push(number);
      }
    });
    return { ids: [START, ...ids.slice(0, limit - 2), END], from: [-1, ...from.slice(0, limit - 2), -1] };
  }

  private join(word: string): number[] {
    const parts: number[] = [];
    for (const letter of word) {
      const id = this.ids.get(letter);
      if (id !== undefined) parts.push(id);
      else for (const byte of new TextEncoder().encode(letter)) parts.push(this.ids.get(`<0x${byte.toString(16).toUpperCase().padStart(2, "0")}>`)!);
    }
    for (;;) {
      let best = Infinity;
      let at = -1;
      for (let i = 0; i + 1 < parts.length; i++) {
        const rank = this.rank.get(parts[i] * 65536 + parts[i + 1]) ?? Infinity;
        if (rank < best) [best, at] = [rank, i];
      }
      if (at < 0) return parts;
      parts.splice(at, 2, this.ids.get(this.pieces[parts[at]] + this.pieces[parts[at + 1]])!);
    }
  }
}
