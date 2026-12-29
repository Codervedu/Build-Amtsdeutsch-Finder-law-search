// A complete transformer in plain TypeScript: text pieces in, 384 numbers that stand for the meaning out.
// It is the ModernBERT design with 4 layers. Nothing is hidden in a library, so you can read every step.
import { Words } from "./words.ts";

const WIDTH = 384;
const HEADS = 6;
const HEAD = WIDTH / HEADS;
const WIDE = 1152;
const LAYERS = 4;
const REACH = 64; // some layers only look at pieces this close

export interface Packed {
  pieces: string[]; // the word pieces the model knows
  pairs: string; // base64 of 16-bit numbers
  weights: string; // base64 of all tables, one after the other
  tables: { name: string; rows: number; columns: number; bits: 4 | 8 }[];
}

type Table = { rows: number; columns: number; values: Float32Array };

export function bytes(base64: string): Uint8Array<ArrayBuffer> {
  const text = atob(base64);
  const out = new Uint8Array(text.length);
  for (let i = 0; i < text.length; i++) out[i] = text.charCodeAt(i);
  return out;
}

export class Model {
  words: Words;
  private tables = new Map<string, Table>();

  constructor(packed: Packed) {
    this.words = new Words(packed.pieces, new Uint16Array(bytes(packed.pairs).buffer));
    // Each row is one scale (a 32-bit number), then one small whole number per column.
    const data = bytes(packed.weights);
    const view = new DataView(data.buffer);
    let at = 0;
    for (const { name, rows, columns, bits } of packed.tables) {
      const values = new Float32Array(rows * columns);
      for (let row = 0; row < rows; row++) {
        const scale = view.getFloat32(at, true);
        at += 4;
        for (let column = 0; column < columns; column++) {
          // In the table of word pieces, two numbers from -7 to 7 share a byte to halve the download.
          const whole = bits === 8 ? view.getInt8(at++) : ((column % 2 ? data[at++] >> 4 : data[at] & 15) - 8);
          values[row * columns + column] = whole * scale;
        }
      }
      this.tables.set(name, { rows, columns, values });
    }
  }

  // The meaning of a text as numbers, scaled to length 1. Two texts are alike if the sum of products is near 1.
  meaning(text: string): Float32Array {
    return average(this.read(this.words.split(text).ids)).mean;
  }

  // How much each word of a text adds to its likeness with a query. The shares add up to the likeness itself,
  // because the meaning of a text is just the average of its pieces.
  shares(text: string, query: Float32Array): number[] {
    const { ids, from } = this.words.split(text);
    const x = this.read(ids);
    const { length } = average(x);
    const out: number[] = new Array(text.trim().split(/\s+/).length).fill(0);
    from.forEach((word, piece) => {
      if (word < 0) return;
      for (let c = 0; c < WIDTH; c++) out[word] += (x[piece * WIDTH + c] * query[c]) / length;
    });
    return out;
  }

  // One row of 384 numbers per piece, after all layers.
  private read(ids: number[]): Float32Array {
    const known = this.table("embeddings.tok_embeddings").values;
    let x = new Float32Array(ids.length * WIDTH);
    ids.forEach((id, i) => x.set(known.subarray(id * WIDTH, (id + 1) * WIDTH), i * WIDTH));
    x = this.level(x, "embeddings.norm");
    for (let layer = 0; layer < LAYERS; layer++) {
      const name = `layers.${layer}`;
      // First look at the other pieces, then think about each piece by itself. Both add to what is already there.
      add(x, this.look(layer ? this.level(x, `${name}.attn_norm`) : x, name, layer % 3 ? REACH : Infinity));
      add(x, this.think(this.level(x, `${name}.mlp_norm`), name));
    }
    return this.level(x, "final_norm");
  }

  private table(name: string): Table {
    return this.tables.get(name)!;
  }

  // Multiply every piece by a table.
  private times(x: Float32Array, name: string): Float32Array<ArrayBuffer> {
    const { rows, columns, values } = this.table(name);
    const count = x.length / columns;
    const out = new Float32Array(count * rows);
    for (let i = 0; i < count; i++) {
      for (let row = 0; row < rows; row++) {
        let sum = 0;
        for (let c = 0, a = i * columns, b = row * columns; c < columns; c++) sum += x[a + c] * values[b + c];
        out[i * rows + row] = sum;
      }
    }
    return out;
  }

  // Bring every piece to mean 0 and spread 1, then stretch each number by a learned amount.
  private level(x: Float32Array, name: string): Float32Array<ArrayBuffer> {
    const stretch = this.table(name).values;
    const out = new Float32Array(x.length);
    for (let start = 0; start < x.length; start += WIDTH) {
      let mean = 0;
      let spread = 0;
      for (let c = 0; c < WIDTH; c++) mean += x[start + c] / WIDTH;
      for (let c = 0; c < WIDTH; c++) spread += (x[start + c] - mean) ** 2 / WIDTH;
      for (let c = 0; c < WIDTH; c++) out[start + c] = ((x[start + c] - mean) / Math.sqrt(spread + 1e-5)) * stretch[c];
    }
    return out;
  }

  // Attention: each piece asks a question (q), every piece offers a key (k), and the best fits hand over their value (v).
  private look(x: Float32Array, name: string, reach: number): Float32Array {
    const count = x.length / WIDTH;
    const qkv = this.times(x, `${name}.attn.Wqkv`);
    const out = new Float32Array(x.length);
    const at = (piece: number, part: number, head: number) => piece * 3 * WIDTH + part * WIDTH + head * HEAD;
    for (let i = 0; i < count; i++) {
      for (let head = 0; head < HEADS; head++) {
        turn(qkv, at(i, 0, head), i);
        turn(qkv, at(i, 1, head), i);
      }
    }
    for (let head = 0; head < HEADS; head++) {
      for (let i = 0; i < count; i++) {
        const fit = new Float64Array(count).fill(-Infinity);
        let top = -Infinity;
        for (let j = 0; j < count; j++) {
          if (Math.abs(i - j) > reach) continue;
          let sum = 0;
          for (let c = 0, q = at(i, 0, head), k = at(j, 1, head); c < HEAD; c++) sum += qkv[q + c] * qkv[k + c];
          fit[j] = sum / Math.sqrt(HEAD);
          top = Math.max(top, fit[j]);
        }
        let total = 0;
        for (let j = 0; j < count; j++) total += fit[j] = Math.exp(fit[j] - top);
        for (let j = 0; j < count; j++) {
          const share = fit[j] / total;
          for (let c = 0, v = at(j, 2, head), o = i * WIDTH + head * HEAD; c < HEAD; c++) out[o + c] += share * qkv[v + c];
        }
      }
    }
    return this.times(out, `${name}.attn.Wo`);
  }

  // Two wide layers, one of which opens or closes the other.
  private think(x: Float32Array, name: string): Float32Array {
    const both = this.times(x, `${name}.mlp.Wi`);
    const count = x.length / WIDTH;
    const wide = new Float32Array(count * WIDE);
    for (let i = 0; i < count; i++) {
      for (let c = 0; c < WIDE; c++) wide[i * WIDE + c] = gelu(both[i * 2 * WIDE + c]) * both[i * 2 * WIDE + WIDE + c];
    }
    return this.times(wide, `${name}.mlp.Wo`);
  }
}

function average(x: Float32Array): { mean: Float32Array; length: number } {
  const sum = new Float32Array(WIDTH);
  for (let i = 0; i < x.length; i++) sum[i % WIDTH] += x[i];
  const length = Math.hypot(...sum);
  return { mean: sum.map((value) => value / length), length };
}

function add(x: Float32Array, y: Float32Array) {
  for (let i = 0; i < x.length; i++) x[i] += y[i];
}

// Rotate pairs of numbers by an angle that grows with the position, so the model can tell which piece comes first.
function turn(x: Float32Array, at: number, position: number) {
  const half = HEAD / 2;
  for (let c = 0; c < half; c++) {
    const angle = position / 160000 ** (c / half);
    const [a, b, cos, sin] = [x[at + c], x[at + half + c], Math.cos(angle), Math.sin(angle)];
    x[at + c] = a * cos - b * sin;
    x[at + half + c] = b * cos + a * sin;
  }
}

// A smooth switch: near 0 for negative numbers, unchanged for large positive ones.
function gelu(x: number): number {
  const z = Math.abs(x) / Math.SQRT2;
  const t = 1 / (1 + 0.3275911 * z);
  const tail = t * (0.254829592 + t * (-0.284496736 + t * (1.421413741 + t * (-1.453152027 + t * 1.061405429)))) * Math.exp(-z * z);
  return x * (x >= 0 ? 1 - tail / 2 : tail / 2);
}
