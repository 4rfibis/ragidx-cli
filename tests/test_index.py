import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

from ragidx.index import build_index, search, tokenize

class TokenizeTest(unittest.TestCase):
    def test_lowercases_and_splits_punctuation(self):
        self.assertEqual(tokenize('SQLite, notes!'), ['sqlite', 'notes'])

class IndexTest(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)
        self.notes = self.root / 'notes'
        self.notes.mkdir()
        (self.notes / 'alpha.md').write_text('# SQLite Notes\n\nSQLite keeps local notes searchable.', encoding='utf-8')
        (self.notes / 'beta.txt').write_text('Python keyword index over plain text notes.', encoding='utf-8')
        self.db = self.root / 'idx.db'
        self.count = build_index(self.notes, self.db)

    def tearDown(self):
        self.tempdir.cleanup()

    def test_build_counts_documents(self):
        self.assertEqual(self.count, 2)

    def test_search_returns_ranked_hits(self):
        hits = search(self.db, 'sqlite notes', top_k=5)
        self.assertTrue(hits)
        self.assertEqual(hits[0].path, 'alpha.md')
        self.assertGreater(hits[0].score, 0)
        self.assertIn('SQLite', hits[0].snippet)

    def test_search_respects_top_k(self):
        hits = search(self.db, 'notes', top_k=1)
        self.assertEqual(len(hits), 1)

    def test_empty_query_returns_no_hits(self):
        self.assertEqual(search(self.db, '!!!', top_k=5), [])

    def test_missing_database_is_created(self):
        db = self.root / 'fresh.db'
        count = build_index(self.notes, db)
        self.assertEqual(count, 2)
        self.assertTrue(db.exists())

if __name__ == '__main__':
    unittest.main()
