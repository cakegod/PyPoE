# 19: Apply reviewed wiki plans

**What to build:** Let an authorized maintainer publish the exact text from an approved wiki plan and see what happened to each page.

**Blocked by:** 18: Create reviewable wiki plans.

**Status:** ready-for-agent

- [ ] Verify the saved plan and target wiki, then submit the reviewed text without regenerating it from game data.
- [ ] A changed base revision is a conflict that requires a new plan for that page. Other pages report success or failure individually.
- [ ] Execution is rate-limited and resumable without replaying successful edits. Credentials are not passed as command arguments, and offline export still works without publishing dependencies.
