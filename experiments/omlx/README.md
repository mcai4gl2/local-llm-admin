# oMLX qualification probes

These clients send synthetic tests to an **already isolated** native loopback listener.
They do not switch engines or manage the live gateway. The controller must own the
listener, pause other traffic, monitor resources independently and restore the recorded
selection and resident state on every exit. Keep credentials and transcripts private.
Use a separate working directory, not a deployed admin installation.

## Tested environment

- [oMLX 0.8.9](https://github.com/jundot/omlx/releases/tag/v0.8.9),
  revision `7053ba8ec993290e17856c317e184a20a4a016f7`.
  CPython 3.12 universal2 macOS 15+ wheel SHA-256
  `2483ead24e549df4f30262b856c5433b15f6e4a0330f8b024879a1f47aac410d`.
  macOS 27, Python 3.12.14. [Dependency snapshot](dependencies.txt) records
  versions and upstream commits, excluding the local wheel.
- Use the existing Qwen4 community MLX 4-bit source revision
  `8ab0220fa89d926f58584924edaf3384c4ba4a21` and tokenizer-compat files.
  Check each digest against the verified source lock. Create one directory below
  `models/` with local metadata, the selected template, tokenizer and seven
  read-only weight references. Omit partial downloads and remote Python code.
- Isolate HOME, temporary files, hub cache and server base path. Set
  HF_HUB_OFFLINE and TRANSFORMERS_OFFLINE to 1. Configure max_context_window
  to 262144 for that single model and verify discovery. Use automatic model type,
  a private key, headless mode, loopback only, no HF cache scanning, concurrency 1,
  memory guard 34 GiB and a dedicated 4 GiB paged SSD cache.
- The [server validator](https://github.com/jundot/omlx/blob/v0.8.9/omlx/server.py#L2656)
  accepts a prompt count. Test the actual route with requested completion space too.
  The [memory enforcer](https://github.com/jundot/omlx/blob/v0.8.9/omlx/process_memory_enforcer.py)
  uses dynamic thresholds. Process RSS alone cannot establish a Metal allocation cap.

## Collection

Copy the experiment modules and their Qwen4 dependencies to the private root.
Run modules from that root with the isolated interpreter. Supply TRIAL_KEY privately
and set TRIAL_BACKEND to splash or omlx. Never send keys in benchmark reports.

1. Run `python -m experiments.omlx.freeze` with the verified local model view.
   Compare parsed JSON against [the frozen manifest](manifest.json). SHA-256 keys
   refer to raw prompt text. Each value records reference token count and the
   digest of the rendered token ID list. A mismatch requires a separate fixture.
2. Run `python -m experiments.omlx.window MODEL PORT 256 4096 32768` on each engine.
   Redirect JSON lines to separate files. A controller must check ownership,
   host pressure, available memory, swap and deadlines while the client runs.
   The first request includes lazy loading if the engine has not loaded the model.
   Use the paired rows only for latency. Report time to visible text separately.
3. Run `python -m experiments.omlx.checks MODEL PORT PRIVATE_OUTPUT BUNDLE`.
   Use a fresh private directory and the existing verified Qwen4 structured suite.
   The December suite has internal digest
   `76d91d609bad0dc3ef017fc3957fc5ce58142c0343840d5a4a7d83afa6ba4842`.
   The 24 tasks use [thinking off](../qwen4/task-suite-off.json) and scripted
   tool replies. No generated commands run. Review completed responses manually.
   The long tool-history probe retains its own original sampling settings.
   A rejected capacity request ends the ramp. Never count skipped probes as passes.
4. Retain only sanitized observations in [reports](../../docs/reports/omlx/INDEX.md).
   Restore the prior services before considering any additional trials.
