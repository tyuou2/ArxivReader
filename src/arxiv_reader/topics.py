"""按标题和摘要匹配配置中的研究主题。"""

import re
import unicodedata
from typing import Dict, List, Sequence

from .config import TopicConfig

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> List[str]:
    normalized = unicodedata.normalize("NFKD", text or "")
    return _TOKEN_RE.findall(normalized.lower())


def _contains_phrase(text_tokens: Sequence[str], phrase: str) -> bool:
    phrase_tokens = _tokens(phrase)
    if not phrase_tokens or len(phrase_tokens) > len(text_tokens):
        return False
    width = len(phrase_tokens)
    return any(
        list(text_tokens[index : index + width]) == phrase_tokens
        for index in range(len(text_tokens) - width + 1)
    )


def match_topics(
    title: str,
    abstract: str,
    topic_keywords: Dict[str, List[str]],
    topics: Sequence[TopicConfig],
) -> List[str]:
    """概念组内任一词命中即可；主题 require 中的概念组必须全部命中。"""
    text_tokens = _tokens(f"{title or ''} {abstract or ''}")
    matched_groups = {
        group
        for group, terms in topic_keywords.items()
        if any(_contains_phrase(text_tokens, term) for term in terms)
    }
    return [topic.id for topic in topics if set(topic.require).issubset(matched_groups)]
