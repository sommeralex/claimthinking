---
id: MCDA-001
title: AlpenWerk AG ERP comparison (fictional)
question: Which ERP platform best balances sovereignty, fit, and 5-year cost?
tlp: TLP:CLEAR
created_at: '2026-12-25T09:24:32+00:00'
created_by: Demo CFO (fictional)
updated_at: '2026-12-25T09:24:32+00:00'
updated_by: Demo Supervisory Committee (fictional)
options:
- id: H-201
  label: 'Option A: Sovereign On-Prem ERP + Local AI'
  hypothesis_id: H-201
- id: H-202
  label: 'Option B: US Cloud ERP Suite'
  hypothesis_id: H-202
criteria:
- id: sovereignty
  name: Data sovereignty & works council
  weight: 0.4
  is_benefit: true
  unit: ''
  description: ''
- id: fit
  name: Functional workflow fit (%)
  weight: 0.3
  is_benefit: true
  unit: ''
  description: ''
- id: tco
  name: 5-year upfront setup (EUR)
  weight: 0.3
  is_benefit: false
  unit: ''
  description: ''
cells:
- option_id: H-201
  criterion_id: sovereignty
  score: 9.0
  claim_ids:
  - C-204
  note: ''
- option_id: H-201
  criterion_id: fit
  score: 94.0
  claim_ids:
  - C-201
  note: ''
- option_id: H-201
  criterion_id: tco
  score: 180000.0
  claim_ids:
  - C-202
  note: ''
- option_id: H-202
  criterion_id: sovereignty
  score: 4.0
  claim_ids:
  - C-204
  note: ''
- option_id: H-202
  criterion_id: fit
  score: 98.0
  claim_ids:
  - C-201
  note: ''
- option_id: H-202
  criterion_id: tco
  score: 320000.0
  claim_ids:
  - C-203
  note: ''
criteria_lock:
  locked: true
  locked_at: '2026-12-25T09:24:32+00:00'
  locked_by: Demo Supervisory Committee (fictional)
  first_locked_at: '2026-12-25T09:24:32+00:00'
  criteria_sha256: 3f76ee41264dbeaaf695f2877795f4ba2a2c8d2d438ed43056037620f0c3f1a9
  lock_note: Frozen before scoring final bids.
weight_history: []
---

# AlpenWerk AG ERP comparison (fictional)

Which ERP platform best balances sovereignty, fit, and 5-year cost?

Computed scores and sensitivity are derived deterministically on load from the YAML frontmatter above.
