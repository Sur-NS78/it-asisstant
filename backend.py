"""
Enterprise IT Troubleshooting Assistant — Backend
==================================================

Architecture (Two-Stage Pipeline)
----------------------------------
STAGE 1 — Issue Family Retrieval
    ChromaDB vector search → keyword-aware reranking →
    grouping by issue title → dominant family selection

STAGE 2 — Root Cause Diagnosis
    Load ALL causes for selected family from SQLite →
    sequential yes/no questioning per cause →
    deliver targeted fix when cause is confirmed

Key design decisions
---------------------
- Issue families are identified FIRST. Disambiguation only happens between
  DIFFERENT families, never between causes of the same family.
- Causes are loaded directly from SQLite after family selection, ensuring
  every cause row is available regardless of what ChromaDB returned.
- Reranking applies three boosts on top of vector distance:
    title overlap  (heaviest — guards against unrelated issue leakage)
    symptom overlap
    cause text overlap
- Family-level confidence scoring: if the best family clearly dominates,
  auto-select without asking the user.
"""

from __future__ import annotations

import os
import re
import sqlite3
from typing import Annotated, Literal, Optional, Sequence

from dotenv import load_dotenv
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableConfig
from langchain_groq import ChatGroq
from langchain_huggingface import HuggingFaceEmbeddings
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field
from typing_extensions import TypedDict

load_dotenv("./.env")

# ──────────────────────────────────────────────────────────────────────────────
# CONFIGURATION
# ──────────────────────────────────────────────────────────────────────────────

CACHE_DIR = "D:/hf_cache"
os.environ["HF_HOME"] = CACHE_DIR
os.environ["HUGGINGFACE_HUB_CACHE"] = CACHE_DIR
os.environ["TRANSFORMERS_CACHE"] = CACHE_DIR

SQLITE_DB = "./issues.db"
CHROMA_DIR = "./chroma_db"
COLLECTION_NAME = "issue_knowledge_base"
FORCE_REBUILD_CHROMA = False
DEBUG = True

# --- Retrieval ---
MAX_RETRIEVAL_DISTANCE: float = 1.0   # hard cut-off — discard anything beyond
TOP_K_RETRIEVAL: int = 10             # how many docs to pull from ChromaDB

# --- Reranking boosts (subtracted from distance; lower distance = better) ---
TITLE_BOOST_WEIGHT: float = 0.22      # keyword match between query and issue title
SYMPTOM_BOOST_WEIGHT: float = 0.08    # keyword match between query and symptoms
CAUSE_BOOST_WEIGHT: float = 0.04      # keyword match between query and cause text

# --- Family selection ---
HIGH_CONFIDENCE_THRESHOLD: float = 0.30   # auto-select if best family ≤ this score
FAMILY_DOMINANCE_RATIO: float = 0.82      # auto-select if best < second × ratio
MAX_DISAMBIGUATION_OPTIONS: int = 2       # max families shown when ambiguous

FALLBACK_MESSAGE = (
    "I couldn't find a matching issue in the knowledge base. "
    "Please contact IT support for further assistance."
)


# ──────────────────────────────────────────────────────────────────────────────
# UTILITIES
# ──────────────────────────────────────────────────────────────────────────────

def log(*args: object) -> None:
    if DEBUG:
        print("[DEBUG]", *args)


def safe_str(value: object) -> str:
    s = "" if value is None else str(value).strip()
    return "" if s.lower() == "nan" else s


def to_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    return safe_str(value).lower() in {"1", "true", "yes", "y"}


_STOPWORDS = frozenset(
    "a an the is it in on at to for of and or but with my i am are was were "
    "be been being have has had do does did not no can could would will may "
    "might should that this from by as so if when how what which who".split()
)


def tokenize(text: str) -> set[str]:
    """Lowercase, split on non-alphanumeric, remove stopwords and single chars."""
    tokens = re.findall(r"[a-zA-Z0-9]+", text.lower())
    return {t for t in tokens if t not in _STOPWORDS and len(t) > 1}


def keyword_overlap(query_tokens: set[str], text: str) -> float:
    """Return [0, 1] proportion of query tokens found in *text*."""
    if not query_tokens:
        return 0.0
    return len(query_tokens & tokenize(text)) / len(query_tokens)


def normalize_yes_no(text: str) -> str:
    t = text.lower().strip()
    if t in {"yes", "y", "yeah", "yep", "correct", "true", "it is", "present", "1"}:
        return "yes"
    if t in {"no", "n", "nope", "false", "not really", "not the case", "0"}:
        return "no"
    return "unknown"


def get_latest_user_message(messages: Sequence[BaseMessage]) -> str:
    for msg in reversed(messages):
        if isinstance(msg, HumanMessage):
            return msg.content.strip()
    return ""


def infer_platform_filter(question: str) -> Optional[dict]:
    q = question.lower()
    if "teams" in q:
        return {"platform": "microsoft_teams"}
    if "outlook" in q:
        return {"platform": "outlook"}
    if "exchange" in q:
        return {"platform": "exchange_online"}
    if "azure" in q:
        return {"platform": "azure"}
    return None


# ──────────────────────────────────────────────────────────────────────────────
# DATABASE LAYER
# ──────────────────────────────────────────────────────────────────────────────

def _row_to_doc(row: tuple) -> Document:
    (issue_id, platform, platform_label, title, category, category_label,
     symptoms, cause, checkable_by_user, user_question, what_to_check,
     fix, admin_note, search_text) = row
    return Document(
        page_content=safe_str(search_text),
        metadata={
            "issue_id": safe_str(issue_id),
            "platform": safe_str(platform),
            "platform_label": safe_str(platform_label),
            "title": safe_str(title),
            "category": safe_str(category),
            "category_label": safe_str(category_label),
            "symptoms": safe_str(symptoms),
            "cause": safe_str(cause),
            "checkable_by_user": to_bool(checkable_by_user),
            "user_question": safe_str(user_question),
            "what_to_check": safe_str(what_to_check),
            "fix": safe_str(fix),
            "admin_note": safe_str(admin_note),
        },
    )


def load_documents_from_sqlite(db_path: str = SQLITE_DB) -> list[Document]:
    """Load every issue row from SQLite as a LangChain Document for indexing."""
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute(
        """
        SELECT issue_id, platform, platform_label, title, category, category_label,
               symptoms, cause, checkable_by_user, user_question, what_to_check,
               fix, admin_note, search_text
        FROM issues_and_fixes
        WHERE search_text IS NOT NULL
          AND TRIM(search_text) != ''
        """
    )
    rows = cur.fetchall()
    conn.close()
    docs = [_row_to_doc(r) for r in rows]
    log(f"Loaded {len(docs)} docs from SQLite for indexing")
    log(f"SQLite rows fetched: {len(rows)}")

    for r in rows[:3]:
        log("Sample search_text:", r[-1][:200] if r[-1] else "EMPTY")
    return docs


def load_causes_for_family(title: str, db_path: str = SQLITE_DB) -> list[dict]:
    """
    Load ALL cause entries that belong to a given issue family title.

    This is called AFTER family selection so that every cause row is available
    for sequential diagnosis — regardless of what ChromaDB returned.

    Returns a list of cause dicts ordered by issue_id (deterministic).
    """
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute(
        """
        SELECT issue_id, title, platform, platform_label, category, category_label,
               symptoms, cause, checkable_by_user, user_question, what_to_check,
               fix, admin_note
        FROM issues_and_fixes
        WHERE title = ?
        ORDER BY issue_id ASC
        """,
        (title,),
    )
    rows = cur.fetchall()
    conn.close()

    causes = []
    for row in rows:
        (issue_id, t, platform, platform_label, category, category_label,
         symptoms, cause, checkable_by_user, user_question, what_to_check,
         fix, admin_note) = row
        causes.append(
            {
                "issue_id": safe_str(issue_id),
                "title": safe_str(t),
                "platform": safe_str(platform),
                "platform_label": safe_str(platform_label),
                "category": safe_str(category),
                "category_label": safe_str(category_label),
                "symptoms": safe_str(symptoms),
                "cause": safe_str(cause),
                "checkable_by_user": to_bool(checkable_by_user),
                "user_question": safe_str(user_question),
                "what_to_check": safe_str(what_to_check),
                "fix": safe_str(fix),
                "admin_note": safe_str(admin_note),
            }
        )
    log(f"Loaded {len(causes)} cause(s) for family: '{title}'")
    return causes


# ──────────────────────────────────────────────────────────────────────────────
# VECTOR STORE
# ──────────────────────────────────────────────────────────────────────────────

def build_vectorstore() -> Chroma:

    embedding = HuggingFaceEmbeddings(
        model_name="sentence-transformers/all-MiniLM-L6-v2"
    )

    import shutil

    # FORCE CLEAN REBUILD
    if os.path.exists(CHROMA_DIR):
        shutil.rmtree(CHROMA_DIR, ignore_errors=True)

    docs = load_documents_from_sqlite()

    # Remove empty docs
    cleaned_docs = []

    for doc in docs:

        text = (doc.page_content or "").strip()

        if not text:
            continue

        cleaned_docs.append(doc)

    log(f"Valid docs for embedding: {len(cleaned_docs)}")

    if len(cleaned_docs) == 0:
        raise ValueError("No valid documents found for ChromaDB build.")

    return Chroma.from_documents(
        documents=cleaned_docs,
        embedding=embedding,
        persist_directory=CHROMA_DIR,
        collection_name=COLLECTION_NAME,
    )

# ──────────────────────────────────────────────────────────────────────────────
# RETRIEVAL PIPELINE
# ──────────────────────────────────────────────────────────────────────────────

def _doc_to_candidate(doc: Document, distance: float) -> dict:
    return {
        "issue_id": doc.metadata.get("issue_id", ""),
        "title": doc.metadata.get("title", ""),
        "platform": doc.metadata.get("platform", ""),
        "platform_label": doc.metadata.get("platform_label", ""),
        "category": doc.metadata.get("category", ""),
        "category_label": doc.metadata.get("category_label", ""),
        "content": doc.page_content,
        "vector_distance": distance,
        "reranked_score": distance,   # overwritten by reranker
        "title_overlap": 0.0,         # overwritten by reranker
        "symptoms": doc.metadata.get("symptoms", ""),
        "cause": doc.metadata.get("cause", ""),
        "checkable_by_user": doc.metadata.get("checkable_by_user", False),
        "user_question": doc.metadata.get("user_question", ""),
        "what_to_check": doc.metadata.get("what_to_check", ""),
        "fix": doc.metadata.get("fix", ""),
        "admin_note": doc.metadata.get("admin_note", ""),
    }


def rerank_candidates(query: str, candidates: list[dict]) -> list[dict]:
    """
    Re-order candidates using keyword overlap on top of vector distance.

    final_score = raw_distance
                  − (title_overlap  × TITLE_BOOST_WEIGHT)
                  − (symptom_overlap × SYMPTOM_BOOST_WEIGHT)
                  − (cause_overlap   × CAUSE_BOOST_WEIGHT)

    Lower final_score = stronger match.

    The title boost is deliberately large so that issues whose title contains
    the same keywords as the user query are strongly preferred, preventing
    semantically-adjacent but topically-different issues from ranking first.
    """
    query_tokens = tokenize(query)
    if not query_tokens:
        return candidates

    for c in candidates:
        t_ov = keyword_overlap(query_tokens, c.get("title", ""))
        s_ov = keyword_overlap(query_tokens, c.get("symptoms", ""))
        k_ov = keyword_overlap(query_tokens, c.get("cause", ""))

        boost = (
            t_ov * TITLE_BOOST_WEIGHT
            + s_ov * SYMPTOM_BOOST_WEIGHT
            + k_ov * CAUSE_BOOST_WEIGHT
        )
        c["title_overlap"] = t_ov
        c["reranked_score"] = max(0.0, c["vector_distance"] - boost)

        log(
            f"  rerank | '{c['title'][:55]}' "
            f"| vec={c['vector_distance']:.4f} "
            f"| title_ov={t_ov:.2f} boost={boost:.4f} "
            f"| final={c['reranked_score']:.4f}"
        )

    return sorted(candidates, key=lambda x: x["reranked_score"])

def handle_fix_feedback_node(state: AgentState) -> dict:
    """
    After a fix is delivered, the user tells us whether it worked.

    yes → resolved; clear all diagnosis state
    no  → fix didn't work; advance cause pointer so ask_cause_node
          tries the next cause or escalates to admin
    """
    answer = normalize_yes_no(get_latest_user_message(state["messages"]))
    family_title = state.get("selected_family_title", "Unknown Issue")
    idx = state.get("current_cause_index", 0)

    if answer == "yes":
        reply = humanize_response(
            f"Great, glad that resolved it! Feel free to describe another issue whenever you need.",
            context="Closing a resolved IT support issue",
        )
        return {
            "messages": [AIMessage(content=reply)],
            "awaiting_fix_feedback": False,
            "awaiting_cause_answer": False,
            "current_cause_index": 0,
            "causes": [],
            "selected_family_title": "",
            "retrieval_query": "",
            "rewritten_once": False,
        }

    if answer == "no":
        next_idx = idx + 1
        remaining_causes = state.get("causes", [])
        update: dict = {
            "awaiting_fix_feedback": False,
            "awaiting_cause_answer": False,
            "current_cause_index": next_idx,
            "causes": remaining_causes,
            "selected_family_title": state.get("selected_family_title", ""),
        }
        # Safety: if there are truly no more causes to try, emit a fallback
        # message so route_after_fix_feedback never ends with a bare "no" output.
        if next_idx >= len(remaining_causes):
            update["messages"] = [AIMessage(content=FALLBACK_MESSAGE)]
        return update

    # Ambiguous
    return {
        "messages": [
            AIMessage(content="Did the fix resolve your issue? Please reply **yes** or **no**.")
        ],
        "awaiting_fix_feedback": True,
    }

def retrieve_and_rerank(
    query: str,
    platform_filter: Optional[dict] = None,
    k: int = TOP_K_RETRIEVAL,
) -> list[dict]:
    """
    Full retrieval pipeline:
      1. ChromaDB vector search (k results)
      2. Hard distance cut-off (MAX_RETRIEVAL_DISTANCE)
      3. Keyword-aware reranking
    """
    raw = (
        vectorstore.similarity_search_with_score(query, k=k, filter=platform_filter)
        if platform_filter
        else vectorstore.similarity_search_with_score(query, k=k)
    )

    candidates = [
        _doc_to_candidate(doc, float(score))
        for doc, score in raw
        if float(score) <= MAX_RETRIEVAL_DISTANCE
    ]
    log(f"Vector search: {len(raw)} raw → {len(candidates)} after distance filter")

    candidates = rerank_candidates(query, candidates)
    log(
        f"Top-5 after rerank: "
        + str([(c["title"][:40], round(c["reranked_score"], 4)) for c in candidates[:5]])
    )
    return candidates


# ──────────────────────────────────────────────────────────────────────────────
# ISSUE FAMILY GROUPING & SELECTION
# ──────────────────────────────────────────────────────────────────────────────

def group_into_families(candidates: list[dict]) -> dict[str, dict]:
    """
    Aggregate reranked candidates by issue title (= "issue family").

    Family score formula
    --------------------
    family_score = best_individual_score × 0.70
                 + mean_individual_score  × 0.20
                 + (1 − best_title_overlap) × 0.10

    The keyword-overlap penalty ensures that a family with a perfect title
    match is scored below one with a slightly worse vector distance but a
    much better keyword match, preventing unrelated issues from sneaking in.
    """
    families: dict[str, dict] = {}
    for c in candidates:
        title = c.get("title", "").strip()
        if not title:
            continue
        if title not in families:
            families[title] = {
                "title": title,
                "candidates": [],
                "best_score": float("inf"),
                "best_title_overlap": 0.0,
                "platform": c.get("platform", ""),
                "platform_label": c.get("platform_label", ""),
                "category": c.get("category", ""),
                "user_question": c.get("user_question", ""),
                "symptoms": c.get("symptoms", ""),
            }
        fam = families[title]
        fam["candidates"].append(c)
        if c["reranked_score"] < fam["best_score"]:
            fam["best_score"] = c["reranked_score"]
        if c["title_overlap"] > fam["best_title_overlap"]:
            fam["best_title_overlap"] = c["title_overlap"]

    # Compute composite family score
    for title, fam in families.items():
        scores = [c["reranked_score"] for c in fam["candidates"]]
        mean_s = sum(scores) / len(scores)
        keyword_penalty = (1.0 - fam["best_title_overlap"]) * 0.10
        fam["family_score"] = (
            fam["best_score"] * 0.70
            + mean_s * 0.20
            + keyword_penalty * 0.10
        )
        log(
            f"  family | '{title[:55]}' "
            f"| best={fam['best_score']:.4f} mean={mean_s:.4f} "
            f"| kw_overlap={fam['best_title_overlap']:.2f} "
            f"| family_score={fam['family_score']:.4f}"
        )

    return families


def select_dominant_family(
    families: dict[str, dict],
) -> tuple[Optional[str], bool, list[str]]:

    if not families:
        return None, False, []

    ranked = sorted(families.items(), key=lambda x: x[1]["family_score"])
    top_titles = [t for t, _ in ranked[:MAX_DISAMBIGUATION_OPTIONS]]
    best_title, best_fam = ranked[0]

    if len(ranked) == 1:
        log(f"Auto-select (sole family): '{best_title}'")
        return best_title, True, top_titles

    _, second_fam = ranked[1]

    if best_fam["family_score"] <= HIGH_CONFIDENCE_THRESHOLD:
        log(
            f"Auto-select (high confidence {best_fam['family_score']:.4f}): "
            f"'{best_title}'"
        )
        return best_title, True, top_titles

    if best_fam["family_score"] < second_fam["family_score"] * FAMILY_DOMINANCE_RATIO:
        log(
            f"Auto-select (dominant): '{best_title}' "
            f"({best_fam['family_score']:.4f}) vs '{ranked[1][0]}' "
            f"({second_fam['family_score']:.4f})"
        )
        return best_title, True, top_titles

    log(
        f"Ambiguous: '{best_title}' ({best_fam['family_score']:.4f}) vs "
        f"'{ranked[1][0]}' ({second_fam['family_score']:.4f}) — will disambiguate"
    )
    return best_title, False, top_titles


# ──────────────────────────────────────────────────────────────────────────────
# PYDANTIC SCHEMAS
# ──────────────────────────────────────────────────────────────────────────────

class RelevanceCheck(BaseModel):
    binary_score: str = Field(
        description="'yes' if at least one candidate clearly matches, 'no' otherwise"
    )


# ──────────────────────────────────────────────────────────────────────────────
# LANGGRAPH STATE
# ──────────────────────────────────────────────────────────────────────────────

class AgentState(TypedDict):
    # Conversation
    messages: Annotated[Sequence[BaseMessage], add_messages]

    # Retrieval
    retrieval_query: str
    rewritten_once: bool
    raw_candidates: list
    issue_families: dict

    # Issue family selection
    awaiting_disambiguation: bool
    candidate_family_titles: list

    # Root cause diagnosis
    selected_family_title: str
    causes: list
    current_cause_index: int
    awaiting_cause_answer: bool

    # ── NEW ──────────────────────────────────────────────────────────────────
    awaiting_fix_feedback: bool   # True after fix delivered; waiting "did it work?"
# ──────────────────────────────────────────────────────────────────────────────
# ROUTING FUNCTIONS
# ──────────────────────────────────────────────────────────────────────────────

def route_from_start(state: AgentState) -> str:
    if state.get("awaiting_disambiguation"):
        return "resolve_family"
    if state.get("awaiting_cause_answer"):
        return "handle_cause_answer"
    if state.get("awaiting_fix_feedback"):       # ← NEW
        return "handle_fix_feedback"             # ← NEW
    return "retrieve"
def route_after_retrieve(state: AgentState) -> Literal["select_family", "rewrite", "fallback"]:
    """
    Grade retrieved candidates for relevance.
    Uses a lightweight LLM call so we avoid routing to disambiguation on
    clearly irrelevant results.
    """
    question = get_latest_user_message(state["messages"])
    candidates = state.get("raw_candidates", [])

    if not candidates:
        return "fallback" if state.get("rewritten_once") else "rewrite"

    # Build compact context for the grader — top-4 candidates
    compact = "\n".join(
        f"[{i + 1}] title='{c['title']}' | dist={c['reranked_score']:.4f} "
        f"| symptoms='{c.get('symptoms', '')[:100]}'"
        for i, c in enumerate(candidates[:4])
    )

    grader = llm.with_structured_output(RelevanceCheck, method="json_schema")
    prompt = ChatPromptTemplate.from_template(
        """You assess IT support knowledge-base results.

User query: {question}

Retrieved issues:
{candidates}

Answer "yes" if at least one issue clearly matches the user's problem.
Answer "no" only if ALL candidates are completely unrelated."""
    )
    result = (prompt | grader).invoke({"question": question, "candidates": compact})

    if result.binary_score.lower().strip() == "yes":
        return "select_family"
    if state.get("rewritten_once"):
        return "fallback"
    return "rewrite"


def route_after_select_family(state: AgentState) -> str:
    if state.get("awaiting_disambiguation"):
        return "end"          # waiting for user to pick a family
    if state.get("causes"):
        return "ask_cause"    # auto-selected; causes ready
    return "end"              # error path — fallback message already set


def route_after_resolve_family(state: AgentState) -> str:
    if state.get("awaiting_disambiguation"):
        return "end"          # still waiting (bad input from user)
    if state.get("causes"):
        return "ask_cause"
    return "end"


def route_after_cause_answer(state):
    if state.get("awaiting_cause_answer"):
        return "end"          # ambiguous — re-prompting
    if state.get("awaiting_fix_feedback"):
        return "end"          # fix just delivered — wait for feedback  ← NEW
    if state.get("causes"):
        return "ask_cause"    # "no" answer — try next cause
    return "end"              # fix delivered or all causes exhausted
def route_after_fix_feedback(state: AgentState) -> str:
    if state.get("awaiting_fix_feedback"):
        return "end"

    # causes is non-empty iff the family is still being diagnosed.
    # ask_cause_node handles: next checkable cause, admin escalation, and fallback.
    if state.get("causes"):
        return "ask_cause"

    return "end"

# ──────────────────────────────────────────────────────────────────────────────
# LANGGRAPH NODES
# ──────────────────────────────────────────────────────────────────────────────

def retrieve_node(state: AgentState) -> dict:
    """Stage 1a — vector search + reranking + family grouping."""
    question = get_latest_user_message(state["messages"])
    query = state.get("retrieval_query") or question
    platform_filter = infer_platform_filter(question)

    candidates = retrieve_and_rerank(query, platform_filter=platform_filter)
    families = group_into_families(candidates)

    return {
        "raw_candidates": candidates,
        "issue_families": families,
        "retrieval_query": query,
    }


def rewrite_query_node(state: AgentState) -> dict:
    """Expand / reformulate the query when the first retrieval misses."""
    question = get_latest_user_message(state["messages"])
    prompt = ChatPromptTemplate.from_template(
        """Rewrite the following IT support question into a better search query.

Rules:
- Keep the exact problem described.
- Include the product/app name if implied (e.g. Teams, Outlook, Azure AD).
- Focus on symptoms and observable behaviour, not generic phrases.
- Return ONLY the rewritten query — no explanation.

User question: {question}"""
    )
    rewritten = (prompt | llm).invoke({"question": question}).content.strip()
    log(f"Rewritten query: {rewritten}")
    return {"retrieval_query": rewritten, "rewritten_once": True}


def fallback_node(state: AgentState) -> dict:
    return {
        "messages": [AIMessage(content=FALLBACK_MESSAGE)],
        "raw_candidates": [],
        "issue_families": {},
        "awaiting_disambiguation": False,
        "candidate_family_titles": [],
        "selected_family_title": "",
        "causes": [],
        "current_cause_index": 0,
        "awaiting_cause_answer": False,
        "rewritten_once": False,
        "retrieval_query": "",
    }


def select_family_node(state: AgentState) -> dict:
    """
    Stage 1b — pick the issue family.

    If one family clearly dominates → load its causes and proceed to diagnosis.
    If ambiguous → present the top 2 families to the user and wait.
    """
    families = state.get("issue_families", {})

    if not families:
        return {
            "messages": [AIMessage(content=FALLBACK_MESSAGE)],
            "awaiting_disambiguation": False,
            "causes": [],
        }

    selected_title, is_auto, top_titles = select_dominant_family(families)

    # ── Auto-selected ────────────────────────────────────────────────────────
    if is_auto and selected_title:
        causes = load_causes_for_family(selected_title)
        if not causes:
            return {
                "messages": [AIMessage(content=FALLBACK_MESSAGE)],
                "awaiting_disambiguation": False,
                "causes": [],
            }
        return {
            "selected_family_title": selected_title,
            "causes": causes,
            "current_cause_index": 0,
            "awaiting_disambiguation": False,
            "candidate_family_titles": top_titles,
        }

    # ── Disambiguation needed ────────────────────────────────────────────────
    ranked = sorted(families.items(), key=lambda x: x[1]["family_score"])
    options = ranked[:MAX_DISAMBIGUATION_OPTIONS]

    lines = [
        "I found a couple of related issues. "
        "Which one best describes your problem?\n"
    ]
    for i, (title, fam) in enumerate(options, 1):
        best_rep = fam["candidates"][0]
        clue = (
            best_rep.get("user_question", "").strip()
            or best_rep.get("symptoms", "").strip()[:150]
        )
        lines.append(f"**{i}) {title}**")
        if clue:
            lines.append(f"   _{clue}_")
        lines.append("")
    lines.append("Reply with **1** or **2**, or describe your symptom in more detail.")

    return {
        "messages": [AIMessage(content="\n".join(lines))],
        "awaiting_disambiguation": True,
        "candidate_family_titles": [t for t, _ in options],
        "causes": [],
    }


def resolve_family_node(state: AgentState) -> dict:
    """
    Handle the user's disambiguation reply.
    Accepts '1' / '2' or a text description that overlaps with a family title.
    """
    user_text = get_latest_user_message(state["messages"]).strip()
    titles = state.get("candidate_family_titles", [])

    chosen_title: Optional[str] = None

    # Numeric shortcut
    if user_text in {"1", "one", "option 1", "first"} and titles:
        chosen_title = titles[0]
    elif user_text in {"2", "two", "option 2", "second"} and len(titles) >= 2:
        chosen_title = titles[1]

    # Fuzzy title match for free-text answers
    if not chosen_title:
        user_tokens = tokenize(user_text)
        best_overlap, best_title = 0.0, None
        for title in titles:
            ov = keyword_overlap(user_tokens, title)
            if ov > best_overlap:
                best_overlap, best_title = ov, title
        if best_overlap >= 0.3:
            chosen_title = best_title

    if not chosen_title:
        return {
            "messages": [
                AIMessage(
                    content=(
                        "I couldn't match that to an option. "
                        "Please reply with **1** or **2**."
                    )
                )
            ],
            "awaiting_disambiguation": True,
        }

    causes = load_causes_for_family(chosen_title)
    if not causes:
        return {
            "messages": [AIMessage(content=FALLBACK_MESSAGE)],
            "awaiting_disambiguation": False,
            "causes": [],
        }

    return {
        "selected_family_title": chosen_title,
        "causes": causes,
        "current_cause_index": 0,
        "awaiting_disambiguation": False,
    }
# ──────────────────────────────────────────────────────────────────────────────
# RESPONSE HUMANISER
# ──────────────────────────────────────────────────────────────────────────────
_HUMANISE_PROMPT = ChatPromptTemplate.from_template(
    """You are a friendly, experienced IT support specialist.
Rewrite the following structured IT support message in a natural, conversational tone.

Rules — follow every one:
- Sound like a knowledgeable colleague, not a help-desk form.
- PRESERVE every technical detail verbatim: exact commands, file paths, registry keys,
  PowerShell cmdlets, version numbers, URLs. Do NOT paraphrase technical steps.
- Keep diagnostic yes/no questions SHORT — one sentence maximum.
- Remove robotic labels like "Root cause:", "Solution:", "What to check:" — weave
  the content into natural prose or a short numbered list instead.
- Do NOT add padding, filler phrases ("Great question!", "Certainly!"), or repetition.
- If the message asks the user to reply yes/no, end with exactly:
  "Reply **yes** or **no**."
- CRITICAL: Do NOT invent new yes/no questions that are not in the original message.
  If the original message has no question, do not add one.
- Match the length of the original — don't expand it.

Context (for tone calibration): {context}

Structured message to rewrite:
{structured}

Return only the rewritten message. No preamble."""
)


def humanize_response(structured: str, context: str = "IT support diagnosis") -> str:
    """
    Pass a structured message through the LLM to make it conversational.
    Falls back to the original text if the LLM call fails.
    """
    try:
        result = (_HUMANISE_PROMPT | llm).invoke(
            {"structured": structured, "context": context}
        )
        return result.content.strip()
    except Exception as exc:
        log(f"humanize_response failed: {exc}")
        return structured  # safe fallback — never lose the message
# ──────────────────────────────────────────────────────────────────────────────
# FIX SANITISER  (admin instruction filter)
# ──────────────────────────────────────────────────────────────────────────────

_SANITISE_PROMPT = ChatPromptTemplate.from_template(
    """You are an IT support assistant helping a regular end-user who has NO admin privileges.

From the fix instructions below, extract ONLY the steps the user can perform themselves
without any administrator account, admin password, elevated terminal, or admin console.

Rules — follow every one:
- REMOVE any step that requires: sudo, administrator password, admin credentials,
  registry editing (regedit/HKLM/HKCU), PowerShell cmdlets that modify tenant/org settings,
  admin center portals, Group Policy editor, elevated command prompts, or IT admin action.
- REMOVE conditional branches like "If you have administrator privileges, do X" entirely.
- KEEP steps like: restarting an app, signing out/in, clearing cache, changing personal
  settings, restarting the device via normal OS menu, reinstalling a user-level app.
- If NO user-executable steps remain after filtering, output exactly:
  USER_STEPS_UNAVAILABLE
- Output only the filtered steps as a clean numbered or prose list. No explanation.

Fix instructions:
{fix}"""
)

_USER_STEPS_UNAVAILABLE = "USER_STEPS_UNAVAILABLE"

_ADMIN_ESCALATION_MESSAGE = (
    "This fix requires administrator-level access on your device. "
    "Please raise a ticket with your IT support team and share this issue description with them."
)


def sanitize_fix_for_user(fix_text: str) -> str:
    """
    Strip admin-only steps from a fix string.

    Returns the user-executable portion only.
    If nothing remains, returns a standard IT-escalation message.
    Falls back to the original fix on LLM error.
    """
    if not fix_text.strip():
        return _ADMIN_ESCALATION_MESSAGE
    try:
        result = (_SANITISE_PROMPT | llm).invoke({"fix": fix_text})
        sanitized = result.content.strip()
        if _USER_STEPS_UNAVAILABLE in sanitized:
            log("sanitize_fix_for_user: no user steps found — escalating")
            return _ADMIN_ESCALATION_MESSAGE
        log(f"sanitize_fix_for_user: sanitized fix ({len(sanitized)} chars)")
        return sanitized
    except Exception as exc:
        log(f"sanitize_fix_for_user failed: {exc}")
        return fix_text   # safe fallback
def ask_cause_node(state: AgentState) -> dict:
    causes = state.get("causes", [])
    idx = state.get("current_cause_index", 0)
    family_title = state.get("selected_family_title", "Unknown Issue")

    while idx < len(causes):
        cause = causes[idx]
        if cause.get("checkable_by_user"):
            question = cause.get("user_question", "").strip()
            if not question:
                symptoms = cause.get("symptoms", "").strip()
                question = (
                    f"Does this description match your situation? {symptoms}"
                    if symptoms
                    else "Can you confirm this describes your issue?"
                )

            # Build structured text, then humanise
            structured = (
                f"Issue identified: {family_title}\n\n"
                f"{question}\n\n"
                f"Reply yes or no."
            )
            reply = humanize_response(
                structured,
                context=f"Asking a yes/no diagnostic question about: {family_title}",
            )
            return {
                "messages": [AIMessage(content=reply)],
                "current_cause_index": idx,
                "awaiting_cause_answer": True,
            }
        idx += 1

    # Admin escalation path
    admin_causes = [c for c in causes if not c.get("checkable_by_user")]
    if admin_causes:
        c = admin_causes[0]
        lines = [f"Issue identified: {family_title}", ""]
        if c.get("cause"):
            lines += [f"Likely cause: {c['cause']}", ""]
        lines.append("This issue requires administrator-side verification.")
        if c.get("what_to_check"):
            lines += ["", f"What to check: {c['what_to_check']}"]
        if c.get("admin_note"):
            lines += ["", f"Note: {c['admin_note']}"]
        lines += ["", "Please contact your IT administrator for assistance."]

        structured = "\n".join(lines)
        reply = humanize_response(
            structured,
            context=f"Admin escalation for: {family_title}",
        )
        return {
            "messages": [AIMessage(content=reply)],
            "awaiting_cause_answer": False,
            "current_cause_index": 0,
            "causes": [],
            "selected_family_title": "",
        }

    return {
        "messages": [AIMessage(content=FALLBACK_MESSAGE)],
        "awaiting_cause_answer": False,
        "current_cause_index": 0,
        "causes": [],
        "selected_family_title": "",
    }

def handle_cause_answer_node(state: AgentState) -> dict:
    """
    Process the user's yes / no response.

    yes     → deliver the fix for the current cause; clear diagnosis state
    no      → advance the cause pointer; ask_cause picks up the next one
    unknown → ask the user to clarify (stay at the same cause)
    """
    causes = state.get("causes", [])
    idx = state.get("current_cause_index", 0)
    family_title = state.get("selected_family_title", "Unknown Issue")
    answer = normalize_yes_no(get_latest_user_message(state["messages"]))

    if idx >= len(causes):
        return {
            "messages": [AIMessage(content=FALLBACK_MESSAGE)],
            "awaiting_cause_answer": False,
            "causes": [],
            "current_cause_index": 0,
        }

    cause = causes[idx]

    # ── Confirmed ────────────────────────────────────────────────────────────
    if answer == "yes":
        raw_fix = cause.get("fix", "").strip()
        cause_text = cause.get("cause", "").strip()
        note = cause.get("admin_note", "").strip()
        what = cause.get("what_to_check", "").strip()

        # ── Strip admin steps before showing anything to the user ──
        fix = sanitize_fix_for_user(raw_fix) if raw_fix else _ADMIN_ESCALATION_MESSAGE

        lines = [f"Issue: {family_title}", ""]
        if cause_text:
            lines += [f"Root cause: {cause_text}", ""]
        lines += ["Solution:", fix]
        if what:
            lines += ["", f"What to check / verify: {what}"]
        if note:
            lines += ["", f"Note: {note}"]
        lines += ["", "You can describe another issue whenever you're ready."]

        structured = "\n".join(lines)
        reply = humanize_response(
            structured,
            context=f"Delivering a fix for: {family_title}",
        )
        return {
            "messages": [AIMessage(content=reply)],
            "awaiting_cause_answer": False,
            "awaiting_fix_feedback": True,
            "current_cause_index": idx,
            "causes": causes,
            "selected_family_title": family_title,
            "retrieval_query": state.get("retrieval_query", ""),
            "rewritten_once": state.get("rewritten_once", False),
        }
    # ── Denied — try next cause ───────────────────────────────────────────────
    if answer == "no":
        return {
            "current_cause_index": idx + 1,
            "awaiting_cause_answer": False,
            # Keep `causes` and `selected_family_title` intact for ask_cause_node
        }

    # ── Ambiguous ────────────────────────────────────────────────────────────
    return {
        "messages": [
            AIMessage(content="Please reply with **yes** or **no** to continue.")
        ],
        "awaiting_cause_answer": True,
        "current_cause_index": idx,
    }


# ──────────────────────────────────────────────────────────────────────────────
# LLM & GRAPH CONSTRUCTION
# ──────────────────────────────────────────────────────────────────────────────

vectorstore = build_vectorstore()

# Replace model name as required for your Groq account.
# e.g. "llama-3.3-70b-versatile" or "mixtral-8x7b-32768"
llm = ChatGroq(model="openai/gpt-oss-120b", temperature=0)

workflow = StateGraph(AgentState)

# Register nodes
workflow.add_node("retrieve",            retrieve_node)
workflow.add_node("rewrite",             rewrite_query_node)
workflow.add_node("fallback",            fallback_node)
workflow.add_node("select_family",       select_family_node)
workflow.add_node("resolve_family",      resolve_family_node)
workflow.add_node("ask_cause",           ask_cause_node)
workflow.add_node("handle_cause_answer", handle_cause_answer_node)
workflow.add_node("handle_fix_feedback", handle_fix_feedback_node)   # ← NEW

workflow.add_conditional_edges(
    START,
    route_from_start,
    {
        "retrieve":             "retrieve",
        "resolve_family":       "resolve_family",
        "handle_cause_answer":  "handle_cause_answer",
        "handle_fix_feedback":  "handle_fix_feedback",    # ← NEW
    },
)

workflow.add_conditional_edges(
    "handle_fix_feedback",
    route_after_fix_feedback,
    {"ask_cause": "ask_cause", "end": END},
)
# After retrieval — grade relevance
workflow.add_conditional_edges(
    "retrieve",
    route_after_retrieve,
    {
        "select_family": "select_family",
        "rewrite":       "rewrite",
        "fallback":      "fallback",
    },
)

# Rewrite loops back into retrieve (once)
workflow.add_edge("rewrite", "retrieve")
workflow.add_edge("fallback", END)

# After family selection
workflow.add_conditional_edges(
    "select_family",
    route_after_select_family,
    {"ask_cause": "ask_cause", "end": END},
)

# After user resolves disambiguation
workflow.add_conditional_edges(
    "resolve_family",
    route_after_resolve_family,
    {"ask_cause": "ask_cause", "end": END},
)

# ask_cause always terminates the turn (waiting for user answer)
workflow.add_edge("ask_cause", END)

# After user answers a cause question
workflow.add_conditional_edges(
    "handle_cause_answer",
    route_after_cause_answer,
    {"ask_cause": "ask_cause", "end": END},
)

graph = workflow.compile(checkpointer=MemorySaver())


# ──────────────────────────────────────────────────────────────────────────────
# PUBLIC API
# ──────────────────────────────────────────────────────────────────────────────

def ask_question(question: str, thread_id: str) -> str:
    """
    Main entry point for Streamlit (or any consumer).

    Reads persisted state for the given thread, merges it with the new
    user message, invokes the graph, and returns the assistant reply.
    """
    config = RunnableConfig(configurable={"thread_id": thread_id})
    current = graph.get_state(config)
    sv: dict = current.values if (current and current.values) else {}

    inputs: AgentState = {
    "messages":                [HumanMessage(content=question)],
    "retrieval_query":          sv.get("retrieval_query", ""),
    "rewritten_once":           sv.get("rewritten_once", False),
    "raw_candidates":           sv.get("raw_candidates", []),
    "issue_families":           sv.get("issue_families", {}),
    "awaiting_disambiguation":  sv.get("awaiting_disambiguation", False),
    "candidate_family_titles":  sv.get("candidate_family_titles", []),
    "selected_family_title":    sv.get("selected_family_title", ""),
    "causes":                   sv.get("causes", []),
    "current_cause_index":      sv.get("current_cause_index", 0),
    "awaiting_cause_answer":    sv.get("awaiting_cause_answer", False),
    "awaiting_fix_feedback":    sv.get("awaiting_fix_feedback", False),  # ← add this
}


    result = graph.invoke(inputs, config=config)
    return result["messages"][-1].content