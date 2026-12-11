# V165 – OpenLigaDB cup catalog identity review, 2026-12-11

Source: https://www.openligadb.de/Leagues?season=2026 (existing V53 provider, ODbL; no new source).

The catalog page lists:
- Champions League 2026/2027, shortcut ucl, league ID 4946, quality index 100.
- Champions League 2026/27, shortcut ucl2026, league ID 5997, quality index 0.
- Europa League 2026/27, uel2026, ID 6000.
- Conference League 2026/27, uecl2026, ID 6015.
- No exact FA Cup or Carabao Cup catalog entry located.

The previous literal-name equality rejected season-suffixed names. V165 accepts only the expected season suffix; no broad fuzzy matches. The known UCL duplicate pair is resolved only when both IDs and shortcuts match the recorded catalog exactly. Any additional/unrecognized duplicate fails closed. The quality index is a provider signal, not independent result validation. Unknown or absent competitions remain unknown. Existing per-fixture and identity validations, daily interval and research-only status remain unchanged. No completed-match coverage is inferred from catalog listing alone. Actual API retrieval must be verified before reporting a successful import. The direct JSON API was not independently accessible through the research browser; existing CI and the next regular daily collection provide the retrieval test, with no forced duplicate provider request.
