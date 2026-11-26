# Definition of done

## Change

- Use a milestone branch and conventional commits. Open a PR with the objective, implementation summary, requirement IDs, validation commands and outcomes, security considerations, known limitations, blockers, and acceptance gate result.
- An independent reviewer checks the committed diff and the linked evidence. Required CI passes against the candidate commit. Scan the staged files before pushing and inspect the resulting diff for scope.
- Add tests where behavior changed. Record the exact revision and distinguish deterministic CI, live provider checks, real-device checks, and gaps. Keep all data synthetic.
- Keep `main` stable. Merge requires passing required checks and explicit authorization. Where repository protection is unavailable, apply the same review gate manually.

## Milestone and release

- Every acceptance gate in [the plan](IMPLEMENTATION_PLAN.md) has actual evidence. Update [the matrix](ASSESSMENT_REQUIREMENTS.md) only for demonstrated behavior.
- Verify a clean Git clone and README, placeholder-only environment template, security review, and public deployment smoke against the documented release commit.
- Verify Chrome microphone, waveform, partial transcript, interruption, and cross-modal continuity with real audio.
- Verify the Loom runs five to eight minutes with screen and webcam and that all three submission links open for reviewers.
- Keep development private. Publication, deployment, spending, merge, and submission require authorization appropriate to each action.
- Create the proposed `v1.0.0` tag only after final acceptance gates pass.
