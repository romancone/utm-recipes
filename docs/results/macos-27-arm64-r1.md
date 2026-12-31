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

## llama.cpp b13526-r2

Tested on 2026-12-28, before publication, from the command that the revision's catalog page writes. Results apply to these exact versions only.

| Item | Value |
| --- | --- |
| Base | `macos-27-arm64-r1` built on this Mac with the pinned builder; bundle tree digest `71769b2b6b61c6ecd7672f22b5922817182fb93698c424fc53b958f5dd5a67e5` |
| Recipe files | `mise.toml` SHA-256 `c2013ec8489a…`, `.env.example` SHA-256 `b1b8bf08519c…`; llama.cpp b13526, release asset checksum as pinned in `mise.toml` |
| Model | The default: `Qwen3.5-2B-Q4_K_M.gguf` from `unsloth/Qwen3.5-2B-GGUF` at commit `f6d5376be1edb4d416d56da11e5397a961aca8ae`, SHA-256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`, Apache-2.0. Downloaded by llama.cpp in the VM |
| Tool | utm-cli 0.4.0 at `c322af15fb2c0e32b72a189ba259765c3f42f827`, before its release |
| Mac | Apple M4, 16 GB, macOS 27.3 (26C62), stock UTM 5.0.9 |
| VM | 4 cores, 6144 MiB, macOS 27.3 (26C62), user logged in at the console |

The request was "Explain in three sentences why the sky is blue.", 128 tokens at most, sent from the Mac to the address that `utm-cli start` printed: 23 prompt tokens, 93 generated tokens.

| Check | Result |
| --- | --- |
| Create and start with the defaults | No file supplied, no model chosen. 115 s from the command to both interfaces answering, model download included, on a fast link |
| First boot | First request 2.19 s, 56.3 tokens per second; median of five more 60.3 |
| After `utm-cli restart` | The same VM and model file, no second download; the guest starts the server at login. First request 1.93 s; median of five more 60.5 |
| Overrides `PORT=9090`, `CONTEXT_SIZE=8192`, `LOG_VERBOSITY=4`, as a replacement | In the application's `.env` and on the server's command line; the forward goes to port 9090. Median 60.5 tokens per second, 58.3 after restart |
| GPU, first boot and after restart | Log: `utm-metal-shim: on`, `using device MTL0 (Apple Paravirtual device)`, `offloaded 25/25 layers to GPU`; the serving process has the capability shim loaded; the shim's probe reports `supports_family=true`. The Mac's GPU was 93% and 94% busy on average |
| Another model: `MODEL_URL` of `Qwen3.5-2B-Q3_K_M.gguf`, as a replacement | Downloaded and served; `CONTEXT_SIZE=8192` carried over; median 59.5 tokens per second |

Later check on the same day with utm-cli at `afd0e90647d323b7dca4a5dc8af403b566ed2551`, from the page's command: `API` is `reachable`, not verified, at `/v1` (404) and `verified` with `--check API=/models`; `WEB_UI` is `verified`. A chat request returned 64 tokens at 57.3 tokens per second, and the chat page loaded with the model's name in the data it reads. The measurements above were not repeated.

With utm-cli at `f6913b28d593002f92b909772f24ec625bb89baa` and autostart off: the manual-start command that `utm-cli start` prints started the server in the VM (`/v1/models` answered 200), and the same command a second time was refused by the base's application lock with exit 75, one server running.

Not tested with this revision: `MODEL_PATH` with your own file in a running VM (the start task's handling of it is checked without a VM), `METAL_SHIM=off`, less than 6144 MiB.

## mlx-lm 0.32.2-r2

Tested on 2026-12-28, before publication, on the same base, Mac and tool as above.

| Item | Value |
| --- | --- |
| Recipe files | `mise.toml` SHA-256 `38a0615520c1…`, `.env.example` SHA-256 `72f3a58507f2…`; Python 3.12.16, `mlx==0.33.0`, `mlx-lm==0.32.2` |
| Model | The default `mlx-community/Qwen3.5-2B-4bit`, as its repository stood at commit `674aaa7240b91e8012fcad5d791b7dfe5ba90207`, 1.6 GB, Apache-2.0. Downloaded by MLX LM in the VM |
| VM | 4 cores, 6144 MiB, macOS 27.3 (26C62), user logged in at the console |

The same request gave 23 prompt tokens and 100 generated tokens. MLX LM reports no rate of its own; the rate is generated tokens over the whole request time.

| Check | Result |
| --- | --- |
| Create and start with the defaults | No file supplied, no model chosen. 96 s from the command to the API answering |
| First boot | The first request took 25.3 s: MLX LM fetched and loaded the model when it was first asked. Five more: 67.8, 68.2, 70.6, 69.9, 66.0 tokens per second; median 68.2 |
| After `utm-cli restart` | The same VM and model cache, no second download. Median of five requests after the first 66.1 tokens per second. In a second run of this check the first request after the restart took 2.7 s (the model is read from the VM's cache) and the median of the next five was 63.7 |
| GPU, first boot and after restart | The application's log does not say where it computes, so `utm-cli bench` reports the backend as unverified; that report is unchanged. The evidence is of the workload itself, on both boots of the second run: the server process holds 1.1 GB of GPU memory (`IOAccelerator (graphics)` in `vmmap --summary` of the `mlx_lm.server` process, about the size of the loaded model), MLX's default device in the application's own environment is `Device(gpu, 0)` on `Apple Paravirtual device` with Metal available, and the Mac's GPU was 89% busy on average (median 90%) during the warm requests on each boot |
| Another model, port and a variable of your own, as a replacement: `MODEL=mlx-community/Qwen3.5-2B-6bit`, `PORT=8081`, `OMP_NUM_THREADS=2` | All three in the application's `.env` and in the server's process; the forward goes to port 8081; median 51.1 tokens per second |
| The interface as `utm-cli start` reports it | `API` is `reachable`, not verified, at its own address (`/v1` answers 404 to a plain request); with `--check API=/models` it is `verified`. `/v1/models` answers before the model is loaded, so the request above is what shows the model |
| Second run | On the same day with the same recipe files and base and utm-cli at `afd0e90647d323b7dca4a5dc8af403b566ed2551`: first request on first boot 22.0 s, median of five more 66.7 tokens per second |
| A separate client with OpenSSH alone | With the access profile of the VM: start through the control endpoint, forward port 8081, the same request answered at `http://127.0.0.1:8081/v1`, a shell and a status request at the same time, stop. The client was this Mac over its loopback address, not a second computer |

Not tested with this revision: `MODEL_PATH` with your own folder in a running VM, `METAL_SHIM=on`, less than 6144 MiB, the time of the first request on a slow link.

## pytorch 2.16.0-r1

Tested on 2026-12-31 on the same Mac and base build as the r1 bases of 2026-12-29 (builder `512832b11965bb9b85f145b61bb96dae2a81df38`, restore build 26C62).

| Item | Value |
| --- | --- |
| Recipe files | `mise.toml` SHA-256 `cf36b0899b55…`, read by utm-cli from this catalog at commit `24e4a823dc6060bb6f8e428f1ab98afff5f27aed` |
| torch | `2.16.0+utm.1` from `https://github.com/romancone/pytorch/releases/tag/v2.16.0-utm.1`, commit `6278fbf95cb76ddfbbc25022025d2a9d28fb536c`, wheel SHA-256 `bdb35032c8f6b60f8ce902b79981e22aa8821e9feee736351a0b9548524e780f`, downloaded by the recipe |
| Other packages | Python 3.12.16, torchvision 0.29.2, numpy 2.6.0, ipykernel 7.4.0, dependencies as published by 2026-12-30 |
| VM | 4 cores, 6144 MiB, macOS 27.3 (26C62), user logged in at the console, no Xcode and no Command Line Tools |
| utm-cli | 0.5.0 with the `status` change of romancone/utm-cli#13, built from `32230ddcb1ebbf90ea30e964e011f511e54162c5` |
| GPU path | Metal through PyTorch's MPS backend, without the capability shim |

| Check | Result |
| --- | --- |
| Create and start with the defaults | 33 s to create, 62 s from `utm-cli start` to the environment installed, the 125 MB wheel downloaded and checked. 751 MB on disk |
| What is installed | `torch 2.16.0+utm.1` from the release address, as the environment's own record says; `~/pytorch/bin/python`; kernel `pytorch` |
| `utm-cli status` | service passed: the recipe declares no interface and its start task ended without an error |
| `F.linear` with a bias, 1, 2 and 4 rows, MPS against the CPU | equal. The official 2.16.0 wheel loses the bias for 2 and 4 rows in this VM |
| 166 outputs and gradients of common operations and modules, MPS against the CPU, `rtol 1e-3, atol 1e-4`, CPU fallback off | 165 agree. One gradient (`BatchNorm2d` with a convolution) differs by 1.5e-4; it differs by 1.1e-4 on the Mac itself |
| Training, 30 steps of a small convolutional net | Final loss 2.2837064 over SSH and in the notebook kernel; 2.2837067 on the CPU |
| torchvision | `nms` and `roi_align` equal on MPS and CPU; ResNet-18 output 2.5e-6 from the CPU |
| GPU work | ResNet-18 training, batch 32 at 96×96: 732 images/s on MPS, 100 on the CPU; the GPU driver recorded 4.9 s of GPU time for the process in 5 s |
| An operation MPS lacks (`ormqr`) | `NotImplementedError` with fallback off; runs with `PYTORCH_ENABLE_MPS_FALLBACK=1` |
| Notebook kernel | With Web on, JupyterLab offers `pytorch`; a cell runs in `~/pytorch/bin/python` with the same torch and the same result; 403 without the token |
| Files | A file and a checkpoint written over SSH are read in the kernel, and the kernel's checkpoint over SSH |
| Your own packages | `einops` and `timm` installed with uv; torch stays `2.16.0+utm.1` |
| After `utm-cli restart` | The environment, the packages, the checkpoint and the Web mode are kept; the same results over SSH and in the kernel |
| Web off | The workspace address stops answering; SSH and MPS work |
| A wrong digest in the recipe | Refused by uv with "Hash mismatch"; nothing installed |
| A second new VM from the same base | No PyTorch, no files and no key of the first |

The checks of your own packages, the files, the wrong digest and the second VM were run on an instance that took the same wheel bytes from a file in the VM, before the release existed; the others were run on the instance that downloaded it.

Recorded in `tested.toml` with the backend `metal`: stock Metal through MPS, without the capability shim. The record names the recipe file and the base inputs of this run and counts for nothing else.

Not tested with this revision: another Mac or macOS version, a VM of another size, a VM with no user logged in.

## comfyui 0.50.0-r1

Tested on 2026-12-31 on the same Mac and base build as the r1 bases of 2026-12-29 (builder `512832b11965bb9b85f145b61bb96dae2a81df38`, restore build 26C62).

| Item | Value |
| --- | --- |
| Recipe files | `mise.toml` SHA-256 `7b79e8ed2957…`, `.env.example` SHA-256 `416cc79e942f…`, read by utm-cli from a clean local clone of this catalog |
| ComfyUI | 0.50.0, source archive of tag `v0.50.0` (commit `908b255d84823bcd8449ce149bdd1ef3706a6490`), SHA-256 `c191c43fdf60f40005f546c9a7c4e140a576fc6e655269049ab58264eaba80cb`; front end 1.62.3 |
| torch | `2.16.0+utm.1` from `https://github.com/romancone/pytorch/releases/tag/v2.16.0-utm.1`, wheel SHA-256 `bdb35032c8f6b60f8ce902b79981e22aa8821e9feee736351a0b9548524e780f` |
| Other packages | Python 3.12.16, torchvision 0.29.2, comfy-cli 1.33.0, the packages of ComfyUI's `requirements.txt` as published by 2026-12-31 |
| Model | `v1-5-pruned-emaonly-fp16.safetensors`, 2,132,696,762 bytes, SHA-256 `e9476a13728cd75d8279f6ec8bad753a66a1957ca375a1464dc63b37db6e3916`, from `Comfy-Org/stable-diffusion-v1-5-archive` at commit `9cfd069101959ca3828bf9c04a4419870832b74f`, CreativeML Open RAIL-M. Downloaded by comfy-cli in the VM |
| VM | 4 cores, 6144 MiB, macOS 27.3 (26C62), user logged in at the console |
| utm-cli | 0.6.0, the released program, outside a checkout |
| GPU path | Metal through PyTorch's MPS device, without the capability shim; CPU fallback unset |
| Workflow | "Text to image (SD 1.5)": 512×512, 20 steps, `euler`, `normal`, CFG 7, seed 29, prompt "a lighthouse on a rocky cliff at sunset, oil painting, detailed", negative "blurry, low quality, text, watermark" |

| Check | Result |
| --- | --- |
| Create and start with the defaults | 2 min 47 s from `create` to "every interface is verified", environment installed and model downloaded (21 s) on the way |
| Page on the Mac | `http://127.0.0.1:8188/` answers; the start page lists "Text to image (SD 1.5)" under Recent; it opens as a graph of seven nodes |
| First image, in the browser, fresh cache | Run with the workflow as it is: 58.2 s, a 512×512 PNG |
| Second image, in the browser, prompt changed | "a red fox sitting in a snowy forest, watercolor, soft light": 37.0 s |
| Download | Save Image in the page starts the browser's download; the same address fetched on the Mac gives PNG files with the SHA-256 of the files in the VM |
| Right, not only fast | The MPS image differs from the CPU image of the same workflow and seed by 0.3 of 255 on average (PSNR 51 dB). With the official torch 2.16.0 the MPS image differs by 44 on average (PSNR 13 dB): a washed-out picture, no error |
| GPU work | The VM's GPU driver recorded 20.2 s of GPU time for the ComfyUI process during one 36 s generation; the log says `Device: mps`. On the CPU the same image takes 396 s |
| After `utm-cli restart` | 31 s to SSH; nothing downloaded; model, workflow and images kept; images in 37.7 s and 32.4 s; `status` service running, page verified |
| Another model and port | A second VM with `MODEL_URL` set to `v1-5-pruned-emaonly.safetensors` (4.3 GB) and `PORT=8190`: downloaded in 41 s, offered in Load Checkpoint, images in 59 s and 43 s |
| Your own file | A checkpoint placed in `~/comfyui/data/models/checkpoints` of the running VM is offered without a restart and generates |
| 8192 MiB | A third VM: first image 57 s, next 24 s, 768×768 in 81 s |
| Memory | 6144 MiB: 0.5 GB of swap in use after two images, 0.9 GB with the 4.3 GB model. 8192 MiB: 0.7 GB after the 768×768 image |
| Shutdown | `utm-cli stop`: shut down over SSH in 7 to 9 s, every time |
| An interrupted model download | Leaves a `.part` file and no file of the final name; the next download completes |

Recorded in `tested.toml` with the backend `metal`. The record names the recipe files and the base inputs of this run and counts for nothing else.

After this run the workflow initialization in `mise.toml` was changed in review: the workflow is written to a file of its own and moved into place, and marked as saved only after that. The file is now SHA-256 `d63e06baf418…`; the checks above ran the earlier file, `7b79e8ed2957…`, which differs in that block alone.

The changed file was then run once, on a new VM created from this catalog at commit `3f2dfb2ce861e79647d2aedeba66bf8709b31e97` with utm-cli 0.6.0:

| Check | Result |
| --- | --- |
| Create and start with the defaults | 2 min 56 s to "every interface is verified"; the VM holds the changed `mise.toml` |
| Workflow | saved and marked; the page's own interface lists "Text to image (SD 1.5)" and returns its seven nodes |
| One image, seed 29, from the Mac through the forwarded address | 71 s, the first after the start; 0.39 of 255 from the CPU image, PSNR 50 dB; `Device: mps`, torch `2.16.0+utm.1` |
| `status` and shutdown | service running, page verified; shut down over SSH in 9 s |

The workflow block itself was also run with stand-ins for the programs: a failed write and the start after it, a workflow the user changed, a workflow the user deleted. The browser steps, the restart, the overrides and the 8192 MiB run were not repeated with the changed file.

`tested.toml` has one record for each of the two files. The one that names the current file is of this second run.

Not tested with this revision: ComfyUI's templates and partner nodes, custom nodes, other models than the two Stable Diffusion 1.5 files, a model that needs a login, another Mac or macOS version, less than 6144 MiB.

On Ubuntu 26.04 r1 and Debian 13 r1 no ComfyUI recipe is offered. In a `python:3.12-slim-trixie` container on each guest the Venus device is visible, PyTorch 2.16.0 for Linux ARM64 has no backend for it (`cuda` not built, no Vulkan backend), and neither torch-vulkan nor stable-diffusion-cpp-python publishes a Linux ARM64 binary. On the CPU, ComfyUI 0.50.0 ran the 20 steps at 5.6 s per step and was then stopped by the kernel for memory in the 6 GB VM, on both guests.

## Not tested

- Any other model, context size, memory size, Mac, macOS build or UTM version.
- Both applications together.
- Which Metal capability llama.cpp misses on stock Metal.
- Other MLX models and MLX LM's own tools other than the server.

## Portable checks

The 25 offline catalog tests and the catalog check passed on macOS with this commit. The same tests and check run in hosted GitHub Actions on Ubuntu for every change to this repository.
