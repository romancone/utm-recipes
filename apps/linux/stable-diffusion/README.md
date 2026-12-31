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
| First image after a start | 35 to 41 s | 36 to 40 s |
| Next images | 23 to 25 s | 23 to 24 s |
| The same image on the CPU of the VM | 401 s | not run |

The model's weights are held by the GPU of the Mac, not by the VM: the container used 0.5 to 1.0 GB of the VM's memory and the VM did not swap. An Ubuntu VM with 4096 MiB made the same images in the same time; less was not tried. On disk: the LocalAI image 3.3 GB (4.6 GB as Ubuntu's Docker counts it), the backend 0.4 GB, the model 2.1 GB. Larger models need more disk and more memory on the Mac; these figures are what was run, not a rule.

The VM needs the base's virtual GPU (`/dev/dri/renderD128`). Without it the container does not start.

## Create and start

```sh
utm-cli create sd --base debian-13-arm64-r1 --app stable-diffusion/5.3.1-r1
utm-cli start sd --check API=/models
```

Use `ubuntu-26.04-arm64-r1` for an Ubuntu VM. The first start takes about three to four minutes: Docker pulls the image, LocalAI installs its backend and downloads the model (2.1 GB), all inside the VM. `start` then prints two addresses on the Mac's loopback, for example:

- `API`, `http://127.0.0.1:8080/v1`: the interface you use.
- `WEB_UI`, `http://127.0.0.1:8080/app`: LocalAI's own page. It shows the model, its state and the backend's log. LocalAI 5.3.1 has no page that draws an image.

`--check API=/models` lets `start`, `restart` and `status` verify the API with a request that only a working server answers; without it they report the API as reached and not verified, because LocalAI answers 404 at `/v1` itself. The addresses stay until `utm-cli stop sd`. Later starts download nothing.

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

**Another model.** Set `MODEL_URL` to the HTTPS address of a checkpoint that stable-diffusion.cpp reads (`.safetensors`, `.ckpt` or `.gguf`) and `MODEL_FILE` to its file name. The request still names the model `stable-diffusion`.

```sh
utm-cli create sd --base debian-13-arm64-r1 --app stable-diffusion/5.3.1-r1 \
  --env MODEL_URL=https://huggingface.co/Comfy-Org/stable-diffusion-v1-5-archive/resolve/9cfd069101959ca3828bf9c04a4419870832b74f/v1-5-pruned-emaonly.safetensors \
  --env MODEL_FILE=v1-5-pruned-emaonly.safetensors
```

**A model that needs a login.** Download the file yourself inside the VM with your credential, copy it into the models volume with `docker compose -p stable-diffusion cp <file> localai:/models/` and name it in `MODEL_FILE`; a file that is already there is not downloaded. Never put a credential into a setting, a command or the catalog page. This path was not tested.

## Settings

| Setting | Default | Meaning |
| --- | --- | --- |
| `MODEL_URL` | Stable Diffusion 1.5, fp16 | Address of the checkpoint that is downloaded on first start |
| `MODEL_FILE` | `v1-5-pruned-emaonly-fp16.safetensors` | Name of that file in the VM: the last part of `MODEL_URL` |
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

`status` reports the service as running and each interface. To see the GPU at work, create the VM with `--env LOG_LEVEL=debug`: after the first image the log names the device (`ggml_vulkan: 0 = Virtio-GPU Venus (Apple M4)`) and says that every part of the model was placed on it (`compute Vulkan0, params Vulkan0`).

## Limits

- Tested with the default model at 512×512 and with the full-precision file of the same model: see [the results](../../../docs/results/r1-bases-2026-12-31.md).
- LocalAI has no login here. It listens on the VM's loopback address only; do not change that. Anyone who can use the Mac can use the API and the page.
- LocalAI is a general server with chats, agents and a model library. This recipe sets up image generation only; the rest is there and was not tested. Installing other models or backends from its page downloads into the VM.
- LocalAI and stable-diffusion.cpp are released under the MIT license; the model has its own license.
