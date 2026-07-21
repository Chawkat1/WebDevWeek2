"""Phase 7 -- Evaluate

Scores the full pipeline (Phase 5 retrieve + Phase 6 generate) against a
hand-curated golden set using DeepEval's RAG metrics: Contextual Recall,
Contextual Precision, Contextual Relevancy (retriever quality) and
Faithfulness, Answer Relevancy (generator quality). This is also where the
Phase 2.6 reranking toggle finally gets decided -- run once with reranking
off (current state) and once with it added, compare metrics, keep whichever
wins. Reranking is NOT implemented yet; that only happens if/when this
evaluation shows a real gap reranking could close.

Judge model defaults to local (2026-07-16, deliberate): this project's
whole premise is local models / no API keys / no data leaving the machine,
and DeepEval defaults to OpenAI as its judge unless told otherwise. Wraps
Qwen3 4B via Ollama (deepeval.models.OllamaModel, a built-in class -- no
custom DeepEvalBaseLLM subclass needed), reusing Phase 6's OLLAMA_HOST/
OLLAMA_MODEL (same host-detection fix; plain "localhost" doesn't reach
Ollama from WSL on this network -- see phase6_generate/generate.py's
_default_ollama_host()). Caveat worth remembering: using the SAME model as
both generator and judge risks the judge sharing the generator's blind
spots -- accepted here as the practical tradeoff for staying fully local,
not a methodological ideal. Revisit if metric scores look suspiciously
generous.

**Gemini judge opt-in (2026-07-16)**: the local Qwen3 4B judge kept hitting
timeouts even after sequential execution + generous per-attempt/per-task
overrides -- a 4B model doing multi-step judge reasoning (statement
extraction, verdict generation, etc.) per metric is genuinely slow on this
hardware. If GOOGLE_API_KEY is set (via .env, gitignored -- see
.env.example), _judge_model() switches to Gemini instead. This is a
deliberate, scoped exception to "no data leaves the machine": retrieved
chunks + generated answers get sent to Google's API for judging. The
actual RAG pipeline (Phases 1-6) is unaffected either way -- this only
changes who grades the answers, not how they're produced. Falls back to
the local Ollama judge automatically if the key isn't set.

deepeval is installed but NOT declared in pyproject.toml/uv.lock (same
bypass pattern as pylate -- `uv pip install deepeval` into .venv directly).
A future `uv sync` will silently remove it; reinstall if `import deepeval`
starts failing.

Golden set (data/golden_set.json) is hand-curated, 6 examples covering 6
distinct query types end to end (exact lookup, safeguard-by-number,
conceptual/broad, partial evidence, out-of-scope, procedural -- see that
file for the reasoning per type). Each entry's expected_output is
human-written; actual_output and retrieval_context are populated at run
time by actually calling Phase 5/6, never hardcoded. NOT yet expanded via
DeepEval's Synthesizer (generate_goldens_from_docs) -- deliberately started
small per the "start small, expand later" plan; synthetic goldens still
need human review before being trusted as ground truth if/when added.

Not every golden gets every metric: entries carry an "exclude_metrics" list
(see golden_set.json). Two real cases, found from the FIRST full run's
actual scores, not guessed upfront:
  - out_of_scope (GDPR): excludes all three retrieval metrics (Recall,
    Precision, Relevancy) -- they all assume retrieved context should be
    relevant to the input, which isn't true for a correctly-functioning
    refusal (it retrieves only its best, still-irrelevant guesses by
    design). Confirmed clean 2/2 pass once excluded.
  - partial_evidence (biometric): excludes ONLY Contextual Recall. The
    first attempt only special-cased out_of_scope, but the real run showed
    partial_evidence hits the exact same Recall failure (0.00) for the same
    reason -- its expected_output contains an absence-claim sentence
    ("the corpus does not contain...") with no positive chunk to trace to.
    Unlike out_of_scope, Precision and Relevancy stayed IN for this type,
    because they scored meaningfully (0.70 / non-zero) and genuinely
    evaluate whether the best-available fallback evidence was retrieved and
    ranked well -- excluding them would have thrown away a real signal.
Results are reported per query type, not as one blended pass rate, so a
single refusal-type query doesn't make a working system look broken -- see
_print_category_summary().

Thresholds (deliberately higher than DeepEval's 0.5 default, since this is
a policy-document RAG system, not a casual chatbot): Faithfulness >=0.7,
Contextual Recall >=0.7 (recall misses are this project's known failure
mode -- see the 6.4 case), Answer Relevancy >=0.7, Contextual Precision/
Relevancy >=0.5 (left lower initially; Precision specifically is what
reranking would be expected to improve, so a lower bar here now makes
sense given reranking isn't implemented yet).

Run directly from a WSL terminal, with Weaviate running/populated and
Ollama running on Windows (same prerequisites as Phases 5-6):

    uv run --no-sync python phase7_evaluate/evaluate.py
"""
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()  # picks up GOOGLE_API_KEY from .env if present (gitignored -- see .env.example)

# Qwen3 4B as a local judge is much slower per call than the cloud APIs DeepEval's default
# timeouts assume -- confirmed 2026-07-16, hit TimeoutError/RetryError at the default ~88s
# per-attempt limit even with run_async=False. Must be set before deepeval reads them
# (env vars, not constructor args -- there's no per-call timeout parameter on the metrics
# themselves), so this sits above the deepeval import.
os.environ.setdefault("DEEPEVAL_PER_ATTEMPT_TIMEOUT_SECONDS_OVERRIDE", "600")
os.environ.setdefault("DEEPEVAL_PER_TASK_TIMEOUT_SECONDS_OVERRIDE", "900")

import weaviate
from deepeval import evaluate as deepeval_evaluate
from deepeval.evaluate import AsyncConfig
from deepeval.metrics import (
    AnswerRelevancyMetric,
    ContextualPrecisionMetric,
    ContextualRecallMetric,
    ContextualRelevancyMetric,
    FaithfulnessMetric,
)
from deepeval.models import GeminiModel, OllamaModel
from deepeval.test_case import LLMTestCase

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from phase6_generate.generate import OLLAMA_HOST, OLLAMA_MODEL, generate
from phase5_retrieve.retrieve import retrieve

GOLDEN_SET_PATH = Path(__file__).resolve().parent.parent / "data" / "golden_set.json"

THRESHOLDS = {
    "faithfulness": 0.7,
    "contextual_recall": 0.7,
    "answer_relevancy": 0.7,
    "contextual_precision": 0.5,
    "contextual_relevancy": 0.5,
}

# Trimmed back down to 2 (2026-07-17): running fully local end-to-end (Ollama as both
# generator and judge, per user's explicit "everything should be local" call) reproduces
# the same slow-judge conditions that caused timeouts even at raised 600s/900s overrides
# the first time this was tried (2026-07-16) -- see module docstring. Restore to
# list(THRESHOLDS) if judging with Gemini again.
ACTIVE_METRICS = ["faithfulness", "contextual_recall"]


GEMINI_MODEL = "gemini-2.5-flash"  # faster + more generous free tier than -pro, plenty for judging


def _judge_model():
    """
    Gemini if GOOGLE_API_KEY is set (via .env -- see module docstring for why
    this is a deliberate, scoped exception to staying fully local), else the
    local Qwen3 4B via Ollama.
    """
    if os.environ.get("GOOGLE_API_KEY"):
        print(f"Using Gemini ({GEMINI_MODEL}) as the judge model.")
        return GeminiModel(model=GEMINI_MODEL)
    print(f"Using local Qwen3 4B via Ollama ({OLLAMA_HOST}) as the judge model.")
    return OllamaModel(model=OLLAMA_MODEL, base_url=OLLAMA_HOST)


def _build_test_cases(
    client: weaviate.WeaviateClient, golden_set: list[dict], top_k: int = 5
) -> list[tuple[LLMTestCase, frozenset[str], str]]:
    """
    Runs the actual pipeline (Phase 5 retrieve + Phase 6 generate) for each
    golden's input -- actual_output and retrieval_context are never
    hardcoded, only expected_output is (human-written, in golden_set.json).
    Each test case is paired with its applicable metric names (ACTIVE_METRICS
    minus that golden's "exclude_metrics" list -- see golden_set.json) and
    its "type" (for the per-category report in evaluate_pipeline()).
    """
    test_cases = []
    for golden in golden_set:
        query = golden["input"]
        response = retrieve(client, query, top_k=top_k)
        retrieval_context = [obj.properties.get("text", "") for obj in response.objects]
        actual_output = generate(client, query, top_k=top_k)
        test_case = LLMTestCase(
            input=query,
            actual_output=actual_output,
            expected_output=golden["expected_output"],
            retrieval_context=retrieval_context,
        )
        excluded = set(golden.get("exclude_metrics", []))
        applicable = frozenset(name for name in ACTIVE_METRICS if name not in excluded)
        test_cases.append((test_case, applicable, golden["type"]))
    return test_cases


def evaluate_pipeline(client: weaviate.WeaviateClient) -> None:
    golden_set = json.loads(GOLDEN_SET_PATH.read_text(encoding="utf-8"))
    print(f"Loaded {len(golden_set)} golden examples from {GOLDEN_SET_PATH}")
    print("Running Phase 5 retrieve + Phase 6 generate for each (this calls the LLM twice per "
          "example: once to generate the answer, once per metric for judging) ...\n")

    test_cases = _build_test_cases(client, golden_set)
    type_by_query = {golden["input"]: golden["type"] for golden in golden_set}

    judge = _judge_model()
    all_metrics = {
        "faithfulness": FaithfulnessMetric(threshold=THRESHOLDS["faithfulness"], model=judge, include_reason=True),
        "contextual_recall": ContextualRecallMetric(threshold=THRESHOLDS["contextual_recall"], model=judge, include_reason=True),
        "contextual_precision": ContextualPrecisionMetric(threshold=THRESHOLDS["contextual_precision"], model=judge, include_reason=True),
        "contextual_relevancy": ContextualRelevancyMetric(threshold=THRESHOLDS["contextual_relevancy"], model=judge, include_reason=True),
        "answer_relevancy": AnswerRelevancyMetric(threshold=THRESHOLDS["answer_relevancy"], model=judge, include_reason=True),
    }

    # Not every test case gets every metric (see _build_test_cases -- out-of-scope refusals
    # skip the three retrieval metrics, which structurally can't score them fairly). DeepEval's
    # evaluate() applies one metric list to a whole batch, so group test cases by their exact
    # applicable-metric set and run one call per group.
    groups: dict[frozenset[str], list[LLMTestCase]] = {}
    for test_case, applicable, _type in test_cases:
        groups.setdefault(applicable, []).append(test_case)

    all_test_results = []
    for applicable, group_test_cases in groups.items():
        metrics = [all_metrics[name] for name in applicable]
        print(f"--- Evaluating {len(group_test_cases)} test case(s) against: {sorted(applicable)} ---\n")
        # DeepEval's evaluate() defaults to running test cases AND metrics concurrently -- fine
        # against a scalable cloud API, but the local Qwen3 4B judge is a single instance on
        # one GPU that can only actually serve one request at a time; under the default
        # concurrency, most calls just sat queued behind each other and blew past DeepEval's
        # 88.5s per-attempt timeout (confirmed 2026-07-16: TimeoutError/RetryError on every
        # metric). run_async=False runs everything sequentially instead. Left on even with the
        # Gemini judge (which could handle concurrency fine) for simplicity -- slower but still
        # correct; revisit if Gemini runs feel unnecessarily slow.
        result = deepeval_evaluate(
            test_cases=group_test_cases,
            metrics=metrics,
            async_config=AsyncConfig(run_async=False),
        )
        all_test_results.extend(result.test_results)

    _print_category_summary(all_test_results, type_by_query)


def _print_category_summary(test_results: list, type_by_query: dict[str, str]) -> None:
    """
    A single blended pass rate hides exactly the kind of thing that bit us
    with the GDPR case: one query dragging down an aggregate score makes a
    working refusal look like a retrieval failure. Report pass/fail per
    query type instead, so each category's results stand on their own.
    """
    by_type: dict[str, list] = {}
    for result in test_results:
        query_type = type_by_query.get(result.input, "(unknown)")
        by_type.setdefault(query_type, []).append(result)

    print("\n" + "=" * 70)
    print("PER-CATEGORY SUMMARY (not a single blended pass rate -- see docstring)")
    print("=" * 70)
    for query_type, results in by_type.items():
        passed = sum(1 for r in results if r.success)
        print(f"\n[{query_type}] {passed}/{len(results)} passed")
        for r in results:
            print(f"  '{r.input}' -> {'PASS' if r.success else 'FAIL'}")
            for metric_data in r.metrics_data or []:
                status = "PASS" if metric_data.success else "FAIL"
                print(f"      {metric_data.name}: {status} (score={metric_data.score:.2f})")


if __name__ == "__main__":
    client = weaviate.connect_to_local()
    try:
        evaluate_pipeline(client)
    finally:
        client.close()
