"""Retrieval for the hosted verdict model (MET-46).

law       the regulation, Law 6502 and the Board's guidelines, with effective dates (in the prompt, not retrieved)
facts     one extraction pass over Board decisions: article, fact pattern, outcome, what decided it, a compliant fix
search    hybrid search: BM25, a multilingual embedding model and a cross-encoder reranker, all local
keys      a stricter advertiser key, so the index never holds the advertiser being checked
"""
