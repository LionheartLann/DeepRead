from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from server.store import Store


class BookListingTest(unittest.TestCase):
    def test_counts_follow_each_question_through_failure_and_retry(self):
        with TemporaryDirectory() as directory:
            store = Store(Path(directory))
            store.submit(dict(id="first", thread_id="highlight", question="Explain",
                              selection=dict(book_id="book", anchor="p1", quote="Sample")))
            store.claim()
            store.finish("first", result={"answer": "First answer"})
            store.submit(dict(id="next", thread_id="highlight", parent_id="first", question="Why?"))

            def summary():
                listing = store.listing()
                item, = listing["threads"]
                self.assertEqual(item["seq"], listing["cursor"])
                return item["turn_counts"]

            self.assertEqual(summary(), dict(done=1, pending=1, running=0, error=0))
            store.claim()
            self.assertEqual(summary(), dict(done=1, pending=0, running=1, error=0))
            store.finish("next", error="Unavailable")
            self.assertEqual(summary(), dict(done=1, pending=0, running=0, error=1))
            store.retry("next")
            self.assertEqual(summary(), dict(done=1, pending=1, running=0, error=0))
            store.delete("highlight")
            self.assertEqual(store.listing()["threads"], [])
