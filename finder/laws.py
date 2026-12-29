"""Collect the chosen laws and cut them into sections (§) and passages.

    python -m finder.laws        # downloads about 6 MB once, then prints what was found
"""
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

CACHE = Path("cache")
# One fixed state of github.com/kmein/gesetze, so that everybody gets the same text.
REVISION = "d8b65bf36dd3f69fd9db1f4b2094749e0428fee1"
SOURCE = f"https://raw.githubusercontent.com/kmein/gesetze/{REVISION}/laws/"
# Short name: file, address at gesetze-im-internet.de, name in English
LAWS = {
    "BGB": ("BGB-BJNR001950896", "bgb", "Civil Code"),
    "AufenthG": ("AufenthG-BJNR195010004", "aufenthg_2004", "Residence Act"),
    "AufenthV": ("AufenthV-BJNR294510004", "aufenthv", "Residence Ordinance"),
    "BeschV": ("BeschV-BJNR149910013", "beschv_2013", "Employment Ordinance for foreigners"),
    "FreizügG/EU": ("FreizügG_EU-BJNR198600004", "freiz_gg_eu_2004", "Freedom of Movement Act/EU"),
    "StAG": ("StAG-BJNR005830913", "stag", "Nationality Act"),
    "IntV": ("IntV-BJNR337000004", "intv", "Integration Course Ordinance"),
    "BMG": ("BMG-BJNR108410013", "bmg", "Federal Registration Act"),
    "BetrKV": ("BetrKV-BJNR234700003", "betrkv", "Running Costs Ordinance"),
    "HeizkostenV": ("HeizkostenV-BJNR002610981", "heizkostenv", "Heating Costs Ordinance"),
    "WoVermRG": ("WoVermRG-BJNR017470971", "wovermrg", "Flat Agency Act"),
    "WoGG": ("WoGG-BJNR185610008", "wogg", "Housing Benefit Act"),
    "KSchG": ("KSchG-BJNR004990951", "kschg", "Protection against Dismissal Act"),
    "ArbZG": ("ArbZG-BJNR117100994", "arbzg", "Working Hours Act"),
    "BUrlG": ("BUrlG-BJNR000020963", "burlg", "Federal Leave Act"),
    "EntgFG": ("EntgFG-BJNR106500994", "entgfg", "Continued Pay Act"),
    "MuSchG": ("MuSchG-BJNR122810017", "muschg_2018", "Maternity Protection Act"),
    "BEEG": ("BEEG-BJNR274810006", "beeg", "Parental Allowance and Parental Leave Act"),
    "MiLoG": ("MiLoG-BJNR134810014", "milog", "Minimum Wage Act"),
    "MiLoV5": ("MiLoV5-BJNR10C0A0025", "milov5", "Fifth Minimum Wage Ordinance"),
    "TzBfG": ("TzBfG-BJNR196610000", "tzbfg", "Part-Time and Fixed-Term Employment Act"),
    "NachwG": ("NachwG-BJNR094610995", "nachwg", "Written Working Conditions Act"),
    "AGG": ("AGG-BJNR189710006", "agg", "Equal Treatment Act"),
    "JArbSchG": ("JArbSchG-BJNR009650976", "jarbschg", "Youth Employment Protection Act"),
    "PflegeZG": ("PflegeZG-BJNR089600008", "pflegezg", "Care Leave Act"),
    "BBiG": ("BBiG-BJNR093110005", "bbig_2005", "Vocational Training Act"),
    "BAföG": ("BAföG-BJNR014090971", "baf_g", "Student Grants and Loans Act"),
    "BKGG": ("BKGG-BJNR137800995", "bkgg_1996", "Federal Child Benefit Act"),
    "GewO": ("GewO-BJNR002450869", "gewo", "Trade Regulation Act"),
    "HwO": ("HwO-BJNR014110953", "hwo", "Crafts Act"),
    "PAngV": ("PAngV-BJNR492110021", "pangv_2022", "Price Display Ordinance"),
    "UWG": ("UWG-BJNR141400004", "uwg_2004", "Unfair Competition Act"),
}
# What a part of the BGB is about, in plain words: first section, English, German. The source leaves the chapter headings out.
CHAPTERS = [
    (1, "people, names and where they live", "Personen, Name und Wohnsitz"),
    (21, "clubs and associations", "Vereine"),
    (80, "foundations", "Stiftungen"),
    (90, "things and animals", "Sachen und Tiere"),
    (104, "being able to make a contract, children and contracts", "Geschäftsfähigkeit, Kinder und Verträge"),
    (116, "mistakes, cheating and threats when agreeing to something", "Irrtum, Täuschung, Drohung, Form von Erklärungen"),
    (145, "making a contract", "Vertrag schließen"),
    (164, "acting for someone else", "Vollmacht und Vertretung"),
    (186, "deadlines and dates", "Fristen und Termine"),
    (194, "claims that are too old", "Verjährung"),
    (226, "self-defence and self-help", "Notwehr und Selbsthilfe"),
    (232, "securities", "Sicherheitsleistung"),
    (241, "duties in a contract, damages and late payment", "Pflichten, Schadensersatz und Verzug"),
    (305, "small print", "Allgemeine Geschäftsbedingungen, Kleingedrucktes"),
    (311, "contracts in general", "Verträge allgemein"),
    (312, "buying online or at the door as a consumer", "Verbraucherverträge, Online-Kauf, Haustürgeschäft"),
    (313, "changing or leaving a contract", "Anpassung und Ende von Verträgen"),
    (320, "contracts where both sides owe something, withdrawal", "Gegenseitiger Vertrag, Rücktritt"),
    (327, "digital products, apps and streaming", "Digitale Produkte, Apps, Streaming"),
    (328, "contracts for others, penalties and withdrawal", "Vertrag für Dritte, Vertragsstrafe, Rücktritt"),
    (355, "sending back and cancelling as a consumer", "Widerruf durch Verbraucher"),
    (362, "how debts end", "Erfüllung, Aufrechnung, Erlass"),
    (398, "passing on claims and debts", "Abtretung und Schuldübernahme"),
    (420, "several people who owe or are owed", "Mehrere Schuldner und Gläubiger"),
    (433, "buying and selling, faulty goods", "Kauf, mangelhafte Ware"),
    (481, "timeshare holidays", "Teilzeit-Wohnrechte"),
    (488, "loans and credit", "Darlehen und Kredit"),
    (516, "gifts", "Schenkung"),
    (535, "renting", "Miete"),
    (549, "renting a home", "Wohnung mieten, Mietwohnung"),
    (578, "renting land, shops and other things", "Miete von Grundstücken und Räumen"),
    (581, "leases of land and farms", "Pacht"),
    (598, "lending things for free", "Leihe"),
    (607, "lending goods", "Sachdarlehen"),
    (611, "work contracts, jobs and dismissal", "Arbeitsvertrag, Dienstvertrag, Kündigung"),
    (630, "doctors and patients", "Behandlungsvertrag, Arzt und Patient"),
    (631, "repairs, building work and craftsmen", "Werkvertrag, Handwerker, Bauen"),
    (651, "package holidays and trips", "Pauschalreise"),
    (652, "estate agents and brokers", "Makler"),
    (657, "rewards and prizes", "Auslobung, Gewinnzusage"),
    (662, "doing something for someone else", "Auftrag, Geschäftsbesorgung"),
    (675, "bank accounts, payments and cards", "Bank, Überweisung, Karte"),
    (677, "helping without being asked", "Geschäftsführung ohne Auftrag"),
    (688, "keeping things for others, hotels", "Verwahrung, Gastwirt"),
    (705, "business partnerships", "Gesellschaft"),
    (741, "owning something together", "Gemeinschaft"),
    (759, "annuities, betting and guarantees for others", "Leibrente, Wette, Bürgschaft, Vergleich"),
    (793, "bearer bonds", "Inhaberschuldverschreibung"),
    (812, "money or things received by mistake", "Ungerechtfertigte Bereicherung"),
    (823, "damage and injuries, who pays", "Schadensersatz, unerlaubte Handlung"),
    (854, "possession", "Besitz"),
    (873, "land and the land register", "Grundstück und Grundbuch"),
    (903, "owning land, neighbours", "Eigentum, Nachbarn"),
    (925, "getting ownership, lost and found", "Eigentum erwerben, Fund"),
    (985, "getting your property back", "Herausgabe des Eigentums"),
    (1008, "shared ownership and rights over land", "Miteigentum, Rechte an Grundstücken"),
    (1113, "mortgages", "Hypothek und Grundschuld"),
    (1204, "pawning", "Pfandrecht"),
    (1297, "engagement and marriage", "Verlobung und Ehe"),
    (1363, "money and property in marriage", "Güterrecht der Ehe"),
    (1564, "divorce", "Scheidung"),
    (1569, "money after divorce", "Unterhalt nach der Scheidung, Versorgungsausgleich"),
    (1589, "family, mother and father", "Verwandtschaft, Vaterschaft"),
    (1601, "maintenance for children and relatives", "Unterhalt für Kinder und Verwandte"),
    (1616, "children: names, custody and contact", "Kind, Name, Sorgerecht, Umgang"),
    (1741, "adoption", "Adoption"),
    (1773, "guardians for children", "Vormundschaft"),
    (1814, "legal carers for adults", "Betreuung Erwachsener"),
    (1888, "carers for certain matters", "Pflegschaft"),
    (1922, "inheritance", "Erbe"),
    (1942, "accepting or refusing an inheritance, debts of the dead", "Erbe annehmen oder ausschlagen, Schulden"),
    (2064, "wills", "Testament"),
    (2274, "inheritance contracts", "Erbvertrag"),
    (2303, "compulsory share for close family", "Pflichtteil"),
    (2339, "losing the right to inherit, certificate of inheritance", "Erbunwürdigkeit, Erbschein"),
]
LONGEST = 110  # words in one passage


@dataclass
class Section:
    law: str
    number: str  # "573c"
    title: str
    text: str  # paragraphs separated by line breaks
    passages: list[str] = field(default_factory=list)

    @property
    def id(self) -> str:
        return f"{self.law} {self.number}"

    @property
    def name(self) -> str:
        return f"§ {self.number} {self.law}"


def download(law: str) -> str:
    path = CACHE / "laws" / f"{law.replace('/', '_')}.md"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(SOURCE + urllib.parse.quote(LAWS[law][0]) + ".md") as answer:
            path.write_bytes(answer.read())
    return path.read_text()


def clean(body: str) -> str:
    """Drop editors' notes and table frames, keep one line per paragraph or list item."""
    body = re.sub(r"\(\+\+\+.*?\+\+\+\)", "", body, flags=re.S)
    lines = []
    for line in body.splitlines():
        line = line.replace("\\", "").replace("**", "").replace(" ", " ").strip()
        if line.startswith("|"):
            line = " ".join(cell.strip() for cell in line.strip("|").split("|")).strip()
        if line and not re.fullmatch(r"[-=: +|]+", line):
            lines.append(re.sub(r"\s+", " ", line))
    return "\n".join(lines)


def cut(text: str) -> list[str]:
    """One passage per numbered paragraph. Long ones are cut between their lines, or between sentences."""
    out = []
    for part in re.split(r"\n(?=\(\d+[a-z]*\) )", text):
        now = ""
        for line in part.split("\n"):
            pieces = [line] if len(line.split()) <= LONGEST else re.split(r"(?<=[a-zäöüß][.;]) (?=[A-ZÄÖÜ])", line)
            for n, piece in enumerate(pieces):
                if now and len(now.split()) + len(piece.split()) > LONGEST:
                    out.append(now)
                    now = piece
                else:
                    now += (("\n", " ")[n > 0] if now else "") + piece
        out.append(now)
    return out


def parse(law: str, source: str) -> list[Section]:
    out = []
    for block in re.split(r"^#+ ", source, flags=re.M)[1:]:
        head, _, body = block.partition("\n")
        match = re.match(r"§ (\d+[a-z]*)(?: – (.*))?$", head.strip())
        text = clean(body)
        if not match or not text or re.match(r"\(?(weggefallen|aufgehoben)", text) or re.match(r"\(?(weggefallen|aufgehoben)", match[2] or ""):
            continue
        out.append(Section(law, match[1], re.sub(r"\s*\*\)|\\", "", match[2] or "").strip(), text, cut(text)))
    return out


def load() -> list[Section]:
    sections = [s for law in LAWS for s in parse(law, download(law))]
    assert len({s.id for s in sections}) == len(sections), "a section appears twice"
    return sections


def topic(section: Section, german: bool = False) -> str:
    """What the section is about: the chapter of the BGB, or nothing for the small laws, which are about one thing."""
    if section.law != "BGB":
        return ""
    number = 611 if section.number == "630" else int(re.match(r"\d+", section.number)[0])  # § 630 is about jobs, § 630a and later about doctors
    return next(row[1 + german] for row in reversed(CHAPTERS) if row[0] <= number)


def plain() -> dict[str, tuple[str, str]]:
    """The lines of plain/sections.txt: what a section is about in everyday English and German."""
    out, law = {}, ""
    for line in Path("plain/sections.txt").read_text().splitlines():
        if line.startswith("["):
            law = line.strip("[]")
        elif line and not line.startswith("#"):
            number, en, de = line.split("|")
            out[f"{law} {number}"] = (en, de)
    return out


if __name__ == "__main__":
    all_sections = load()
    for law in LAWS:
        own = [s for s in all_sections if s.law == law]
        print(f"{law:12} {len(own):5} sections {sum(len(s.passages) for s in own):6} passages")
    print(f"{'all':12} {len(all_sections):5} sections {sum(len(s.passages) for s in all_sections):6} passages")
