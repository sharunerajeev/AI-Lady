"""
Knowledge base search service using weighted keyword matching.
Loads both default FAQs and optional JSON files from knowledge_base/.
"""

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List

from data.insurance_faq import get_all_faqs

logger = logging.getLogger(__name__)


class VectorStoreService:
    """Service for keyword-based FAQ and knowledge base search."""

    def __init__(self):
        """Initialize knowledge base service."""
        self.faqs: List[Dict[str, Any]] = []
        self.knowledge_base_path = (
            Path(__file__).parent.parent.parent / "knowledge_base"
        )

    def _load_json_knowledge(self, file_path: Path) -> List[Dict[str, Any]]:
        """Load knowledge items from a JSON file."""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            items = []
            category = data.get("category", "general")
            for item in data.get("items", []):
                items.append(
                    {
                        "question": item["question"],
                        "answer": item["answer"],
                        "category": category,
                        "keywords": item.get("keywords", []),
                        "priority": item.get("priority", "medium"),
                    }
                )
            return items
        except Exception as e:
            logger.warning("Could not load knowledge file %s: %s", file_path, e)
            return []

    def _load_custom_knowledge_base(self) -> List[Dict[str, Any]]:
        """Load all JSON knowledge base files from the knowledge_base directory."""
        all_items: List[Dict[str, Any]] = []

        if not self.knowledge_base_path.exists():
            logger.info("Knowledge base directory not found: %s", self.knowledge_base_path)
            return all_items

        company_info = self.knowledge_base_path / "company_info.json"
        if company_info.exists():
            all_items.extend(self._load_json_knowledge(company_info))

        for subdir in ("products", "policies"):
            target_dir = self.knowledge_base_path / subdir
            if target_dir.exists():
                for json_file in sorted(target_dir.glob("*.json")):
                    all_items.extend(self._load_json_knowledge(json_file))

        return all_items

    def initialize_knowledge_base(self) -> None:
        """Load FAQ data from both default FAQs and JSON knowledge base."""
        default_faqs = get_all_faqs()
        custom_knowledge = self._load_custom_knowledge_base()
        self.faqs = default_faqs + custom_knowledge

        logger.info(
            "Initialized knowledge base: %d default FAQs, %d custom items (%d total)",
            len(default_faqs),
            len(custom_knowledge),
            len(self.faqs),
        )

    def reload_knowledge_base(self) -> Dict[str, Any]:
        """Reload knowledge base from disk without restarting the server."""
        self.faqs = []
        self.initialize_knowledge_base()
        return {
            "status": "success",
            "total_items": len(self.faqs),
            "message": "Knowledge base reloaded successfully",
        }

    def _calculate_similarity(self, query: str, faq: Dict[str, Any]) -> float:
        """Calculate similarity score based on keyword overlap with priority weighting."""
        query_lower = query.lower()
        query_words = set(re.findall(r"\w+", query_lower))
        if not query_words:
            return 0.0

        question_lower = faq["question"].lower()
        question_words = set(re.findall(r"\w+", question_lower))
        keywords = {k.lower() for k in faq.get("keywords", [])}
        answer_words = set(re.findall(r"\w+", faq["answer"].lower()[:200]))

        # Match both single-word and multi-word keyword phrases
        keyword_hits = sum(
            1 for kw in keywords if (kw in query_lower if " " in kw else kw in query_words)
        )
        question_match = len(query_words & question_words) / len(query_words)
        keyword_match = keyword_hits / len(query_words)
        answer_match = (len(query_words & answer_words) / len(query_words)) * 0.5

        base_score = (question_match * 0.5) + (keyword_match * 0.4) + (answer_match * 0.1)

        # Do not boost unrelated items that have zero actual matches
        if base_score <= 0:
            return 0.0

        score = base_score
        if any(word in question_lower for word in query_words):
            score += 0.1

        priority_boost = {"high": 0.15, "medium": 0.05, "low": 0.0}
        score += priority_boost.get(faq.get("priority", "medium"), 0.05)

        return min(score, 1.0)

    def search_similar(self, query: str, n_results: int = 3) -> List[Dict[str, Any]]:
        """Search for the most relevant FAQs using weighted keyword matching."""
        if not self.faqs:
            self.initialize_knowledge_base()

        scored_faqs = []
        for faq in self.faqs:
            score = self._calculate_similarity(query, faq)
            if score > 0:
                scored_faqs.append(
                    {
                        "question": faq["question"],
                        "answer": faq["answer"],
                        "category": faq["category"],
                        "similarity_score": score,
                    }
                )

        scored_faqs.sort(key=lambda x: x["similarity_score"], reverse=True)
        return scored_faqs[:n_results]


# Global knowledge base search service instance
vector_store_service = VectorStoreService()
