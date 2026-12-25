---
id: TRIAGE-002
title: ERP Vendor Shortlist — GDPR & Local-AI KO Check
kind: ko_satisficing
tlp: TLP:CLEAR
created_at: '2026-12-25T10:45:00+00:00'
created_by: AlpenWerk Procurement (Fictional)
params:
  options:
  - id: cloud_local_ai
    name: Cloud ERP + Local AI
  - id: phased_hybrid
    name: Phased Hybrid Pilot
  - id: us_cloud_only
    name: US-Only Cloud Suite
  ko_rules:
  - id: gdpr_eu
    label: EU data residency & GDPR compliance
    type: boolean
  - id: local_ai
    label: Supports TLP:RED local AI processing
    type: boolean
  evaluations:
    cloud_local_ai:
      gdpr_eu: true
      local_ai: true
    phased_hybrid:
      gdpr_eu: true
      local_ai: true
    us_cloud_only:
      gdpr_eu: false
      local_ai: false
---
# TRIAGE-002: ERP Vendor Shortlist — GDPR & Local-AI KO Check

Kind: `ko_satisficing` · Privacy: `TLP:CLEAR`
