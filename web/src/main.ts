import type { Packed } from "./model.ts";
import { Finder, type Data, type Hit } from "./search.ts";

interface Results {
  questions: number;
  rows: { name: string; en: number; de: number; own?: boolean }[];
  top5: { en: number; de: number };
  earlier: { questions: number; en: number; de: number };
  unsure: { away: number; others: number; kept: number; of: number };
  real: { questions: number; first10: number; words: number };
}
declare global {
  interface Window { LAWS: Data; MODEL: Packed; RESULTS: Results }
}

const EXAMPLES = [
  "How much notice do I have to give when I want to move out of my flat?",
  "My boss wants me to work on Sunday. Is that allowed?",
  "Wie viele Tage im Jahr dürfen ausländische Studierende arbeiten?",
  "I bought shoes online and do not like them. Can I send them back?",
  "Do I have to pay tax for my dog?",
];
const FEW = 4; // sections with more passages than this open at the one that fits

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const calm = matchMedia("(prefers-reduced-motion: reduce)");
let finder: Finder;
let asked = "";

function make<K extends keyof HTMLElementTagNameMap>(tag: K, text = "", className = ""): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

// Plain script files, so that the page also works when it is opened by double-click.
function script(name: string): Promise<void> {
  return new Promise((done, failed) => {
    const node = document.createElement("script");
    node.src = `data/${name}.js`;
    node.onload = () => done();
    node.onerror = () => failed(new Error(name));
    document.head.append(node);
  });
}

function ask(question: string) {
  asked = question.trim();
  if (!asked || !finder) return;
  $("status").textContent = "Searching";
  setTimeout(find, 30); // let the board change before the work starts
}

function find() {
  const { hits, sure } = finder.search(asked, 5);
  $("status").textContent = sure ? "Now calling" : "These laws probably do not answer that. Closest sections:";
  $("calls").classList.toggle("unsure", !sure);
  $("calls").replaceChildren(...hits.map((hit) => {
    const { law, number, title, english, plain } = hit.section;
    const button = make("button");
    button.type = "button";
    button.setAttribute("aria-pressed", "false");
    button.append(make("span", `§ ${number} ${law}`, "call"));
    const what = make("span", plain || english ? `${plain?.[0] || english} (${finder.data.laws[law].name})` : finder.data.laws[law].name, "what");
    button.append(what);
    button.title = title;
    button.onclick = () => {
      open(hit, button);
      if (innerWidth <= 960) $("sheet").scrollIntoView({ behavior: calm.matches ? "auto" : "smooth" });
    };
    const item = make("li");
    item.append(button);
    return item;
  }));
  const first = $("calls").querySelector("button")!;
  open(hits[0], first);
  if (!calm.matches) roll([...$("calls").querySelectorAll<HTMLElement>(".call")]);
}

// The numbers run for a moment before they stop, like on the board at the Amt.
function roll(calls: HTMLElement[]) {
  const last = calls.map((node) => node.textContent!);
  calls.forEach((node, i) => node.parentElement!.setAttribute("aria-label", last[i]));
  const start = performance.now();
  const step = (now: number) => {
    calls.forEach((node, i) => {
      const over = now - start > 180 + i * 90;
      node.textContent = over ? last[i] : last[i].replace(/\d/g, () => String(Math.floor(Math.random() * 10)));
    });
    if (now - start < 180 + calls.length * 90) requestAnimationFrame(step);
    else calls.forEach((node) => node.parentElement!.removeAttribute("aria-label"));
  };
  requestAnimationFrame(step);
}

function open(hit: Hit, button: HTMLElement) {
  for (const other of $("calls").querySelectorAll("button")) other.setAttribute("aria-pressed", String(other === button));
  const { section, passage } = hit;
  const law = finder.data.laws[section.law];
  const head = make("h2", `§ ${section.number} ${section.law}${section.title ? ` – ${section.title}` : ""}`);
  head.lang = "de";
  const from = make("p", `${law.german} `, "from");
  from.append(make("span", `(${law.name})`));
  const parts: HTMLElement[] = [head, from];
  if (section.plain) {
    const line = make("p", `${section.plain[0]} `, "plain");
    line.append(make("small", "Written by an AI model, not checked by a lawyer. The law below counts."));
    parts.push(line);
  } else if (section.english) parts.push(make("p", `Title in English, by machine: ${section.english}`, "rough"));

  const text = make("div", "", "text");
  text.lang = "de";
  const show = (all: boolean) => {
    const nodes: HTMLElement[] = [];
    const whole = all || section.passages.length <= FEW;
    if (!whole) nodes.push(more(show, `Show the whole section (${section.passages.length} passages)`));
    section.passages.forEach((own, i) => {
      if (!whole && i !== passage) return;
      for (const line of own.split("\n")) {
        const node = make("p", line, /^(\d+[a-z]?\.|[a-z]{1,2}\)|–|-) /.test(line) ? "item" : "");
        if (i === passage) node.classList.add("best");
        nodes.push(node);
      }
    });
    text.replaceChildren(...nodes);
  };
  show(false);
  parts.push(text);

  const row = make("p", "", "do");
  row.append(link("Open the official text", finder.link(section)));
  const german = (section.passages.length > FEW ? section.passages[passage] : section.passages.join("\n")).slice(0, 1500);
  row.append(link("Translate with Google", `https://translate.google.com/?sl=de&tl=en&op=translate&text=${encodeURIComponent(german)}`));
  const copy = make("button", "Copy the reference");
  copy.type = "button";
  copy.onclick = async () => {
    await navigator.clipboard.writeText(`§ ${section.number} ${section.law}, ${finder.link(section)}`);
    copy.textContent = "Copied";
    setTimeout(() => (copy.textContent = "Copy the reference"), 1500);
  };
  row.append(copy);
  parts.push(row);
  $("sheet").replaceChildren(...parts);
  $("sheet").hidden = false;
}

function more(show: (all: boolean) => void, text: string) {
  const button = make("button", text, "more");
  button.type = "button";
  button.lang = "en";
  button.onclick = () => {
    show(true);
    $("sheet").querySelector(".best")?.scrollIntoView({ block: "center" });
  };
  return button;
}

function link(text: string, href: string) {
  const node = make("a", text);
  node.href = href;
  node.target = "_blank";
  node.rel = "noopener";
  return node;
}

function results({ questions, rows, top5, earlier, unsure, real }: Results) {
  $("real").textContent = `Real letters are harder. For ${real.first10} of ${real.questions} questions that people sent to lawyers, a paragraph the lawyer named is among the first ten. Searching for shared words alone manages ${real.words}.`;
  $("right").textContent = `Often, but far from always. For ${questions} new everyday questions, the right paragraph was among the five on the board ${top5.en} times in English and ${top5.de} times in German.`;
  $("earlier").textContent = `An earlier set of ${earlier.questions} questions gave ${earlier.en} and ${earlier.de}. That was too kind: the AI model that wrote them also wrote the everyday lines soon after. So new questions were written once the search was finished.`;
  const head = make("thead");
  const line = (cells: string[], own = false, tag: "th" | "td" = "td") => {
    const row = make("tr", "", own ? "own" : "");
    row.append(...cells.map((cell, i) => {
      const node = make(i && tag === "td" ? "td" : "th", cell);
      if (tag === "td" && !i) node.setAttribute("scope", "row");
      return node;
    }));
    return row;
  };
  head.append(line([`Among the five, of ${questions}`, "English", "German"], false, "th"));
  const body = make("tbody");
  body.append(...rows.map((r) => line([r.name, String(r.en), String(r.de)], r.own)));
  $("scores").replaceChildren(head, body);
  $("unsure").textContent = `It turned away ${unsure.away} of ${unsure.others} questions that these laws do not answer, and wrongly doubted ${unsure.of - unsure.kept} of ${unsure.of} that they do (English).`;
}

$("examples").replaceChildren(...EXAMPLES.map((text) => {
  const button = make("button", text);
  button.type = "button";
  button.onclick = () => {
    $<HTMLTextAreaElement>("question").value = text;
    ask(text);
    if (finder) document.querySelector(".hall")!.scrollIntoView({ behavior: calm.matches ? "auto" : "smooth", block: "start" });
  };
  const item = make("li");
  item.append(button);
  return item;
}));
$<HTMLFormElement>("form").onsubmit = (event) => {
  event.preventDefault();
  ask($<HTMLTextAreaElement>("question").value);
  document.querySelector(".hall")!.scrollIntoView({ behavior: calm.matches ? "auto" : "smooth", block: "nearest" });
};
$<HTMLTextAreaElement>("question").onkeydown = (event) => {
  if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
  event.preventDefault();
  if (finder) $<HTMLFormElement>("form").requestSubmit();
};

async function start() {
  try {
    await script("results");
    results(window.RESULTS);
    await script("laws");
    $("status").textContent = "Loading the language model, about 20 MB";
    await script("model");
  } catch {
    $("status").textContent = "The data did not load. Please reload the page.";
    return;
  }
  finder = new Finder(window.LAWS, window.MODEL);
  $("date").textContent = new Date(finder.data.date).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
  $("laws").replaceChildren(...Object.entries(finder.data.laws).map(([short, { page, name }]) => {
    const item = make("li");
    item.append(link(short, `https://www.gesetze-im-internet.de/${page}/`), ` ${name}`);
    return item;
  }));
  $<HTMLButtonElement>("go").disabled = false;
  $("status").textContent = "Please ask a question";
  const waiting = $<HTMLTextAreaElement>("question").value;
  if (asked || (waiting && document.activeElement !== $("question"))) ask(asked || waiting);
}
start();
