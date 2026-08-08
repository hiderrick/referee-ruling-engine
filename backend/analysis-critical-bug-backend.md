The fact-extractor/evaluator is already built
Your handoff describes building "an LLM-first JSON fact extractor + rule evaluator with strict citation validation." That's not a to-do — it's already in app/ruling.py:

_extract_play_facts() — LLM converts the raw prompt into a PlayFacts pydantic model (app/schemas.py:33) with exactly the fields you listed: action, actor, timing, location, possession_control, contact_type, exceptions.
_evaluate_structured_ruling() — evaluates those facts against retrieved chunks, forced to cite source_urls verbatim.
_validate_generated() — hard-rejects any ruling that isn't Insufficient information but lacks a valid citation from retrieved, or that lists missing_information.
So fix.md in your repo (which reads like an earlier draft of this same plan) is stale — it tells you to create app/models.py and build this from scratch. Don't follow it; the schema already lives in app/schemas.py and the extractor/evaluator already exist.

What's actually still wrong
generate_ruling() only takes that LLM path when OPENAI_API_KEY is set and ENABLE_LLM_RULINGS isn't false. When it does run, the result still gets passed through _apply_deterministic_guardrail(), which calls the 615-line _deterministic_mvp_ruling() and can override the LLM's answer. When the LLM path is off (which is how your entire local test suite runs — tests/test_app_mvp.py sets ENABLE_LLM_RULINGS=false in setUp), the deterministic keyword function is the whole ruling engine.
I reproduced the brittleness directly, same underlying fact pattern (gather → two steps → shoot), three phrasings, no LLM key:


"A player gathers the ball and takes two steps before shooting."
  -> Legal (matches keyword patterns)

"The ball-handler picks up his dribble, hops once, then hops again and releases a jump shot."
  -> Insufficient information  (top retrieved rule was 12, not 10 — retrieval missed it too)

"A player scoops up the ball off the floor, takes a step with each foot, and lets go a shot attempt."
  -> Insufficient information
Two of three go to "Under Review" for a scenario that's clearly legal. Note the second one isn't just a ruling-logic miss — retrieval itself surfaced the wrong rule (12 instead of 10), so even a perfect evaluator couldn't have cited the right chunk. Fixing the evaluator alone won't fix this; retrieval quality is part of the same bug.

The Local/Postgres drift is real, not hypothetical
Both stores use the same _domain_query_flags() for which rule gets boosted, but the actual scoring math has diverged:
LocalRuleStorePostgresRuleStoreblend0.50·vector + 0.40·keyword + boost0.65·vector + 0.35·LEAST(keyword, 1.0)traveling boost0.90.95double-dribble boost1.11.15out-of-bounds0.8 + extra 0.35 if rule 80.95, no rule‑8 bonus at all
That out-of-bounds rule‑8 bonus exists in LocalRuleStore._domain_boost (retrieval.py:56-57) and has no equivalent in the Postgres CTE. So a local test can pass on retrieval ranking while Railway ranks the same chunk lower — exactly the failure mode you flagged in your notes, and it's already sitting in the code today, not just a risk.

Recommended priority order
Fix retrieval parity first — it's upstream of everything else. Pull the weights (0.9/1.1/0.8/0.35/... and the 0.5/0.4 vs 0.65/0.35 blend) into one shared constants module both retrieve() implementations read from, and add a test that runs the same fixture questions through both stores and asserts they rank the same top rule_number. Right now nothing catches this drift.
Demote the deterministic function, don't delete it. It currently plays two roles at once: sole ruling generator (no-LLM path) and post-hoc veto (_apply_deterministic_guardrail). Those want different sizes. Keep a small set of hard invariant checks for the guardrail role; stop routing all of local/CI through the full 615-line version as if it were the primary engine — that's what's baking in the exact phrasing brittleness you're trying to get rid of.
Extend test coverage to actually exercise the LLM path with a real key (even just in a manual/optional CI job with a cheap model). Right now 100% of your committed test suite runs through the keyword path (ENABLE_LLM_RULINGS=false in setUp), so the structured extractor+evaluator — the thing meant to fix this — has zero coverage against real paraphrasing.
Cheap but high-value: tag the response with why it returned "Insufficient information" — retrieval score < 0.08 gate, missing citation in _validate_generated, or deterministic fallback returning None. Right now all three collapse into the same "Under Review" stamp, which will make debugging future cases like the one above much slower than it needs to be.