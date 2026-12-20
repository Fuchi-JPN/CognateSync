# Implementation Progress Ledger (poker.html)

> English translation of the Japanese original: [impl-progress.md](impl-progress.md).

Following Guide §11.1, add exactly one row each time a phase is completed.

| Date | Phase | Verification performed | Result | Next |
|---|---|---|---|---|
| 12-12 | M1 | `node --check` / `node _st.cjs poker.html '?selftest'` / one hand completed in the browser with plain DOM / external dependency grep | PASS 85/85, probTable 2,598,960, total sum invariant, GATE1 passed | M2 |
| 12-12 | M2 | `node --check` / selftest 89 assertions / browser 54-hand automated search / 360px + reduced-motion / diffed computed styles of 53 `:root` tokens + 18 element selectors against the mockup | PASS, showdown flip (A5) confirmed, all buttons visible at 360px (46px), all animation stopped, 0 token mismatches, GATE2 passed | M3 |
| 12-14 | M3 | `node --check` / selftest 220 assertions (including T8 and T13) / preflop table baked from 4 million MC runs → compared average win rate 0.4999, AKs 66.8%, AA 84.6%, JTs 57.4% against published values / browser search (checking invariants every pass) / measured `AI.decide` and `Hint.best` | **ALL PASS 220/0**, 0 invariant breaks, 0 console errors, observed 4 emotion states, `#cpuHole` flip confirmed, `setModel` leaves DOM structure unchanged and changes only `data-model`/badge/aria, `beforeAction` is mood→act order, hard 600 rolls = median 7.9ms / max 9.5ms (within 260ms window) | M4a |
