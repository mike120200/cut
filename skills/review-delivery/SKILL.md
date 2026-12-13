---
name: review-delivery
description: Render a lightweight review, collect timecoded revisions and deliver an approved version as an editable Jianying draft.
---

1. Run `python -m agentcut render "PROJECT"`. Verify duration, sound and shot boundaries. Return absolute links to the offline review page and preview.mp4 with the version. The page lets reviewers switch language, jump to shots and copy timecoded notes back into chat. It does not send anything.
2. For revisions, use [editing](../editing/SKILL.md), render a new version and seek fresh confirmation. Preserve prior versions. Derive the code from the first eight hex characters of the version's cut.json SHA-256 digest. Do not ask for internal codes if the user clearly identifies a single version. Codes identify versions, not consent. Only an actual user message authorizes delivery.
3. After approval use `draft "PROJECT" V001 CODE` for a folder under 05. Use `install "PROJECT" V001 CODE` only if the user requests installation into the local Jianying library. Confirm the draft dependency and destination first. Never modify the global index or operate the GUI. Do not render a final master.
4. Verify the draft tracks, source paths, in-points and duration. Remind the user to keep original files in place. Report file creation separately from actual app recognition. Encrypted versions may reject plaintext drafts. Retain the preview and plan for troubleshooting.
5. After delivery, follow [style capture](../style-library/SKILL.md). Offer a Chinese name and ask before saving.
