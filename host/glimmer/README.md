# Muse Glimmer 1.5 30B

Select **Muse Glimmer 1.5 30B · 256K** on the Models page or request engine
`glimmer:256k`. The shared OpenAI endpoint follows the selected model. Glimmer
supports text chat and one request at a time. A switch pauses other GPU services.
After switching back to a shared Qwen4 profile, check embeddings and OCR and
restart them through their controls if needed. See the [Mac comparison](../../docs/reports/muse/20261224-glimmer.md).

The engine uses a dedicated llama.cpp server on loopback port 18091. The wrapper
holds the shared lifecycle lock for the session. The admin registers this backend
at startup when the wrapper is installed. Keep GGUF files outside the MLX registry.

Deploy the three code entries with approval using
`ops/deploy-host.sh --apply glimmer/glimmer glimmer/serve.py glimmer/lock.json`.
In the private Glimmer directory place the two GGUF files from the
[pinned Meta revision](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-GGUF/tree/916bf4e6737f6e99751310a7d4c569f21da516aa).
Verify their SHA-256 digests and the macOS arm64 llama.cpp b13530 archive against
[lock.json](lock.json) before extracting the archive there. Keep the directory
mode 700. Startup rechecks both weight digests.

For standalone diagnostics in an approved idle window, record the active profile and residents, drain requests
and stop the current GPU services through their owners. Run
`/Volumes/Models/glimmer/glimmer 65536` in a dedicated terminal. The other accepted
slot sizes are 32768, 131072 and 262144. Confirm the actual slot count and size in
the startup log. Use the per-session key in `server.key` as a bearer token with
`http://127.0.0.1:18091/v1/chat/completions` and model `muse-glimmer-1.5-30b`.
Keep the key private. The single slot uses FP16 KV, DFlash and no context shifting.

Startup requires normal memory pressure. The supervisor stops the server on
critical pressure, three consecutive warning samples or swap growth of 2048 MiB.
Use Ctrl-C in the foreground terminal to end the session. Verify the listener
and lock are gone before restoring and checking the original profile and residents.
The launcher does not switch or restore services itself.
