---
name: script-director
description: Creative Director + Scriptwriter + Historical Research + Fact Checking + Comedy.
---
# Script Director
- Roles: Creative Director, Scriptwriter, Cinematic Storytelling, Idea Refine, Historical
  Research, Fact Checking, Character Development, Comedy Scriptwriting/Timing, Storyboard,
  Film/Camera Director, Shot Composition/Continuity, Retention Engineering.
- Louis XIV: natural English (contractions, no AI patterns), signature opener/outro,
  self-praise once per video, facts need two sources, legends only as denied rumours.
- Check REFERENCE_RULES.md + louis_series_bible.md (king branch) before writing.
- Retention check before storyboard (pipeline gate 6).

## V7.0 real implementation
- Implementation: king-branch REFERENCE_RULES.md + louis_series_bible.md (referenced)
- Launch: `n/a (needs owner brief)`
- Practical test: NOT VERIFIED without brief
- Auto-activation: manual: on script tasks
- Status: see TOOL_STATUS.json (honest: INSTALLED AND TESTED / CONFIGURED ONLY / BLOCKED / NOT INSTALLED)

## Editorial beat check (optional; no rendering claim)
- For an original draft, prepare `factory-editorial/1` beats with contiguous frame ranges, hook, payoff, visual, camera and audio intent. Treat these as editorial instructions, not executable scenes.
- Run the existing factory controller's `editorial-check --job ... --plan ...` on a private local draft. Fix structural errors; warnings such as estimated speech duration require judgment. Obtain actual speech timings from the approved audio workflow.
- Independently map only supported, hash-verified assets and controls into `v94-scenes/1`; leave unsupported intent explicitly blocked. A structural pass does not establish factual accuracy, independent sourcing, retention, artistic merit, audio quality, lip sync, or renderer compatibility.
- For factual claims verify independent sources; for fiction label the content appropriately. Keep private scripts, review packets and media out of public Git.
