# 12: Smoke-test standalone packaging on Windows and Linux

**What to build:** Produce private portable x86-64 trial builds so native dependencies and startup issues are known before committing to the editor distribution.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [ ] Run the trial builds on clean Windows and Linux systems without installing Python, Git, or Poetry.
- [ ] Verify bundled schemas, dynamic imports, native bundle decompression, and one representative operation against controlled input.
- [ ] Record startup time, artifact size, tested OS and Linux runtime versions, and any package blockers. Keep the trial private while licensing and release metadata are unresolved.
