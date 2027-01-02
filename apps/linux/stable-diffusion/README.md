# Stable Diffusion on Linux

Stable Diffusion in an Ubuntu or a Debian VM, on the GPU of the Mac through Vulkan: send a prompt to an HTTP API from the Mac and get a PNG back.

It is [LocalAI](https://github.com/mudler/LocalAI) with its [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp) backend, both as the unmodified ARM64 images their project publishes for Vulkan, started by Docker Compose. Ubuntu 26.04 ARM64 r1 and Debian 13 ARM64 r1 share the revision. No ComfyUI, no workflow and no other recipe is needed.

| Revision | Contents | Starts with the defaults |
| --- | --- | --- |
| `5.3.1-r1` | LocalAI 5.3.1 (`v5.3.1-gpu-vulkan`), its `stablediffusion-ggml` backend for Vulkan (stable-diffusion.cpp at commit `6f3aac6`). Default model: Stable Diffusion 1.5 | Yes |

The pages of the [catalog](https://romancone.github.io/utm-recipes/) show the revision in full and write the command for it.

stable-diffusion.cpp itself publishes no ARM64 image or program with Vulkan; LocalAI builds and publishes one, which is why this recipe uses LocalAI. The folder is named after the LocalAI release.

## Requirements

| | Minimum | Recommended |
| --- | --- | --- |
| Mac | Apple Silicon, 16 GB | Apple Silicon, 16 GB or more |
| VM | 4 cores, 4096 MiB, 9 GB of free disk in the VM | 4 cores, 6144 MiB |

Measured on an Apple M4 with 16 GB, Stable Diffusion 1.5 at 512×512, 20 steps, in a 6144 MiB VM of each system:

| | Debian 13 r1 | Ubuntu 26.04 r1 |
| --- | --- | --- |
| First image after a start | 27 to 28 s | 27 s |
| Next images | 23 to 24 s | 22 to 23 s |
| The same image on the CPU of the VM | 401 s | not run |

The model's weights are held by the GPU of the Mac, not by the VM: the container used 0.2 to 0.9 GB of the VM's memory and the VM did not swap. An Ubuntu VM with 4096 MiB made the same images in the same time; less was not tried. On disk: the LocalAI image 3.3 GB (4.6 GB as Ubuntu's Docker counts it), the backend 0.4 GB, the model 2.1 GB. Larger models need more disk and more memory on the Mac; these figures are what was run, not a rule.

The VM needs the base's virtual GPU (`/dev/dri/renderD128`). Without it the container does not start.

## Create and start

```sh
utm-cli create sd --base debian-13-arm64-r1 --app stable-diffusion/5.3.1-r1
utm-cli start sd
```

Use `ubuntu-26.04-arm64-r1` for an Ubuntu VM. The first start takes one and a half to four minutes, depending on the connection: Docker pulls the image, LocalAI installs its backend and downloads the model (2.1 GB), all inside the VM. `start` then prints the address of the API on the Mac's loopback. It stays until `utm-cli stop sd`. Later starts download nothing.

```
API        http://127.0.0.1:8080/v1  verified: answers (HTTP 200 at the recipe's check /v1/models)
```

LocalAI answers 404 at `/v1` itself, so the recipe declares the request that shows the API works: `UTM_CHECK_API=/models` in its `.env.example`. utm-cli 0.7.0 or later asks `/v1/models` at `start`, `status`, `restart` and `replace`, with nothing for you to type; the address for clients stays `/v1`. An earlier utm-cli runs the same recipe without that check and reports the API as `reachable: not verified`. `utm-cli replace` therefore needs 0.7.0 or later for this recipe.

The check shows that the API is up. It does not show that the model file is there: LocalAI lists the model from its description alone, and utm-cli never makes an image as a check. If the download failed, for example because the model's host refused it, the first request answers with an error; `utm-cli restart sd` makes LocalAI try again, and this line in the log says that the file arrived and matched its digest:

```sh
utm-cli ssh sd 'docker compose -p stable-diffusion logs localai | grep "downloaded and verified"'
```

LocalAI's own page, its chats, agents, tools and libraries of models and backends are switched off in this recipe. The port serves the API and nothing to click on.

## Make an image

On the Mac, with the address `start` printed:

```sh
curl -s http://127.0.0.1:8080/v1/images/generations \
  -H 'Content-Type: application/json' \
  -d '{"model":"stable-diffusion","prompt":"a lighthouse on a rocky cliff at sunset, oil painting, detailed|blurry, low quality, text, watermark","size":"512x512","seed":29}'
```

The text before `|` is what the image should show, the text after it what it should not. The answer is JSON; `data[0].url` is the address of the PNG. Download it and open it:

```sh
curl -s -o lighthouse.png 'http://127.0.0.1:8080/generated-images/<name from the answer>.png'
open lighthouse.png
```

The same seed, prompt and size give the same image, byte for byte, on both systems. Leave `seed` out for a different image every time. `"size"` takes other sizes, such as `"768x512"`; only 512×512 was tested. The API is the OpenAI images API, so a program that speaks it can use the address with any API key.

## The model

The default is Stable Diffusion 1.5, pruned, half precision: `v1-5-pruned-emaonly-fp16.safetensors`, 2.1 GB, from [Comfy-Org/stable-diffusion-v1-5-archive](https://huggingface.co/Comfy-Org/stable-diffusion-v1-5-archive) at one fixed commit, public, no login. Its license is the [CreativeML Open RAIL-M](https://huggingface.co/spaces/CompVis/stable-diffusion-license) license, which restricts some uses of the model and of its images; read it before you publish or sell what you make. The recipe holds the address and not the file: LocalAI downloads it into a Docker volume of the VM on first start and reads it from there afterwards.

**Another model.** Three settings describe the model and are changed together: `MODEL_URL`, the HTTPS address of a checkpoint; `MODEL_FILE`, its file name; `MODEL_SHA256`, its SHA-256, or empty for no comparison. LocalAI keeps a download only if it matches the digest. A file of that name that the VM already has is compared with `MODEL_SHA256` first. If it matches, or the setting is empty, nothing is downloaded, so a new address alone changes nothing. If it differs, LocalAI downloads from `MODEL_URL` and replaces the file once the download matches; a download that does not match leaves the old file in place. The replacement of a file by one with another digest is LocalAI's documented behaviour in its source and was not run here. Only `.safetensors` files were tested. The request still names the model `stable-diffusion`.

```sh
utm-cli create sd --base debian-13-arm64-r1 --app stable-diffusion/5.3.1-r1 \
  --env MODEL_URL=https://huggingface.co/Comfy-Org/stable-diffusion-v1-5-archive/resolve/9cfd069101959ca3828bf9c04a4419870832b74f/v1-5-pruned-emaonly.safetensors \
  --env MODEL_FILE=v1-5-pruned-emaonly.safetensors \
  --env MODEL_SHA256=6ce0161689b3853acaa03779ec93eafe75a02f4ced659bee03f50797806fa2fa
```

**A model that needs a login.** Download the file yourself inside the VM with your credential, copy it into the models volume with `docker compose -p stable-diffusion cp <file> localai:/models/`, name it in `MODEL_FILE` and set `MODEL_SHA256` to its digest or to nothing; a file that is there and has that digest, or any file when the setting is empty, is not downloaded. Never put a credential into a setting, a command or the catalog page. This path was not tested.

## Settings

| Setting | Default | Meaning |
| --- | --- | --- |
| `MODEL_URL` | Stable Diffusion 1.5, fp16 | Address of the checkpoint that is downloaded on first start |
| `MODEL_FILE` | `v1-5-pruned-emaonly-fp16.safetensors` | Name of that file in the VM: the last part of `MODEL_URL` |
| `MODEL_SHA256` | the digest of the default file | SHA-256 the download must have; empty for no comparison |
| `STEPS` | `20` | Sampling steps of one image |
| `PORT` | `8080` | Port on the VM's loopback address |
| `LOG_LEVEL` | `info` | `debug` also logs the GPU device and where the model's parts are placed |

The sampler is `euler` and the guidance scale 7. The VM's size is set when it is created (`--cpu-cores`, `--memory-mib`).

## Storage, restart and replacement

Three Docker volumes of the VM hold the backend, the model and LocalAI's data with the images it made. A stop, a start and a restart keep them and download nothing. The disk belongs to the VM: removing or replacing the VM deletes the model and the images, so download what you want to keep to the Mac first.

## Checks

```sh
utm-cli status sd
utm-cli ssh sd 'docker compose -p stable-diffusion logs --tail 20 localai'
```

`status` reports the service as running and the API. To see the GPU at work, create the VM with `--env LOG_LEVEL=debug`: after the first image the log names the device (`ggml_vulkan: 0 = Virtio-GPU Venus (Apple M4)`) and says that every part of the model was placed on it (`compute Vulkan0, params Vulkan0`).

## Limits

- Tested with the default model at 512×512 and with the full-precision file of the same model: see [the results](../../../docs/results/r1-bases-2026-12-31.md).
- The API has no login. It listens on the VM's loopback address only; do not change that. Anyone who can use the Mac can use it.
- LocalAI is a general server with a page, chats, agents, tools and libraries of models and backends. This recipe switches those off and serves the image API only. Its metrics at `/metrics` and the API's description at `/swagger` are still served.
- LocalAI and stable-diffusion.cpp are released under the MIT license; the model has its own license.
