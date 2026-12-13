---
name: editing
description: Select shots and write or revise an AgentCut timeline from local footage, a script or a reference breakdown.
---

Run `python -m agentcut analyze "PROJECT"`. If a trusted OpenMontage checkout is configured, include `--om PATH`. Use the shot index, representative frames and any prior selection notes. FFmpeg detects candidate cuts. You judge content. Disclose missing vision capability instead of guessing.

1. Compare the brief with the available shots. Check clarity, stability, continuity, subject placement after cropping, missing action and unwanted material. For a long take or a critical action, use `sample "PROJECT" "FILE" --start 2 --end 6 --count 12`. Match the sheet to times.json in reading order. Inspect exact boundaries before committing a shot.
2. Prefer complete actions and vary shot size purposefully. Leave room to extend each clip in Jianying. For speech, verify the opening and closing syllables. Document selected ranges, missing material, suggested pickups and revision reasons in folder 03. Reuse analysis when feedback affects only one shot.
3. Write the plan using the [schema example](../../README.md#edit-plan). Use original source files, explicit speech volume and only authorized music. Independent tracks start at zero. If alignment is needed create a new derivative in folder 01 without replacing originals. Keep track of total frames and duration.
4. Continue to [review](../review-delivery/SKILL.md). Never substitute a pre-rendered full video for editable source ranges.
