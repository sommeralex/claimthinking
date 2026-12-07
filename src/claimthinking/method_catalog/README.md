# Method catalogue (CT-B85)

Research methods as data: one JSON file per method in `methods/`. The engine that decides which
method fires for a project is `src/claimthinking/methods.py`; this folder holds no code.

The folder is laid out so it can move unchanged into the shared open module
(`docs/METHOD_TOOLKIT_PLAN.md` §3, folder `methods/`). Until then Claimthinking owns it.

## Fields

| Field | Meaning |
|---|---|
| `id` | Stable id, also the file name. |
| `name`, `short` | Full name for the detail card; short label for the graph node. |
| `kind` | `runs_by_itself`, `guided` or `overview` (plan §11.1). |
| `status` | `built` or `planned`. A planned method is shown with a visible "Planned" mark. |
| `step` | Research step it belongs to: `collect`, `hypotheses`, `evidence`, `check`, `challenge`. |
| `task` | Research task it helps with: an `id` from `tasks.json` (the hubs of the catalogue map). Every task needs at least one method. |
| `purpose`, `when_to_use` | Plain-language text for researchers. |
| `source`, `source_checked` | Literature or origin. `source_checked: false` means the reference has not been checked against the original yet; the UI says so. |
| `feeds_into` | Ids of methods whose input this method produces. These are the graph's edges. No cycles. |
| `trigger` | Id of a rule in `methods.py` `TRIGGERS`. Every method needs one (plan §11.4). |
| `fires_when` | The trigger in plain words, shown when the method did not fire. |
| `next_step` | `label` and `action` (one of `methods.NEXT_STEP_ACTIONS`). |
| `term` | Optional glossary key in the UI. |
| `feature` | The `CT-xxx` row in `docs/FEATURES.md`. |
| `planned_note` | For planned methods: what exists today instead. |

## Rules

- Triggers are fixed rules on facts in the vault. No scores, and never the order of a list.
- Every trigger has tests in both directions (`tests/test_methods.py`): a case where it must fire
  and one where it must not.
- `methods.firing_counts()` counts firings across the demo vaults; a method that never fires is
  a sign of a wrong trigger or a method that does not belong here.
