"""Analyzer agent (stage ``analyze``): fetch the project, map its code, write the brief.

ingest  -> file tree, languages, manifests, sensitive files   (ingest.json)
pyparse / jsparse -> symbols and imports per file
codemap -> dependency graph, call graph, entry points          (code_map.json)
brief   -> LLM-written explanation, once D-001 picks a provider (brief.json / brief.md)
stage   -> AnalyzeStage, which runs the steps above in order
"""
