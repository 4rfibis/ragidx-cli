# ragidx-cli

ragidx-cli builds a SQLite keyword index over Markdown and text notes. It ranks documents with a small TF-IDF score and returns the top-k matches with short snippets.

```sh
python -m ragidx build notes/ --db idx.db
python -m ragidx query "sqlite notes" --db idx.db --top-k 5
```

Add `--json` to the query command for machine-readable output. Run the tests with `python -m unittest discover -s tests`.
