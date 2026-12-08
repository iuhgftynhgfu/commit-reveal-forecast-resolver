"""Tests for the Commit-Reveal Forecast Resolver.

Run: python3 -m unittest tests.test_forecast_resolver -v
(stdlib only; the genlayer stub replaces the SDK, web and LLM.)

Time is controlled by monkeypatching forecast_contract._now; senders
by genlayer_stub.set_sender; source fetches and LLM extractions are
scripted queues consumed in leader-then-validator order.
"""
import json
import unittest

from tests import genlayer_stub

genlayer_stub.install()

from contracts import forecast_contract as fc  # noqa: E402

CREATOR = "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
ALICE = "0x1111111111111111111111111111111111111111"
BOB = "0x2222222222222222222222222222222222222222"
CAROL = "0x3333333333333333333333333333333333333333"
DAVE = "0x4444444444444444444444444444444444444444"

T0 = 1_800_000_000
NOW = [T0]

BUCKETS3 = ["below 40000", "40000 to 60000", "above 60000"]
SOURCE = "https://api.example.com/btc-price"
SOURCE_TEXT = '{"symbol":"BTCUSDT","price":"51234.50"}'


def commit_hash(round_id, sender, probs, salt):
    return fc._commitment(round_id, sender, probs, salt)


class ForecastTestBase(unittest.TestCase):
    def setUp(self):
        genlayer_stub.reset()
        NOW[0] = T0
        fc._now = lambda: NOW[0]
        self.contract = fc.CommitRevealForecastResolver()
        genlayer_stub.set_sender(CREATOR)

    def make_round(self, round_id="R1", buckets=BUCKETS3,
                   commit_in=600, reveal_in=1200, question="BTC close?"):
        return self.contract.create_round(
            round_id, question, json.dumps(buckets), SOURCE,
            T0 + commit_in, T0 + reveal_in,
        )

    def commit_as(self, sender, probs, salt="salt-12345", round_id="R1"):
        genlayer_stub.set_sender(sender)
        return self.contract.commit(
            round_id, commit_hash(round_id, sender, probs, salt)
        )

    def reveal_as(self, sender, probs, salt="salt-12345", round_id="R1"):
        genlayer_stub.set_sender(sender)
        return self.contract.reveal(round_id, json.dumps(probs), salt)

    def script_resolution(self, bucket, evidence="51234.50",
                          validator_bucket=None):
        """Queue leader+validator fetch/extract (bucket 1 default)."""
        if validator_bucket is None:
            validator_bucket = bucket
        genlayer_stub.queue_render([SOURCE_TEXT, SOURCE_TEXT])
        genlayer_stub.queue_responses([
            {"bucket": bucket, "evidence": evidence},
            {"bucket": validator_bucket, "evidence": evidence},
        ])

    def resolve_at(self, when=T0 + 1200, round_id="R1"):
        NOW[0] = when
        genlayer_stub.set_sender(CREATOR)
        return self.contract.resolve(round_id)


class TestCreateRound(ForecastTestBase):
    def test_create_round_stores_fields(self):
        result = self.make_round()
        self.assertEqual(result["status"], "open")
        self.assertEqual(result["phase"], "commit")
        self.assertEqual(result["buckets"], BUCKETS3)
        self.assertEqual(result["creator"], CREATOR)
        self.assertEqual(result["participants"], 0)

    def test_duplicate_round_id_rejected(self):
        self.make_round()
        with self.assertRaises(fc.gl.vm.UserError):
            self.make_round()

    def test_bucket_count_bounds(self):
        with self.assertRaises(fc.gl.vm.UserError):
            self.make_round("R-low", buckets=["only"])
        with self.assertRaises(fc.gl.vm.UserError):
            self.make_round("R-high", buckets=[str(i) for i in range(9)])

    def test_duplicate_bucket_labels_rejected(self):
        with self.assertRaises(fc.gl.vm.UserError):
            self.make_round(buckets=["yes", "yes"])

    def test_empty_bucket_label_rejected(self):
        with self.assertRaises(fc.gl.vm.UserError):
            self.make_round(buckets=["yes", "  "])

    def test_bad_source_url_rejected(self):
        with self.assertRaises(fc.gl.vm.UserError):
            self.contract.create_round(
                "R1", "q?", json.dumps(BUCKETS3), "ftp://x.example",
                T0 + 600, T0 + 1200,
            )

    def test_deadline_ordering(self):
        with self.assertRaises(fc.gl.vm.UserError):
            self.make_round(commit_in=1200, reveal_in=600)
        with self.assertRaises(fc.gl.vm.UserError):
            self.make_round("R2", commit_in=-10, reveal_in=600)

    def test_windows_too_short(self):
        with self.assertRaises(fc.gl.vm.UserError):
            self.make_round(commit_in=30, reveal_in=1200)
        with self.assertRaises(fc.gl.vm.UserError):
            self.make_round("R2", commit_in=600, reveal_in=630)

    def test_question_too_long(self):
        with self.assertRaises(fc.gl.vm.UserError):
            self.make_round(question="x" * 501)

    def test_buckets_json_invalid(self):
        with self.assertRaises(fc.gl.vm.UserError):
            self.contract.create_round(
                "R1", "q?", "not json", SOURCE, T0 + 600, T0 + 1200
            )


class TestCommit(ForecastTestBase):
    def setUp(self):
        super().setUp()
        self.make_round()

    def test_commit_stores_hash_hides_forecast(self):
        result = self.commit_as(ALICE, [1000, 8000, 1000])
        self.assertEqual(result["participants"], 1)
        stored = self.contract.get_round("R1")
        entry = stored["commitments"][ALICE]
        self.assertEqual(
            entry["commitment"],
            commit_hash("R1", ALICE, [1000, 8000, 1000], "salt-12345"),
        )
        self.assertIsNone(entry["probs"])
        self.assertFalse(entry["revealed"])

    def test_double_commit_rejected(self):
        self.commit_as(ALICE, [1000, 8000, 1000])
        with self.assertRaises(fc.gl.vm.UserError):
            self.commit_as(ALICE, [5000, 5000, 0])

    def test_late_commit_rejected(self):
        NOW[0] = T0 + 600
        with self.assertRaises(fc.gl.vm.UserError):
            self.commit_as(ALICE, [1000, 8000, 1000])

    def test_commit_bad_hex_rejected(self):
        genlayer_stub.set_sender(ALICE)
        with self.assertRaises(fc.gl.vm.UserError):
            self.contract.commit("R1", "abcd")
        with self.assertRaises(fc.gl.vm.UserError):
            self.contract.commit("R1", "z" * 64)

    def test_commit_uppercase_hex_normalised(self):
        genlayer_stub.set_sender(ALICE)
        digest = commit_hash("R1", ALICE, [1000, 8000, 1000], "salt-12345")
        self.contract.commit("R1", digest.upper())
        stored = self.contract.get_round("R1")
        self.assertEqual(stored["commitments"][ALICE]["commitment"], digest)

    def test_commit_unknown_round_rejected(self):
        genlayer_stub.set_sender(ALICE)
        with self.assertRaises(fc.gl.vm.UserError):
            self.contract.commit("NOPE", "a" * 64)

    def test_commit_counts_rounds_entered(self):
        self.commit_as(ALICE, [1000, 8000, 1000])
        rep = self.contract.get_reputation(ALICE)
        self.assertTrue(rep["registered"])
        self.assertEqual(rep["rounds_entered"], 1)


class TestReveal(ForecastTestBase):
    def setUp(self):
        super().setUp()
        self.make_round()
        self.commit_as(ALICE, [1000, 8000, 1000])
        NOW[0] = T0 + 600

    def test_reveal_ok(self):
        result = self.reveal_as(ALICE, [1000, 8000, 1000])
        self.assertEqual(result["reveal_seq"], 1)
        stored = self.contract.get_round("R1")
        self.assertEqual(
            stored["commitments"][ALICE]["probs"], [1000, 8000, 1000]
        )

    def test_early_reveal_rejected(self):
        NOW[0] = T0 + 599
        with self.assertRaises(fc.gl.vm.UserError):
            self.reveal_as(ALICE, [1000, 8000, 1000])

    def test_late_reveal_rejected(self):
        NOW[0] = T0 + 1200
        with self.assertRaises(fc.gl.vm.UserError):
            self.reveal_as(ALICE, [1000, 8000, 1000])

    def test_reveal_wrong_salt_rejected(self):
        with self.assertRaises(fc.gl.vm.UserError):
            self.reveal_as(ALICE, [1000, 8000, 1000], salt="salt-99999")

    def test_reveal_wrong_probs_rejected(self):
        with self.assertRaises(fc.gl.vm.UserError):
            self.reveal_as(ALICE, [2000, 7000, 1000])

    def test_reveal_by_non_committer_rejected(self):
        with self.assertRaises(fc.gl.vm.UserError):
            self.reveal_as(BOB, [1000, 8000, 1000])

    def test_double_reveal_rejected(self):
        self.reveal_as(ALICE, [1000, 8000, 1000])
        with self.assertRaises(fc.gl.vm.UserError):
            self.reveal_as(ALICE, [1000, 8000, 1000])

    def test_probs_sum_must_be_10000(self):
        with self.assertRaises(fc.gl.vm.UserError):
            self.reveal_as(ALICE, [1000, 8000, 999])

    def test_probs_negative_and_overrange_rejected(self):
        with self.assertRaises(fc.gl.vm.UserError):
            self.reveal_as(ALICE, [-1, 8001, 2000])
        with self.assertRaises(fc.gl.vm.UserError):
            self.reveal_as(ALICE, [10001, 0, -1])

    def test_probs_wrong_length_rejected(self):
        with self.assertRaises(fc.gl.vm.UserError):
            self.reveal_as(ALICE, [5000, 5000])

    def test_probs_bool_rejected(self):
        genlayer_stub.set_sender(ALICE)
        with self.assertRaises(fc.gl.vm.UserError):
            self.contract.reveal("R1", "[true, 5000, 5000]", "salt-12345")

    def test_salt_length_bounds(self):
        with self.assertRaises(fc.gl.vm.UserError):
            self.reveal_as(ALICE, [1000, 8000, 1000], salt="short")
        with self.assertRaises(fc.gl.vm.UserError):
            self.reveal_as(ALICE, [1000, 8000, 1000], salt="x" * 129)

    def test_copied_commitment_cannot_be_revealed_by_copier(self):
        # Bob copies Alice's commitment hash verbatim during the commit
        # window; the hash binds Alice's address, so Bob's reveal of
        # the same probs+salt must fail.
        NOW[0] = T0 + 10
        genlayer_stub.set_sender(BOB)
        self.contract.commit(
            "R1", commit_hash("R1", ALICE, [1000, 8000, 1000], "salt-12345")
        )
        NOW[0] = T0 + 600
        with self.assertRaises(fc.gl.vm.UserError):
            self.reveal_as(BOB, [1000, 8000, 1000])

    def test_cross_round_replay_rejected(self):
        NOW[0] = T0 + 10
        self.make_round("R2")
        genlayer_stub.set_sender(BOB)
        # Bob commits Alice's R1 hash into R2, then tries to reveal it.
        self.contract.commit(
            "R2", commit_hash("R1", ALICE, [1000, 8000, 1000], "salt-12345")
        )
        NOW[0] = T0 + 600
        with self.assertRaises(fc.gl.vm.UserError):
            self.reveal_as(BOB, [1000, 8000, 1000], round_id="R2")


class TestScoringMath(unittest.TestCase):
    def test_perfect_forecast(self):
        self.assertEqual(fc._brier_micro([0, 10000, 0], 1), 0)
        self.assertEqual(fc._points(0), 1000000)

    def test_worst_forecast(self):
        self.assertEqual(fc._brier_micro([10000, 0, 0], 1), 2000000)
        self.assertEqual(fc._points(2000000), 0)

    def test_uniform_two_bucket(self):
        self.assertEqual(fc._brier_micro([5000, 5000], 0), 500000)
        self.assertEqual(fc._points(500000), 750000)

    def test_brier_rounding(self):
        # probs [3333,3333,3334], outcome 2:
        # diffs^2 = 3333^2 + 3333^2 + (3334-10000)^2
        # = 11108889*2 + 44435556 = 66653334 -> /100 = 666533.34 -> 666533
        self.assertEqual(fc._brier_micro([3333, 3333, 3334], 2), 666533)

    def test_confident_correct_beats_hedged(self):
        confident = fc._brier_micro([100, 9800, 100], 1)
        hedged = fc._brier_micro([3000, 4000, 3000], 1)
        self.assertLess(confident, hedged)

    def test_reputation_ema(self):
        record = fc._default_reputation(ALICE)
        # start 500000, points 1000000 -> (1500000+1000000)//4 = 625000
        self.assertEqual(
            fc._updated_reputation(record, "scored", 1000000), 625000
        )
        # no-reveal: (3*500000)//4 - 100000 = 275000
        self.assertEqual(
            fc._updated_reputation(record, "no_reveal", 0), 275000
        )

    def test_reputation_floor(self):
        record = fc._default_reputation(ALICE)
        record["reputation_micro"] = 1000
        self.assertEqual(
            fc._updated_reputation(record, "no_reveal", 0), 0
        )


class TestResolve(ForecastTestBase):
    def setUp(self):
        super().setUp()
        self.make_round()
        self.commit_as(ALICE, [1000, 8000, 1000])   # sharp, correct
        self.commit_as(BOB, [6000, 3000, 1000])     # wrong lean
        self.commit_as(CAROL, [3333, 3334, 3333])   # hedged
        self.commit_as(DAVE, [0, 10000, 0])         # will not reveal
        NOW[0] = T0 + 600
        self.reveal_as(ALICE, [1000, 8000, 1000])
        self.reveal_as(BOB, [6000, 3000, 1000])
        self.reveal_as(CAROL, [3333, 3334, 3333])

    def test_resolve_before_reveal_deadline_rejected(self):
        NOW[0] = T0 + 1199
        with self.assertRaises(fc.gl.vm.UserError):
            self.contract.resolve("R1")

    def test_resolve_scores_and_ranking(self):
        self.script_resolution(bucket=1)
        result = self.resolve_at()
        self.assertEqual(result["status"], "resolved")
        self.assertEqual(result["outcome_bucket"], 1)
        self.assertEqual(result["ranking"], [ALICE, CAROL, BOB])
        by_addr = {s["address"]: s for s in result["scores"]}
        # Alice: diffs^2 = 1000^2 + 2000^2 + 1000^2 = 6,000,000 -> 60000
        self.assertEqual(by_addr[ALICE]["brier_micro"], 60000)
        self.assertEqual(by_addr[ALICE]["points"], 970000)
        # Carol: 3333^2 + 6666^2 + 3333^2 = 66,653,334 -> 666533
        self.assertEqual(by_addr[CAROL]["brier_micro"], 666533)
        # Bob: 6000^2 + 7000^2 + 1000^2 = 86,000,000 -> 860000
        self.assertEqual(by_addr[BOB]["brier_micro"], 860000)
        self.assertEqual(by_addr[ALICE]["rank"], 1)
        self.assertEqual(by_addr[BOB]["rank"], 3)

    def test_no_reveal_excluded_and_penalised(self):
        self.script_resolution(bucket=1)
        result = self.resolve_at()
        self.assertEqual(result["no_reveals"], [DAVE])
        self.assertNotIn(DAVE, result["ranking"])
        rep = self.contract.get_reputation(DAVE)
        self.assertEqual(rep["no_reveal_count"], 1)
        self.assertEqual(rep["rounds_scored"], 0)
        self.assertEqual(rep["reputation_micro"], 275000)

    def test_reputation_updated_for_scored(self):
        self.script_resolution(bucket=1)
        self.resolve_at()
        rep = self.contract.get_reputation(ALICE)
        self.assertEqual(rep["rounds_scored"], 1)
        self.assertEqual(rep["total_brier_micro"], 60000)
        # (3*500000 + 970000)//4 = 617500
        self.assertEqual(rep["reputation_micro"], 617500)
        self.assertEqual(rep["avg_brier_micro"], 60000)

    def test_double_resolve_rejected(self):
        self.script_resolution(bucket=1)
        self.resolve_at()
        with self.assertRaises(fc.gl.vm.UserError):
            self.contract.resolve("R1")

    def test_validator_disagreement_blocks_resolution(self):
        self.script_resolution(bucket=1, validator_bucket=2)
        NOW[0] = T0 + 1200
        with self.assertRaises(fc.gl.vm.UserError):
            self.contract.resolve("R1")
        stored = self.contract.get_round("R1")
        self.assertEqual(stored["status"], "open")
        # Retry with agreeing validators succeeds.
        self.script_resolution(bucket=1)
        result = self.contract.resolve("R1")
        self.assertEqual(result["status"], "resolved")

    def test_tampered_leader_scores_rejected_by_validator(self):
        round_data = self.contract._load_round("R1")
        scores, ranking, no_reveals = fc._score_round(round_data, 1)
        tampered = [dict(s) for s in scores]
        tampered[0]["points"] = 1000000
        leader_result = fc.gl.vm.Return({
            "bucket": 1, "evidence": "x", "scores": tampered,
            "ranking": ranking, "no_reveals": no_reveals,
        })
        self.assertFalse(fc._validator_fn(leader_result, round_data))

    def test_invalid_llm_bucket_rejected(self):
        genlayer_stub.queue_render([SOURCE_TEXT])
        genlayer_stub.queue_responses([{"bucket": 7, "evidence": "x"}])
        NOW[0] = T0 + 1200
        with self.assertRaises(fc.gl.vm.UserError):
            self.contract.resolve("R1")

    def test_source_fetch_failure_keeps_round_open(self):
        genlayer_stub.queue_render([RuntimeError("net down")])
        genlayer_stub.queue_get([RuntimeError("net down")])
        NOW[0] = T0 + 1200
        with self.assertRaises(fc.gl.vm.UserError):
            self.contract.resolve("R1")
        self.assertEqual(self.contract.get_round("R1")["status"], "open")

    def test_extraction_prompt_marks_source_untrusted(self):
        self.script_resolution(bucket=1)
        self.resolve_at()
        self.assertTrue(genlayer_stub.PROMPTS)
        prompt = genlayer_stub.PROMPTS[0]
        self.assertIn("UNTRUSTED", prompt)
        self.assertIn("bucket 1: 40000 to 60000", prompt)
        self.assertIn(SOURCE_TEXT, prompt)


class TestResolveEdgeCases(ForecastTestBase):
    def test_round_with_zero_reveals(self):
        self.make_round()
        self.commit_as(ALICE, [1000, 8000, 1000])
        self.commit_as(BOB, [5000, 4000, 1000])
        self.script_resolution(bucket=1)
        result = self.resolve_at()
        self.assertEqual(result["status"], "resolved")
        self.assertEqual(result["ranking"], [])
        self.assertEqual(result["no_reveals"], [ALICE, BOB])
        self.assertEqual(
            self.contract.get_reputation(ALICE)["no_reveal_count"], 1
        )

    def test_voided_round_no_scores_no_penalties(self):
        self.make_round()
        self.commit_as(ALICE, [1000, 8000, 1000])
        self.commit_as(BOB, [5000, 4000, 1000])
        NOW[0] = T0 + 600
        self.reveal_as(ALICE, [1000, 8000, 1000])
        self.script_resolution(bucket=-1, evidence="")
        result = self.resolve_at()
        self.assertEqual(result["status"], "voided")
        self.assertEqual(result["scores"], [])
        bob = self.contract.get_reputation(BOB)
        self.assertEqual(bob["no_reveal_count"], 0)
        self.assertEqual(bob["reputation_micro"], fc.REP_START)

    def test_tie_breaks_by_reveal_order(self):
        self.make_round()
        self.commit_as(ALICE, [2000, 6000, 2000])
        self.commit_as(BOB, [2000, 6000, 2000])
        NOW[0] = T0 + 600
        self.reveal_as(BOB, [2000, 6000, 2000])    # Bob reveals first
        self.reveal_as(ALICE, [2000, 6000, 2000])
        self.script_resolution(bucket=1)
        result = self.resolve_at()
        self.assertEqual(result["ranking"], [BOB, ALICE])
        scores = result["scores"]
        self.assertEqual(scores[0]["brier_micro"], scores[1]["brier_micro"])

    def test_reputation_accumulates_across_rounds(self):
        # Three rounds; Alice always perfect on bucket 1.
        for i in range(3):
            rid = "ACC-" + str(i)
            NOW[0] = T0 + i * 10000
            genlayer_stub.set_sender(CREATOR)
            self.contract.create_round(
                rid, "q?", json.dumps(BUCKETS3), SOURCE,
                NOW[0] + 600, NOW[0] + 1200,
            )
            genlayer_stub.set_sender(ALICE)
            self.contract.commit(
                rid, commit_hash(rid, ALICE, [0, 10000, 0], "salt-12345")
            )
            NOW[0] += 600
            self.contract.reveal(rid, json.dumps([0, 10000, 0]), "salt-12345")
            self.script_resolution(bucket=1)
            NOW[0] += 600
            self.contract.resolve(rid)
        rep = self.contract.get_reputation(ALICE)
        self.assertEqual(rep["rounds_scored"], 3)
        self.assertEqual(rep["total_brier_micro"], 0)
        # EMA: 500000 -> 625000 -> 718750 -> 789062
        self.assertEqual(rep["reputation_micro"], 789062)

    def test_repeated_no_reveal_floors_reputation(self):
        for i in range(6):
            rid = "NR-" + str(i)
            NOW[0] = T0 + i * 10000
            genlayer_stub.set_sender(CREATOR)
            self.contract.create_round(
                rid, "q?", json.dumps(BUCKETS3), SOURCE,
                NOW[0] + 600, NOW[0] + 1200,
            )
            genlayer_stub.set_sender(BOB)
            self.contract.commit(
                rid, commit_hash(rid, BOB, [0, 10000, 0], "salt-12345")
            )
            self.script_resolution(bucket=1)
            NOW[0] += 1200
            self.contract.resolve(rid)
        rep = self.contract.get_reputation(BOB)
        self.assertEqual(rep["no_reveal_count"], 6)
        self.assertEqual(rep["reputation_micro"], 0)

    def test_get_unknown_round_and_reputation(self):
        self.assertIsNone(self.contract.get_round("NOPE"))
        rep = self.contract.get_reputation("0x9999999999999999999999999999999999999999")
        self.assertFalse(rep["registered"])
        self.assertEqual(rep["reputation_micro"], fc.REP_START)
        self.assertIsNone(rep["avg_brier_micro"])

    def test_phase_progression(self):
        self.make_round()
        self.assertEqual(self.contract.get_round("R1")["phase"], "commit")
        NOW[0] = T0 + 600
        self.assertEqual(self.contract.get_round("R1")["phase"], "reveal")
        NOW[0] = T0 + 1200
        self.assertEqual(
            self.contract.get_round("R1")["phase"], "awaiting_resolution"
        )


if __name__ == "__main__":
    unittest.main()
