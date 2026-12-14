# VoiceLex Dictionary Importer

This build-time tool converts the pinned FreeDict `eng-zho` TEI release into
the read-only SQLite database bundled by VoiceLex. It uses only the Python
standard library. The iOS app never parses TEI, CSV, or JSON at runtime.

## Rebuild

1. Download the source archive and its `.sha512` file from the URL in
   `source_manifest.json`.
2. Verify the archive with `shasum -a 512 -c`.
3. Extract `eng-zho/eng-zho.tei`.
4. Run:

```sh
python3 Tools/DictionaryImporter/import_dictionary.py \
  --source /path/to/eng-zho.tei \
  --manifest Tools/DictionaryImporter/source_manifest.json \
  --output VoiceLex/Resources/VoiceLexDictionary.sqlite3
```

The importer rejects a source whose TEI SHA-256 or entry count differs from
the pinned manifest. It merges duplicate part-of-speech entries, drops the 20
source senses with empty Chinese translations, keeps source order within
common and proper-noun sense groups while placing common senses first,
preserves pronunciation order, and adds conservative regular plus curated
irregular forms.

An optional tab-separated `rank<TAB>word` file can populate frequency ranks.
The selected FreeDict release does not contain frequency data, so the bundled
database intentionally leaves ranks null instead of inventing misleading
values.

## Tests

```sh
python3 -m unittest discover \
  -s Tools/DictionaryImporter/tests \
  -p 'test_*.py'
```

The generated database and any adaptation of the FreeDict content remain
under CC BY-SA 3.0. See `docs/DictionaryDataAudit.md`.
