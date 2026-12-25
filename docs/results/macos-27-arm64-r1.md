# Results: macOS 27 ARM64 r1

Tested on 2026-12-25 on one Mac. Results apply to these exact versions only. A macOS base is built locally and is not published as a file, so there is no archive digest to compare: your build will have other digests.

| Item | Value |
| --- | --- |
| Recipe commit | `a141ff09409e5db52e450a9e6a5df610f3f8b10a` |
| Builder | utm-cli `52786ea08f57c7ccd033ceca11d1064a44101781`, as pinned in `base-image/macos/sources` |
| Restore image | Apple's `UniversalMac_27.3_26C62_Restore.ipsw`, SHA-256 `4a7db30fe135832b8955753c21722894324640f6cf772a5cb7522cda31d9cb87`. Apple served it at the pinned address on the test day; Apple's restore catalog listed only a newer build, so the build used `--no-publisher-check` |
| `build.toml` | SHA-256 `d44676d401fa9cb8390f5124201de707b140255d994f88a1ebba3bf4874c7c24`: mise 2026.12.14, uv 0.14.0, Metal capability shim from `trycua/cua` at `043f13c29d1dd501f59e678696ab408d76ecd3e3` |
| Mac | Apple M4, 16 GB, macOS 27.3 (26C62), stock UTM 5.0.9 |
| VM | 4 cores, 6144 MiB, macOS 27.3 (26C62), ARM64, GPU `Apple Paravirtual device` |

## Base

The base was built by the pinned builder from the pinned restore image and a `build.toml` with the same bytes as the one in this recipe, taken from the builder's own checkout. The builder's 76 offline tests passed, and `utm-cli verify macos` passed 169 checks on three VMs made from the base.

For this recipe the documented commands were then run as written, short of a second restore: the pins read from `sources` equal the builder checkout and the manifest of the built base, the recipe's `build.toml` has the digest in that manifest, and the documented build command with `--check-source` accepted the restore image. A build that reads `build.toml` from this repository was not repeated.

A new VM made with `copy create` and `copy start` answered on SSH after 34 seconds with no application: nothing selected, nothing listening on port 8080, mise and uv at the pinned versions, no compiler, the Metal capability probe passing through the launcher, `vmuser` at the desktop and Screen Sharing off.

## llama.cpp b13526-r1

On that VM, with `mise.toml` and `.env.example` from this commit and Qwen3.5-2B (Q4_K_M GGUF, SHA-256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`). Changed from the example: `MODEL_PATH`, and `LOG_VERBOSITY=4` to log the GPU placement. The installed `llama-server` (SHA-256 `b98ac18a32c1f421253cdf26b304884469a9f40f585d1bab8579544ca3a3108f`) is the binary of the pinned release archive, which mise verified against its SHA-256.

One request of 512 prompt tokens and 256 generated tokens at a time, context 4096, one slot, prompt reuse off. The first request after the server started is the cold run; five more follow.

| | Cold run | Five warm runs | Warm median |
| --- | --- | --- | --- |
| Prompt, tokens per second | 483.1 | 950.6, 961.2, 962.0, 955.8, 935.3 | 955.8 |
| Generation, tokens per second | 62.4 | 61.0, 62.8, 60.9, 61.5, 63.8 | 61.5 |
| After a VM restart: prompt | 599.8 | 928.1, 957.6, 958.4, 945.1, 933.2 | 945.1 |
| After a VM restart: generation | 58.1 | 58.6, 58.0, 62.5, 62.3, 60.6 | 60.6 |

| Check | Result |
| --- | --- |
| Mode | The log says the server is started through the capability shim and then `utm-metal-shim: on for …llama-server`; the shim library is loaded in the server process |
| GPU | Device `MTL0 (Apple Paravirtual device)`, 25 of 25 layers offloaded, 1211 MiB of the model in a Metal buffer and 398 MiB mapped for the CPU. The GPU of the Mac was 92% busy on average during the warm runs (93% after the restart) |
| Memory | Server 1.4 GB. The VM used about 4.5 GB of its 6 GB after the runs with about 60 MiB free and no swap in use |
| "What is 6 times 7? Answer with the number only." | "42" |
| After a VM restart | The server started by itself at login, in the same mode, and answered as before |
| `CONTEXT_SIZE` from 4096 to 8192, nothing else changed | The server reports 8192 and the same model path; the model file is unchanged; still through the shim |
| `METAL_SHIM=off` | The log says stock Metal and the shim is not in the process. It starts and answers, far slower: see the next section |
| Empty `MODEL_PATH`, or a file that does not exist | Refused with a message; no server |
| Shim probe made to fail (GPU family ceiling 1) | The launcher reports the failed probe; no server and no stock-Metal fallback |
| `METAL_SHIM=auto` | Refused with a message; no server |
| API address | `127.0.0.1:8080` in the VM only |

### Stock Metal (`METAL_SHIM=off`)

On a third VM made from the same base, with the same recipe files, model, settings and requests. The only change from the run above is `METAL_SHIM=off`.

| | Cold run | Five warm runs | Warm median |
| --- | --- | --- | --- |
| Prompt, tokens per second | 228.5 | 202.8, 206.9, 224.2, 223.2, 193.1 | 206.9 |
| Generation, tokens per second | 9.2 | 8.2, 6.3, 10.2, 10.0, 8.8 | 8.8 |

| Check | Result |
| --- | --- |
| Mode | The log says stock Metal; the shim is not in the server process. Without the shim the capability probe fails |
| GPU | Device `MTL0 (Apple Paravirtual device)`. The log says 25 of 25 layers offloaded, but the model stays in CPU memory: 1209 MiB in a `CPU_REPACK` buffer and 0.49 MiB in Metal buffers. Flash Attention is reported as not supported and disabled. The GPU of the Mac was 26% busy on average during the warm runs |
| Memory | Server 1.9 to 2.6 GB |
| "What is 6 times 7? Answer with the number only." | "42" |

### The four modes

Warm medians, same `llama-server` binary, model and settings on the same Mac. The native and CPU rows come from an earlier build of this base and were not repeated here.

| Mode | Prompt, tokens per second | Generation, tokens per second | Model weights | Flash Attention | GPU of the Mac, warm runs |
| --- | --- | --- | --- | --- | --- |
| Natively on the Mac, Metal | 955.7 | 65.2 | In Metal | Not recorded | Not sampled |
| VM, CPU alone (0 GPU layers) | 139.9 | 21.8 | In CPU memory | Not recorded | Not sampled; no GPU work expected |
| VM, stock Metal (`METAL_SHIM=off`) | 206.9 | 8.8 | 1208.95 MiB in a CPU buffer, 0.49 MiB in Metal buffers | Not supported, disabled | 26% busy on average, 72% at most |
| VM, capability shim (the default) | 955.8 | 61.5 | 1211.05 MiB in one Metal buffer | Enabled | 92% busy on average, 99% at most |

llama.cpp b13526 needs the shim in the VM. On stock Metal it answers correctly but generates slower than on the CPU alone, and only the speed shows it. Keep `METAL_SHIM=off` for diagnostics.

## mlx-lm 0.32.2-r1

On a second VM made from the same base, with `mise.toml` and `.env.example` from this commit and Qwen3.5-2B, 4-bit MLX ([`mlx-community/Qwen3.5-2B-4bit`](https://huggingface.co/mlx-community/Qwen3.5-2B-4bit) at revision `674aaa7240b91e8012fcad5d791b7dfe5ba90207`, `model.safetensors` SHA-256 `713fe7e5d3c3965f7106b0d0ee17615f7869c23c8d327996df8c1196fbcf07d5`). Changed from the example: `MODEL_PATH`. Installed by the recipe: mlx-lm 0.32.2, mlx 0.33.0, mlx-metal 0.33.0, transformers 5.27.1, tokenizers 0.23.3, numpy 2.5.5 on Python 3.12.16. The recipe has no `uv.lock`: the two packages are pinned and `UV_EXCLUDE_NEWER` fixes the versions of the others by date. That fixes versions, not file digests.

The server reports no separate prompt and generation speeds, so each request is timed as a whole: 517 prompt tokens and 256 generated tokens. Every request starts with a different line, and the server reported no tokens taken from its prompt cache.

| | Cold run | Five warm runs | Warm median |
| --- | --- | --- | --- |
| Stock Metal (the default), seconds per request | 6.64 | 4.29, 4.38, 4.52, 4.18, 4.34 | 4.34 |
| Stock Metal after a VM restart | 5.49 | 5.29, 4.51, 4.35, 4.19, 4.50 | 4.50 |
| `METAL_SHIM=on` | 4.38 | 4.27, 4.11, 4.53, 4.43, 4.30 | 4.30 |

A warm request of 4.34 seconds is 59 generated tokens per second counted over the whole request, prompt processing included.

| Check | Result |
| --- | --- |
| Mode | Stock Metal: the log says so and the shim is not in the server process. With `METAL_SHIM=on` the launcher reports the shim and it is in the process |
| GPU | MLX reports `Device(gpu, 0)` on `Apple Paravirtual device`. The GPU of the Mac was 90% busy on average during the warm runs (88% after the restart, 89% with the shim) |
| The shim | Not needed. With it the speed is the same within the spread of the runs |
| Memory | Server 0.3 to 1.5 GB. The VM used about 4.2 GB of its 6 GB with 60 to 740 MiB free and no swap in use |
| "What is 6 times 7? Answer with the number only." | "42" |
| After a VM restart | The server started by itself at login, on stock Metal, and answered as before |
| Empty `MODEL_PATH`, or a path that is not an MLX model folder | Refused with a message; no server |
| API address | `127.0.0.1:8080` in the VM only |

Selecting one application while another runs replaces it: in an earlier run on the llama.cpp VM, selecting mlx-lm stopped llama.cpp and one application ran.

## Not tested

- Any other model, context size, memory size, Mac, macOS build or UTM version.
- Both applications together.
- Which Metal capability llama.cpp misses on stock Metal.
- Other MLX models and MLX LM's own tools other than the server.

## Portable checks

The 25 offline catalog tests and the catalog check passed on macOS with this commit. The same tests and check run in hosted GitHub Actions on Ubuntu for every change to this repository.
