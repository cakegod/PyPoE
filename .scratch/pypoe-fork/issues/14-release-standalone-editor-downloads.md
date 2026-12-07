# 14: Release standalone editor downloads and a developer package

**What to build:** Let an editor unpack one portable archive and look up supported base items from either game, and let developers pin the same release as a Python package.

**Blocked by:** 06: Speed up the verified local export workload; 07: Produce a review pack for the existing PoE 2 build; 10: Add PoE 1 parity and verified local discovery; 11: Download pinned game data and reuse it offline; 12: Smoke-test standalone packaging on Windows and Linux; 13: Resolve release licensing and package identity.

**Status:** ready-for-agent

- [ ] Test the Windows and Linux x86-64 archives as a standard user without Python, Git, Poetry, or the games installed. Cover help, version, an item lookup, paths with spaces and non-ASCII characters, and a read-only install directory.
- [ ] Verify first download and repeat offline lookup for both games, and confirm the packaged CLI and versioned Python package produce the same expected output against controlled inputs.
- [ ] Publish the archives, checksums, required notices, tested OS and Linux runtime baseline, editor quickstart, and separate developer installation instructions.
- [ ] Real-data release checks use available verified builds. Revalidation against PoE 2 1.0 is a separate task when that build becomes available.
