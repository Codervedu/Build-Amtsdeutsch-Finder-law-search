# Amtsdeutsch Finder

Ask in everyday English or German and find the paragraph of German law that fits, with its source.

**[Try it in the browser](https://codervedu.github.io/Build-Amtsdeutsch-Finder-law-search/)**: your question never leaves the page.

![Someone asks how much notice they have to give to move out. A waiting-room board calls § 573c BGB and shows the law beside it](docs/demo.gif)

```bash
git clone https://github.com/Codervedu/Build-Amtsdeutsch-Finder-law-search && cd Build-Amtsdeutsch-Finder-law-search
node web/src/cli.ts "How much notice do I have to give when I want to move out of my flat?" --count 1
```

```
§ 573c BGB  Fristen der ordentlichen Kündigung (Periods for ordinary termination)
  In everyday words: notice period for a flat, how many months
  (1) Die Kündigung ist spätestens am dritten Werktag eines Kalendermonats zum Ablauf des übernächsten Monats zulässig. Die Kündigungsfrist für den Vermieter verlängert sich nach fünf und acht Jahren seit der Überlassung des Wohnraums um jeweils drei Monate.
  https://www.gesetze-im-internet.de/bgb/__573c.html

Text of 2026-12-25. Information, not legal advice.
```

It needs Node.js 22.18 or later and nothing else: no installation, no key, no server.

## Who this helps

Newcomers, students and small firms who have a simple question and meet a wall of official German. In a [survey of 15,232 immigrants](https://iab-forum.de/en/?p=49695) by the Institute for Employment Research (IAB), 32% of those who had left Germany again named burdensome bureaucracy as a reason. For residence permits, 29% criticised how clear the process was.

This project does not make the bureaucracy smaller. It shortens the way from "Can they do that?" to the paragraph that settles it.

**One example.** A tenant wants to leave a flat and types the question above. The first result is § 573c of the Civil Code (BGB), "Fristen der ordentlichen Kündigung". Its first paragraph says that notice given by the third working day of a month ends the contract at the end of the month after next. In other words, notice given by 3 March ends the contract on 31 May. The German word for moving out appears nowhere in that text.

**One failure.** "Can I be fired while I am pregnant?" finds the right law, the Maternity Protection Act (MuSchG), but the ban on dismissal in § 17 comes only seventh, below paragraphs about pay and overtime. Read the neighbours of a result, too.

## Results

The page shows five sections per question. How often is the right one among them?

| 40 new everyday questions | English | German |
|---|---|---|
| Shared words only (BM25) | 13 | 7 |
| Language model as downloaded | 15 | 19 |
| After training, plus shared words | 16 | 18 |
| **The same, plus everyday lines: the page** | **25** | **27** |

It is the first result for 15 of 40 in English and 16 in German. So this is a good way to start looking, and a bad way to be sure.

**Why these are the second set of questions.** The first test had 63 questions and gave 55 (English) and 51 (German) among the first five. Then a handful of other questions, typed to try the page, failed too often to believe it. The same AI model had written the test questions and, soon after, the everyday lines of step 4, so both used similar words. It then wrote 40 new questions once the search was finished. They were scored once, and the search was not changed afterwards. All numbers of both sets are in [`results/`](results).

**Real letters to lawyers** are the only questions here that no AI wrote. They are long, and the answer counted as right is whatever the lawyer happened to cite. Of 500 that the training never saw, a cited section is among the first ten for 160 (32%). Shared words alone find 74 (15%), the downloaded model 98 (20%).

**Questions the laws do not answer.** The page turned away 12 of 20 in English and 15 of 20 in German. It also doubted 4 (English) and 10 (German) of the 63 that they do answer, although it still shows the closest sections.

What helped most were not the training runs but 908 short lines in everyday words. Training helped mainly with the real letters.

## How it works

1. **Collect.** 32 federal laws about living, working, staying, learning and trading in Germany are cut into 3,990 sections and 11,294 passages. ([`finder/laws.py`](finder/laws.py))
2. **Turn text into meaning.** A small language model with 4 layers turns a text into 384 numbers. Texts that mean the same get similar numbers, also across languages.
3. **Teach it the gap between people and laws.** Nobody writes "ordentliche Kündigung" when they want to move out. The model practises on 16,603 real questions that people asked lawyers online, each with the sections the lawyer named. For English, 5,000 of them were translated by machine, and so were the titles and first sentences of all sections. Training on long letters made short questions a little worse, so the page uses a mixture: 60% trained weights, 40% original. ([`finder/train.py`](finder/train.py))
4. **Add everyday lines.** For 908 sections that seemed to matter most in daily life, an AI model (Claude) wrote one line in plain English and German, such as "when a landlord may end the contract, own use". The search reads them like one more passage. ([`plain/sections.txt`](plain/sections.txt))
5. **Search.** The question is compared with every passage. A section is as good as its best passage, plus a small bonus for shared words. ([`finder/search.py`](finder/search.py))
6. **Know when to stop.** If the best passage is less alike than a limit chosen on the practice questions, the page says that these laws probably do not answer the question.
7. **Fit it in a web page.** Dropping word pieces of other languages and storing small whole numbers shrinks the model from 212 MB to 26 MB. ([`finder/small.py`](finder/small.py))

No answer is generated. Many legal assistants write one and may invent a paragraph; this search can only show paragraphs that exist, though it can show the wrong one.

The page uses no AI library. [`web/src/model.ts`](web/src/model.ts) is a complete transformer in about 200 lines of plain TypeScript, and a test checks that it gives the same numbers as PyTorch.

## Try this next

1. Ask ten questions from your own life. For each one it misses, improve the line of the right section in `plain/sections.txt`, or add one, and run the practice test again.
2. Add a law: the traffic rules (StVO) are one line in `LAWS` in [`finder/laws.py`](finder/laws.py). Which questions that used to be turned away should now find an answer?
3. The search looks at each section alone. Laws point to each other ("§ 573c Abs. 1 gilt entsprechend"). Collect these links and show them beside a result.

## Limits

- Information, not legal advice. It finds a text; it does not apply it to your case. Exceptions often stand in another section or in court decisions.
- Only these 32 federal laws, as of 25 December 2026. Tax, traffic, social insurance, criminal law and all state law are missing. Annexes are left out.
- The written test questions, the sections counted as right and the everyday lines come from an AI model and were not checked by a lawyer. Forty questions are few: a few more or fewer hits can be luck.
- The other 3,082 sections have no everyday line and are harder to find. All written test questions are about sections that have one.
- The real questions are only about the Civil Code (BGB). For the other 31 laws the model learned from titles and first sentences alone.
- Some of the lawyers' answers are older than the current law.
- English titles come from a translation program. Some are wrong: "Ausschluss der Auseinandersetzung" (no division of an estate) became "Exclusion of the dispute".
- The first visit downloads about 25 MB.

## Run everything yourself

```bash
pip install -r requirements.txt
python -m finder.laws                  # collects the laws
python -m finder.translate             # about 10 minutes on four cores
python -m finder.train                 # about 12 minutes
python -m finder.small                 # makes the model for the web page
python -m finder.evaluate practice base-bare base tuned shipped-bare shipped
python -m finder.evaluate test base-bare base shipped-bare shipped
python -m finder.evaluate fresh base-bare base shipped-bare shipped
python -m finder.export                # writes the data for the web page
python tools/shared_case.py            # the numbers TypeScript is tested against
pip install pytest && python -m pytest
cd web && npm ci && npm run build && npm test
```

Other versions of PyTorch and other processors round differently, so expect small differences from the numbers above.

## Similar projects

- [WoStehtDas](https://www.lto.de/recht/hintergruende/h/wostehtdas-webapp-finden-bundesgesetze-syndikus-anwalt) answers questions in German from over 4,000 federal laws and ordinances, using large language models on a server.
- [Lawbster](https://planit-tech.github.io/lawbster-mcp/en/) connects AI assistants to German and European law and court decisions.

Both cover far more law. This one is small enough to read, runs without a server, takes English questions, and publishes how often it is wrong.

## Sources and licences

- Code: [MIT](LICENSE).
- Laws: [gesetze-im-internet.de](https://www.gesetze-im-internet.de), collected by [kmein/gesetze](https://github.com/kmein/gesetze). German laws are not protected by copyright ([section 5 of the Copyright Act](https://www.gesetze-im-internet.de/urhg/__5.html)).
- Real questions: [GerLayQA](https://huggingface.co/datasets/ViolaCamille/GerLayQA) from [Büttner and Habernal, 2024](https://aclanthology.org/2024.eacl-long.122), marked Apache 2.0. They are downloaded for training and testing and not included here.
- Model: trained further from [bekko-embedding-v1-a8m](https://huggingface.co/hotchpotch/bekko-embedding-v1-a8m) by hotchpotch, MIT.
- Translation: [opus-mt-de-en](https://huggingface.co/Helsinki-NLP/opus-mt-de-en) by Helsinki-NLP, Apache 2.0.
- Word stems: [Snowball](https://snowballstem.org), [BSD](web/src/stem/LICENSE).
- Fonts: Doto and Public Sans, [SIL Open Font License](docs/fonts/OFL.txt).

This is a private learning project. It has no connection to any authority.
