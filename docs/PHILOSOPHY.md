# Why we built Claimthinking

*Written for researchers visiting the project for the first time.*

## The short version

AI can now read every published paper within hours, connect findings across fields, and announce the "breakthrough" before the people who did the work have finished thinking. We believe researchers will respond by becoming more careful about what they put online, and by testing their ideas first with people they trust.

Claimthinking is built for that way of working. Your unpublished ideas stay on your computer, with AI that runs on your computer. You decide when, with whom, and how widely an idea is shared.

## What we believe

1. **Ideas need a safe place before they need an audience.** A hypothesis is fragile at the start. It should be challenged by colleagues before it is exposed to the world, and the person who had it should be able to publish it.
2. **Contradictions are worth more than agreement.** Supporting evidence is easy to find for almost any idea. We rank competing explanations by what speaks against them, and every hypothesis must say what would prove it wrong.
3. **AI proposes, code checks.** An AI summary can sound right and still be wrong. A quote only counts as evidence if it is found word for word on the cited page, and that check is done by deterministic code, not by AI.
4. **Local first, frontier by choice.** Free models on your own computer handle private work. Stronger cloud models join only when you decide that the content may leave your computer.
5. **Plain text you own.** Your documents, claims and hypotheses live as readable files with full history. No lock-in, no hidden database that only we can read.

## Our core hypothesis, and how it could be wrong

We treat our own starting point like any other hypothesis on the platform:

- **Hypothesis:** Because AI makes large-scale mining of published and shared work cheap, researchers will increasingly keep early-stage ideas private and test them in small trusted groups before publishing.
- **It would be wrong if:** researchers keep sharing early ideas openly at the same rate (preprints, open lab notebooks, public datasets), or if being "scooped" by AI-driven synthesis turns out to be rare in practice.
- **What speaks against it today:** open-science mandates from funders require early sharing of data and preprints; many fields gain more from openness (faster feedback, citations) than they lose.

So Claimthinking does not force privacy. It makes the choice explicit: every item carries a sharing level, from *private* (only AI on this computer may read it) to *public*. You can open a hypothesis space to everyone, including frontier AI providers, whenever you decide the benefits of openness win.

## What this means in the product

- Every document, claim and hypothesis has a sharing level (Traffic Light Protocol: RED, AMBER, GREEN, CLEAR). Private items are never sent to cloud AI.
- Several projects can be merged into a new project, like a branch, without changing the originals.
- Every hypothesis records who wrote it, when, on which documents (down to the paragraph), and every earlier version.
- Before you share, you will be able to timestamp your hypotheses, so opening a project never costs you priority (planned).
