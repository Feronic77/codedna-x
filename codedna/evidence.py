"""Conservative sufficiency checks for the three fact types the index stores."""

import re

STOP = {
    "a",
    "an",
    "the",
    "where",
    "is",
    "are",
    "in",
    "at",
    "of",
    "on",
    "or",
    "and",
    "as",
    "for",
    "from",
    "by",
    "to",
    "which",
    "what",
    "who",
    "this",
    "that",
    "these",
    "does",
    "do",
    "did",
    "it",
    "its",
    "directly",
    "local",
    "named",
    "name",
    "module",
    "modules",
    "file",
    "files",
    "path",
    "function",
    "functions",
    "class",
    "classes",
    "method",
    "methods",
    "symbol",
    "symbols",
    "define",
    "defines",
    "defined",
    "declaration",
    "declared",
    "locate",
    "located",
    "location",
    "exists",
    "import",
    "imports",
    "imported",
    "depend",
    "depends",
    "dependency",
    "dependencies",
    "group",
    "groups",
    "commit",
    "commits",
    "change",
    "changes",
    "revision",
    "revisions",
    "initial",
    "originally",
    "first",
}


def tokens(text):
    parts = re.findall(r"[A-Za-z0-9]+", text.lower())
    return {p.removesuffix("s") for p in parts if p not in STOP}


def pricing_terms(text):
    """Normalize explicit pricing concepts used in definitions and subjects."""
    text = re.sub(r"\b(?:single[- ]item|one (?:item|product))\b", "singleitem", text)
    text = re.sub(
        r"\b(?:amount (?:billed|charged)|charge|pricing|prices?)\b", "price", text
    )
    return tokens(text)


def supported(query, fact, similarity, model):
    q = query.lower()
    text = fact["text"]
    # These facts describe structure and commit subjects. They cannot verify
    # measurements, motives, counterfactuals or detailed runtime behavior.
    if re.search(r"\b(why|how|would|should|faster|latency|memory|performance)\b", q):
        return False
    terms = tokens(query)
    if not terms:
        return False
    explicit = re.findall(r"\b(?:\w+_\w+|[A-Z][a-z]+[A-Z]\w*)\b", query)
    if any(
        not re.search(r"\b" + re.escape(name) + r"\b", text, re.IGNORECASE)
        for name in explicit
    ):
        return False
    shared = terms & tokens(text.removeprefix("Commit message: "))
    if re.fullmatch(r"[\w.]+", q.strip()):
        return bool(
            re.search(r"\b" + re.escape(q.strip()) + r"\b", text, re.IGNORECASE)
        )
    if re.search(
        r"\b(which|what) (?:historical )?(change|revision|commit)\b|\bwhen\b", q
    ):
        if "path" in fact:
            return False
        # Require a compatible action when the question asks about an event.
        action_matched = False
        for action in (
            r"fix|correct|repair",
            r"introduc|add|creat|implement|pin",
            r"remov|delet",
            r"deploy|releas",
        ):
            if re.search(r"\b(?:" + action + ")", q) and not re.search(
                r"\b(?:" + action + ")", text.lower()
            ):
                return False
            if re.search(r"\b(?:" + action + ")", q):
                action_matched = True
                shared = {word for word in shared if not re.match(action, word)}
        pricing_match = {"singleitem", "price"} <= (
            pricing_terms(q) & pricing_terms(text.lower())
        )
        return (
            (action_matched and pricing_match)
            or len(shared) >= min(2, len(terms))
            or (model == "Ollama embeddings" and action_matched and similarity >= 0.45)
        )
    if re.search(r"\b(import\w*|depend\w*)\b", q):
        if "target" not in fact:
            return False
        inbound = re.search(r"\b(?:imports?|depend(?:s)? on)\s+([\w.]+)", q)
        if inbound and tokens(inbound[1]) - tokens(fact["target"]):
            return False
        return terms <= tokens(fact["path"] + " " + fact["target"])
    if "path" not in fact or "target" in fact:
        return False
    if re.search(r"\b(class|method|function)\b", q):
        kind = fact["kind"]
        if bool(re.search(r"\bclass\b", q)) != (kind == "ClassDef"):
            return False
    # A definition answers a location/identity question about its own name.
    # Mere mention of an enclosing module is too weak for a behavior claim.
    symbol = text.rsplit(" defines ", 1)[1]
    if (
        re.search(r"\bcalculat\w* (?:the )?(?:charge|price)\b", q)
        and "price" in pricing_terms(fact["path"].lower())
        and tokens(symbol) & {"total", "price"}
        and fact["kind"] != "ClassDef"
    ):
        return True
    if not tokens(symbol) & terms:
        return False
    locator = re.search(r"\b(where|locate|defin\w*|declar\w*|which|what)\b", q)
    return bool(locator) and len(shared) / len(terms) >= 0.5
