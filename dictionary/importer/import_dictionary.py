#!/usr/bin/env python3
"""Build VoiceLex's read-only SQLite dictionary from a FreeDict TEI source."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import tempfile
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, Iterator, List, Optional, Sequence, Set, Tuple


SCHEMA_VERSION = 1
APPLICATION_ID = int.from_bytes(b"VLXD", byteorder="big")
TEI_NAMESPACE = "http://www.tei-c.org/ns/1.0"
TEI = f"{{{TEI_NAMESPACE}}}"
ASCII_WORD = re.compile(r"^[A-Za-z]+$")
DOUBLE_FINAL_CONSONANT_WORDS = {
    "admit",
    "ban",
    "beg",
    "begin",
    "chat",
    "clap",
    "commit",
    "control",
    "cut",
    "dim",
    "drop",
    "fat",
    "fit",
    "flat",
    "grab",
    "get",
    "hug",
    "hit",
    "jog",
    "let",
    "mad",
    "nod",
    "occur",
    "omit",
    "permit",
    "plan",
    "prefer",
    "put",
    "red",
    "refer",
    "regret",
    "rob",
    "run",
    "sad",
    "shop",
    "skip",
    "slim",
    "slip",
    "sit",
    "stop",
    "submit",
    "swim",
    "tap",
    "thin",
    "trap",
    "trim",
    "trip",
    "wet",
    "win",
    "wrap",
}

PARTS_OF_SPEECH = {
    "adj": "adjective",
    "adv": "adverb",
    "article": "article",
    "conjunction": "conjunction",
    "determiner": "determiner",
    "interjection": "interjection",
    "n": "noun",
    "numeral": "numeral",
    "particle": "particle",
    "phraseologicalUnit": "phrase",
    "pn": "proper noun",
    "postposition": "postposition",
    "prefix": "prefix",
    "preposition": "preposition",
    "pronoun": "pronoun",
    "proverb": "proverb",
    "suffix": "suffix",
    "symbol": "symbol",
    "v": "verb",
}

# These are grammatical facts, not copied dictionary definitions. Headwords still win
# over generated forms, so an independently defined word such as "saw" keeps its entry.
IRREGULAR_FORMS: Dict[str, Sequence[str]] = {
    "be": ("am", "are", "been", "being", "is", "was", "were"),
    "begin": ("began", "begun"),
    "break": ("broke", "broken"),
    "bring": ("brought",),
    "build": ("built",),
    "buy": ("bought",),
    "catch": ("caught",),
    "child": ("children",),
    "choose": ("chose", "chosen"),
    "come": ("came",),
    "cut": ("cut",),
    "do": ("did", "does", "done"),
    "drink": ("drank", "drunk"),
    "drive": ("drove", "driven"),
    "eat": ("ate", "eaten"),
    "fall": ("fell", "fallen"),
    "feel": ("felt",),
    "find": ("found",),
    "fly": ("flew", "flown"),
    "foot": ("feet",),
    "get": ("got", "gotten"),
    "give": ("gave", "given"),
    "go": ("gone", "went"),
    "goose": ("geese",),
    "grow": ("grew", "grown"),
    "have": ("had", "has"),
    "hear": ("heard",),
    "hit": ("hit",),
    "keep": ("kept",),
    "knife": ("knives",),
    "know": ("knew", "known"),
    "lay": ("laid",),
    "lead": ("led",),
    "leave": ("left",),
    "leaf": ("leaves",),
    "let": ("let",),
    "lie": ("lain", "lay"),
    "lose": ("lost",),
    "life": ("lives",),
    "loaf": ("loaves",),
    "make": ("made",),
    "man": ("men",),
    "meet": ("met",),
    "mouse": ("mice",),
    "pay": ("paid",),
    "person": ("people",),
    "put": ("put",),
    "read": ("read",),
    "ride": ("ridden", "rode"),
    "ring": ("rang", "rung"),
    "rise": ("risen", "rose"),
    "run": ("ran",),
    "say": ("said",),
    "self": ("selves",),
    "see": ("saw", "seen"),
    "send": ("sent",),
    "sing": ("sang", "sung"),
    "sit": ("sat",),
    "sleep": ("slept",),
    "shelf": ("shelves",),
    "speak": ("spoke", "spoken"),
    "spend": ("spent",),
    "stand": ("stood",),
    "swim": ("swam", "swum"),
    "take": ("taken", "took"),
    "teach": ("taught",),
    "tell": ("told",),
    "think": ("thought",),
    "thief": ("thieves",),
    "throw": ("threw", "thrown"),
    "tooth": ("teeth",),
    "understand": ("understood",),
    "wear": ("wore", "worn"),
    "win": ("won",),
    "woman": ("women",),
    "wife": ("wives",),
    "wolf": ("wolves",),
    "write": ("written", "wrote"),
}

IRREGULAR_NOUN_HEADWORDS = {
    "child",
    "foot",
    "goose",
    "knife",
    "leaf",
    "life",
    "loaf",
    "man",
    "mouse",
    "person",
    "self",
    "shelf",
    "thief",
    "tooth",
    "wife",
    "wolf",
    "woman",
}

IRREGULAR_VERB_HEADWORDS = {
    "be",
    "begin",
    "break",
    "bring",
    "build",
    "buy",
    "catch",
    "choose",
    "come",
    "cut",
    "do",
    "drink",
    "drive",
    "eat",
    "fall",
    "feel",
    "find",
    "fly",
    "get",
    "give",
    "go",
    "grow",
    "have",
    "hear",
    "hit",
    "keep",
    "know",
    "lay",
    "lead",
    "leave",
    "let",
    "lie",
    "lose",
    "make",
    "meet",
    "pay",
    "put",
    "read",
    "ride",
    "ring",
    "rise",
    "run",
    "say",
    "see",
    "send",
    "sing",
    "sit",
    "sleep",
    "speak",
    "spend",
    "stand",
    "swim",
    "take",
    "teach",
    "tell",
    "think",
    "throw",
    "understand",
    "wear",
    "win",
    "write",
}

IRREGULAR_THIRD_PERSON_HEADWORDS = {"be", "do", "have"}


@dataclass(frozen=True)
class SourceSense:
    part_of_speech: str
    english_gloss: str
    chinese_gloss: str


@dataclass
class SourceEntry:
    headword: str
    normalized_headword: str
    source_order: int
    pronunciations: List[str] = field(default_factory=list)
    senses: List[SourceSense] = field(default_factory=list)
    parts_of_speech: Set[str] = field(default_factory=set)
    frequency_rank: Optional[int] = None


@dataclass(frozen=True)
class ImportStatistics:
    source_entries: int
    usable_source_entries: int
    imported_headwords: int
    imported_senses: int
    imported_pronunciations: int
    imported_forms: int
    skipped_empty_translation_senses: int
    frequency_ranked_headwords: int

    def as_dict(self) -> Dict[str, int]:
        return {
            "frequency_ranked_headwords": self.frequency_ranked_headwords,
            "imported_forms": self.imported_forms,
            "imported_headwords": self.imported_headwords,
            "imported_pronunciations": self.imported_pronunciations,
            "imported_senses": self.imported_senses,
            "skipped_empty_translation_senses": self.skipped_empty_translation_senses,
            "source_entries": self.source_entries,
            "usable_source_entries": self.usable_source_entries,
        }


def normalized_text(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).split())


def normalized_word(value: str) -> str:
    return normalized_text(value).casefold()


def element_text(element: ET.Element) -> str:
    return normalized_text("".join(element.itertext()))


def unique_preserving_order(values: Iterable[str]) -> List[str]:
    seen: Set[str] = set()
    result: List[str] = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def common_senses_first(senses: Sequence[SourceSense]) -> List[SourceSense]:
    """Keep source order while placing proper-name readings after common ones."""
    return sorted(
        senses,
        key=lambda sense: sense.part_of_speech.casefold() == "proper noun",
    )


def parse_tei(source_path: Path) -> Tuple[List[SourceEntry], Dict[str, int]]:
    entries_by_headword: Dict[str, SourceEntry] = {}
    source_entries = 0
    usable_source_entries = 0
    skipped_empty_translation_senses = 0

    for _, element in ET.iterparse(source_path, events=("end",)):
        if element.tag != f"{TEI}entry":
            continue

        source_entries += 1
        headword = normalized_text(
            element.findtext(f"./{TEI}form/{TEI}orth") or ""
        )
        key = normalized_word(headword)
        raw_part_of_speech = normalized_text(
            element.findtext(f"./{TEI}gramGrp/{TEI}pos") or "unknown"
        )
        part_of_speech = PARTS_OF_SPEECH.get(
            raw_part_of_speech, raw_part_of_speech or "unknown"
        )
        parsed_senses: List[SourceSense] = []

        for sense in element.findall(f"./{TEI}sense"):
            chinese_gloss = "；".join(
                unique_preserving_order(
                    element_text(quote)
                    for quote in sense.findall(
                        f"./{TEI}cit[@type='trans']/{TEI}quote"
                    )
                )
            )
            if not chinese_gloss:
                skipped_empty_translation_senses += 1
                continue

            definitions = unique_preserving_order(
                element_text(definition)
                for definition in sense.findall(f"./{TEI}sense/{TEI}def")
            )
            parsed_senses.append(
                SourceSense(
                    part_of_speech=part_of_speech,
                    english_gloss="; ".join(definitions),
                    chinese_gloss=chinese_gloss,
                )
            )

        if not key or not parsed_senses:
            element.clear()
            continue

        usable_source_entries += 1
        pronunciations = unique_preserving_order(
            element_text(pronunciation)
            for pronunciation in element.findall(f"./{TEI}form/{TEI}pron")
        )

        entry = entries_by_headword.get(key)
        if entry is None:
            entry = SourceEntry(
                headword=headword,
                normalized_headword=key,
                source_order=source_entries,
            )
            entries_by_headword[key] = entry

        entry.parts_of_speech.add(part_of_speech)
        entry.pronunciations = unique_preserving_order(
            [*entry.pronunciations, *pronunciations]
        )
        existing_senses = set(entry.senses)
        for parsed_sense in parsed_senses:
            if parsed_sense not in existing_senses:
                entry.senses.append(parsed_sense)
                existing_senses.add(parsed_sense)

        element.clear()

    entries = sorted(
        entries_by_headword.values(), key=lambda entry: entry.normalized_headword
    )
    for entry in entries:
        entry.senses = common_senses_first(entry.senses)
    return entries, {
        "source_entries": source_entries,
        "usable_source_entries": usable_source_entries,
        "skipped_empty_translation_senses": skipped_empty_translation_senses,
    }


def doubled_final_consonant(word: str) -> bool:
    return word in DOUBLE_FINAL_CONSONANT_WORDS


def noun_forms(word: str) -> Iterator[Tuple[str, str]]:
    if word.endswith(("s", "x", "z", "ch", "sh")):
        yield word + "es", "plural"
    elif len(word) > 1 and word.endswith("y") and word[-2] not in "aeiou":
        yield word[:-1] + "ies", "plural"
    else:
        yield word + "s", "plural"


def verb_forms(word: str) -> Iterator[Tuple[str, str]]:
    if word not in IRREGULAR_THIRD_PERSON_HEADWORDS:
        if word.endswith(("s", "x", "z", "ch", "sh", "o")):
            yield word + "es", "third-person singular"
        elif len(word) > 1 and word.endswith("y") and word[-2] not in "aeiou":
            yield word[:-1] + "ies", "third-person singular"
        else:
            yield word + "s", "third-person singular"

    if word.endswith("e"):
        if word not in IRREGULAR_VERB_HEADWORDS:
            yield word + "d", "past"
        if word != "be":
            if word.endswith("ee"):
                yield word + "ing", "present participle"
            else:
                yield word[:-1] + "ing", "present participle"
    elif len(word) > 1 and word.endswith("y") and word[-2] not in "aeiou":
        if word not in IRREGULAR_VERB_HEADWORDS:
            yield word[:-1] + "ied", "past"
        yield word + "ing", "present participle"
    elif doubled_final_consonant(word):
        if word not in IRREGULAR_VERB_HEADWORDS:
            yield word + word[-1] + "ed", "past"
        yield word + word[-1] + "ing", "present participle"
    else:
        if word not in IRREGULAR_VERB_HEADWORDS:
            yield word + "ed", "past"
        if word != "be":
            yield word + "ing", "present participle"


def adjective_forms(word: str) -> Iterator[Tuple[str, str]]:
    if len(word) > 2 and word.endswith("y") and word[-2] not in "aeiou":
        yield word[:-1] + "ier", "comparative"
        yield word[:-1] + "iest", "superlative"
    elif len(word) <= 6 and doubled_final_consonant(word):
        yield word + word[-1] + "er", "comparative"
        yield word + word[-1] + "est", "superlative"
    elif len(word) <= 6 and word.endswith("e"):
        yield word + "r", "comparative"
        yield word + "st", "superlative"
    elif len(word) <= 6:
        yield word + "er", "comparative"
        yield word + "est", "superlative"


def generated_forms(entry: SourceEntry) -> Iterator[Tuple[str, str]]:
    word = entry.normalized_headword
    if not ASCII_WORD.fullmatch(word):
        return

    if (
        "noun" in entry.parts_of_speech
        and word not in IRREGULAR_NOUN_HEADWORDS
    ):
        yield from noun_forms(word)
    if "verb" in entry.parts_of_speech:
        yield from verb_forms(word)
    if "adjective" in entry.parts_of_speech:
        yield from adjective_forms(word)
    for form in IRREGULAR_FORMS.get(word, ()):
        yield form, "irregular"


def load_frequency_ranks(path: Optional[Path]) -> Dict[str, int]:
    if path is None:
        return {}

    ranks: Dict[str, int] = {}
    for line_number, raw_line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) != 2:
            raise ValueError(
                f"{path}:{line_number}: expected rank<TAB>word"
            )
        rank = int(fields[0])
        word = normalized_word(fields[1])
        if rank < 1 or not word:
            raise ValueError(f"{path}:{line_number}: invalid frequency rank")
        ranks.setdefault(word, rank)
    return ranks


def create_schema(database: sqlite3.Connection) -> None:
    database.executescript(
        f"""
        PRAGMA application_id = {APPLICATION_ID};
        PRAGMA user_version = {SCHEMA_VERSION};

        CREATE TABLE metadata (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        ) WITHOUT ROWID;

        CREATE TABLE entries (
            id INTEGER PRIMARY KEY,
            headword TEXT NOT NULL,
            normalized_headword TEXT NOT NULL UNIQUE,
            frequency_rank INTEGER,
            source_order INTEGER NOT NULL,
            CHECK (length(headword) > 0),
            CHECK (frequency_rank IS NULL OR frequency_rank > 0)
        );

        CREATE TABLE pronunciations (
            entry_id INTEGER NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
            position INTEGER NOT NULL,
            ipa TEXT NOT NULL,
            PRIMARY KEY (entry_id, position)
        ) WITHOUT ROWID;

        CREATE TABLE senses (
            entry_id INTEGER NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
            position INTEGER NOT NULL,
            part_of_speech TEXT NOT NULL,
            english_gloss TEXT NOT NULL,
            chinese_gloss TEXT NOT NULL,
            PRIMARY KEY (entry_id, position),
            CHECK (length(chinese_gloss) > 0)
        ) WITHOUT ROWID;

        CREATE TABLE forms (
            normalized_form TEXT PRIMARY KEY,
            form TEXT NOT NULL,
            entry_id INTEGER NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
            kind TEXT NOT NULL
        ) WITHOUT ROWID;

        CREATE INDEX entries_prefix_idx
            ON entries(normalized_headword, frequency_rank);
        CREATE INDEX forms_entry_idx ON forms(entry_id);
        """
    )


def build_database(
    entries: Sequence[SourceEntry],
    output_path: Path,
    manifest: Dict[str, object],
    parse_statistics: Dict[str, int],
    frequency_ranks: Optional[Dict[str, int]] = None,
) -> ImportStatistics:
    frequency_ranks = frequency_ranks or {}
    for entry in entries:
        entry.frequency_rank = frequency_ranks.get(entry.normalized_headword)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_file = tempfile.NamedTemporaryFile(
        prefix=output_path.name + ".",
        suffix=".tmp",
        dir=output_path.parent,
        delete=False,
    )
    temporary_path = Path(temporary_file.name)
    temporary_file.close()

    imported_forms = 0
    try:
        database = sqlite3.connect(str(temporary_path))
        database.execute("PRAGMA page_size = 4096")
        database.execute("PRAGMA journal_mode = OFF")
        database.execute("PRAGMA synchronous = OFF")
        database.execute("PRAGMA temp_store = MEMORY")
        database.execute("PRAGMA foreign_keys = ON")
        create_schema(database)

        entry_ids: Dict[str, int] = {}
        for entry_id, entry in enumerate(entries, start=1):
            entry_ids[entry.normalized_headword] = entry_id
            database.execute(
                """
                INSERT INTO entries(
                    id, headword, normalized_headword, frequency_rank, source_order
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    entry_id,
                    entry.headword,
                    entry.normalized_headword,
                    entry.frequency_rank,
                    entry.source_order,
                ),
            )
            database.executemany(
                """
                INSERT INTO pronunciations(entry_id, position, ipa)
                VALUES (?, ?, ?)
                """,
                (
                    (entry_id, position, pronunciation)
                    for position, pronunciation in enumerate(entry.pronunciations)
                ),
            )
            database.executemany(
                """
                INSERT INTO senses(
                    entry_id, position, part_of_speech, english_gloss, chinese_gloss
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    (
                        entry_id,
                        position,
                        sense.part_of_speech,
                        sense.english_gloss,
                        sense.chinese_gloss,
                    )
                    for position, sense in enumerate(entry.senses)
                ),
            )

        headword_keys = set(entry_ids)
        claimed_forms: Set[str] = set()
        for entry in sorted(entries, key=lambda item: item.source_order):
            entry_id = entry_ids[entry.normalized_headword]
            for form, kind in generated_forms(entry):
                normalized_form = normalized_word(form)
                if (
                    not normalized_form
                    or normalized_form == entry.normalized_headword
                    or normalized_form in headword_keys
                    or normalized_form in claimed_forms
                ):
                    continue
                database.execute(
                    """
                    INSERT INTO forms(normalized_form, form, entry_id, kind)
                    VALUES (?, ?, ?, ?)
                    """,
                    (normalized_form, form, entry_id, kind),
                )
                claimed_forms.add(normalized_form)
                imported_forms += 1

        statistics = ImportStatistics(
            source_entries=parse_statistics["source_entries"],
            usable_source_entries=parse_statistics["usable_source_entries"],
            imported_headwords=len(entries),
            imported_senses=sum(len(entry.senses) for entry in entries),
            imported_pronunciations=sum(
                len(entry.pronunciations) for entry in entries
            ),
            imported_forms=imported_forms,
            skipped_empty_translation_senses=parse_statistics[
                "skipped_empty_translation_senses"
            ],
            frequency_ranked_headwords=sum(
                entry.frequency_rank is not None for entry in entries
            ),
        )
        metadata = {
            "archive_sha512": str(manifest["archive_sha512"]),
            "content_license": str(manifest["license_name"]),
            "database_schema_version": str(SCHEMA_VERSION),
            "frequency_ranked_headwords": str(
                statistics.frequency_ranked_headwords
            ),
            "imported_forms": str(statistics.imported_forms),
            "imported_headwords": str(statistics.imported_headwords),
            "imported_senses": str(statistics.imported_senses),
            "license_url": str(manifest["license_url"]),
            "source_download_url": str(manifest["download_url"]),
            "source_edition": str(manifest["edition"]),
            "source_name": str(manifest["name"]),
            "sense_ordering": "common-parts-before-proper-noun-stable",
            "tei_sha256": str(manifest["tei_sha256"]),
        }
        database.executemany(
            "INSERT INTO metadata(key, value) VALUES (?, ?)",
            sorted(metadata.items()),
        )
        database.commit()

        foreign_key_errors = database.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()
        if foreign_key_errors:
            raise RuntimeError(f"foreign key errors: {foreign_key_errors}")
        quick_check = database.execute("PRAGMA quick_check").fetchone()
        if quick_check != ("ok",):
            raise RuntimeError(f"SQLite quick_check failed: {quick_check}")
        database.execute("VACUUM")
        database.close()

        temporary_path.replace(output_path)
        return statistics
    except BaseException:
        temporary_path.unlink(missing_ok=True)
        raise


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--frequency-ranks", type=Path)
    arguments = parser.parse_args()

    manifest = json.loads(arguments.manifest.read_text(encoding="utf-8"))
    actual_source_hash = sha256(arguments.source)
    if actual_source_hash != manifest["tei_sha256"]:
        raise SystemExit(
            "TEI SHA-256 mismatch: "
            f"expected {manifest['tei_sha256']}, got {actual_source_hash}"
        )

    entries, parse_statistics = parse_tei(arguments.source)
    expected_source_entries = int(manifest["source_entry_count"])
    if parse_statistics["source_entries"] != expected_source_entries:
        raise SystemExit(
            "source entry count mismatch: "
            f"expected {expected_source_entries}, "
            f"got {parse_statistics['source_entries']}"
        )

    statistics = build_database(
        entries=entries,
        output_path=arguments.output,
        manifest=manifest,
        parse_statistics=parse_statistics,
        frequency_ranks=load_frequency_ranks(arguments.frequency_ranks),
    )
    result = statistics.as_dict()
    result["database_sha256"] = sha256(arguments.output)
    result["output"] = str(arguments.output)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
