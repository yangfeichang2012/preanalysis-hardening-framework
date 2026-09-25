"""Digest helpers and tracked-tree enumeration.

Two of these behaviours caused real false reports during development and are
pinned here for that reason: a manifest written as ``./a/b`` must compare equal
to the walked path ``a/b``, and the walk must be sorted so that a report does
not depend on filesystem enumeration order.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
import unittest

from pahf.digest import (
    digest_map,
    is_sha256_hex,
    normalise_relpath,
    parse_sha256sums,
    sha256_bytes,
    sha256_file,
    tree_digest,
    walk_tracked,
)
from pahf.errors import PackageError


def _touch(root, rel, payload=b"x\n"):
    full = os.path.join(root, rel)
    os.makedirs(os.path.dirname(os.path.abspath(full)), exist_ok=True)
    with open(full, "wb") as handle:
        handle.write(payload)
    return full


class NormalisationTests(unittest.TestCase):
    def test_leading_dot_slash_is_removed(self):
        self.assertEqual(normalise_relpath("./a/b.txt"), "a/b.txt")
        self.assertEqual(normalise_relpath("././a/b.txt"), "a/b.txt")

    def test_backslashes_become_forward_slashes(self):
        self.assertEqual(normalise_relpath("a\\b\\c.txt"), "a/b/c.txt")

    def test_redundant_segments_are_collapsed(self):
        self.assertEqual(normalise_relpath("a/./b//c.txt"), "a/b/c.txt")

    def test_surrounding_whitespace_is_ignored(self):
        self.assertEqual(normalise_relpath("  a/b.txt \n"), "a/b.txt")

    def test_a_manifest_style_path_equals_a_walked_path(self):
        self.assertEqual(normalise_relpath("./preflight/x.csv"), normalise_relpath("preflight/x.csv"))


class DigestTests(unittest.TestCase):
    def test_sha256_bytes_matches_hashlib(self):
        self.assertEqual(sha256_bytes(b"abc"), hashlib.sha256(b"abc").hexdigest())

    def test_sha256_file_matches_hashlib(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = _touch(scratch, "a.bin", b"0123456789" * 10000)
            with open(path, "rb") as handle:
                expected = hashlib.sha256(handle.read()).hexdigest()
            self.assertEqual(sha256_file(path), expected)

    def test_is_sha256_hex(self):
        self.assertTrue(is_sha256_hex("a" * 64))
        self.assertFalse(is_sha256_hex("A" * 64))
        self.assertFalse(is_sha256_hex("a" * 63))
        self.assertFalse(is_sha256_hex("g" * 64))


class ManifestParsingTests(unittest.TestCase):
    def test_two_space_separated_entries(self):
        text = "%s  a.txt\n%s  b/c.txt\n" % ("a" * 64, "b" * 64)
        self.assertEqual(
            parse_sha256sums(text), [("a" * 64, "a.txt"), ("b" * 64, "b/c.txt")]
        )

    def test_comments_and_blank_lines_are_ignored(self):
        text = "# header\n\n%s  a.txt\n\n" % ("a" * 64)
        self.assertEqual(parse_sha256sums(text), [("a" * 64, "a.txt")])

    def test_binary_marker_is_stripped(self):
        text = "%s *a.txt\n" % ("a" * 64)
        self.assertEqual(parse_sha256sums(text), [("a" * 64, "a.txt")])

    def test_dot_slash_paths_are_normalised(self):
        text = "%s  ./a/b.txt\n" % ("a" * 64)
        self.assertEqual(parse_sha256sums(text), [("a" * 64, "a/b.txt")])

    def test_upper_case_digest_is_lowered(self):
        text = "%s  a.txt\n" % ("A" * 64)
        self.assertEqual(parse_sha256sums(text), [("a" * 64, "a.txt")])

    def test_order_is_preserved_so_duplicates_can_be_reported(self):
        text = "%s  b.txt\n%s  a.txt\n" % ("a" * 64, "b" * 64)
        self.assertEqual([rel for _digest, rel in parse_sha256sums(text)], ["b.txt", "a.txt"])

    def test_a_line_without_a_path_is_an_error(self):
        with self.assertRaises(PackageError) as caught:
            parse_sha256sums("%s\n" % ("a" * 64), source="M")
        self.assertIn("M line 1", str(caught.exception))

    def test_a_line_that_does_not_begin_with_a_digest_is_an_error(self):
        with self.assertRaises(PackageError) as caught:
            parse_sha256sums("notadigest  a.txt\n", source="M")
        self.assertIn("hex SHA-256", str(caught.exception))

    def test_the_reported_line_number_is_the_physical_line(self):
        text = "# comment\n\n%s  a.txt\nnotadigest  b.txt\n" % ("a" * 64)
        with self.assertRaises(PackageError) as caught:
            parse_sha256sums(text, source="M")
        self.assertIn("M line 4", str(caught.exception))


class WalkTests(unittest.TestCase):
    def test_result_is_sorted(self):
        with tempfile.TemporaryDirectory() as scratch:
            for rel in ("z.txt", "a.txt", "m/b.txt", "m/a.txt"):
                _touch(scratch, rel)
            self.assertEqual(walk_tracked(scratch), ["a.txt", "m/a.txt", "m/b.txt", "z.txt"])

    def test_excluded_directories_are_pruned_at_any_depth(self):
        with tempfile.TemporaryDirectory() as scratch:
            _touch(scratch, "a.txt")
            _touch(scratch, "__pycache__/x.txt")
            _touch(scratch, "deep/nested/__pycache__/y.txt")
            self.assertEqual(walk_tracked(scratch, ("__pycache__",)), ["a.txt"])

    def test_excluded_suffixes_are_dropped(self):
        with tempfile.TemporaryDirectory() as scratch:
            _touch(scratch, "a.txt")
            _touch(scratch, "a.pyc")
            self.assertEqual(walk_tracked(scratch, (), (".pyc",)), ["a.txt"])

    def test_excluded_paths_accept_a_dot_slash_form(self):
        with tempfile.TemporaryDirectory() as scratch:
            _touch(scratch, "a.txt")
            _touch(scratch, "SEAL.json")
            self.assertEqual(walk_tracked(scratch, (), (), ("./SEAL.json",)), ["a.txt"])

    def test_symlinks_are_not_tracked(self):
        with tempfile.TemporaryDirectory() as scratch:
            _touch(scratch, "a.txt")
            try:
                os.symlink(os.path.join(scratch, "a.txt"), os.path.join(scratch, "link.txt"))
            except (OSError, NotImplementedError):  # pragma: no cover
                self.skipTest("this filesystem does not support symbolic links")
            self.assertEqual(walk_tracked(scratch), ["a.txt"])


class TreeDigestTests(unittest.TestCase):
    def test_identical_trees_have_identical_digests(self):
        with tempfile.TemporaryDirectory() as one, tempfile.TemporaryDirectory() as two:
            for root in (one, two):
                _touch(root, "a.txt", b"same\n")
                _touch(root, "d/b.txt", b"also same\n")
            self.assertEqual(tree_digest(one), tree_digest(two))

    def test_a_content_change_changes_the_digest(self):
        with tempfile.TemporaryDirectory() as scratch:
            _touch(scratch, "a.txt", b"before\n")
            before = tree_digest(scratch)
            _touch(scratch, "a.txt", b"after\n")
            self.assertNotEqual(before, tree_digest(scratch))

    def test_a_rename_changes_the_digest(self):
        with tempfile.TemporaryDirectory() as scratch:
            _touch(scratch, "a.txt", b"same\n")
            before = tree_digest(scratch)
            os.rename(os.path.join(scratch, "a.txt"), os.path.join(scratch, "b.txt"))
            self.assertNotEqual(before, tree_digest(scratch))

    def test_a_modification_time_change_does_not_change_the_digest(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = _touch(scratch, "a.txt", b"same\n")
            before = tree_digest(scratch)
            os.utime(path, (1000000000, 1000000000))
            self.assertEqual(before, tree_digest(scratch))

    def test_excluded_files_do_not_affect_the_digest(self):
        with tempfile.TemporaryDirectory() as scratch:
            _touch(scratch, "a.txt", b"same\n")
            before = tree_digest(scratch, exclude_suffixes=(".pyc",))
            _touch(scratch, "junk.pyc", b"\x00")
            self.assertEqual(before, tree_digest(scratch, exclude_suffixes=(".pyc",)))


class DigestMapTests(unittest.TestCase):
    def test_absent_paths_are_omitted_rather_than_guessed(self):
        with tempfile.TemporaryDirectory() as scratch:
            _touch(scratch, "a.txt", b"x\n")
            mapping = digest_map(scratch, ["a.txt", "missing.txt"])
            self.assertEqual(list(mapping), ["a.txt"])
            self.assertEqual(mapping["a.txt"], sha256_bytes(b"x\n"))


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
