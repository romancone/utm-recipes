# ComfyUI on macOS

ComfyUI in a macOS VM, on the GPU of the Mac through Metal: open it in a browser on the Mac, type a prompt, and get an image.

The recipe installs the ComfyUI release from its source, Python 3.12 and PyTorch into the VM, downloads one model on first start and serves the ComfyUI page on the VM's loopback address. `utm-cli start` brings that page to the Mac's own loopback address. No account, no model to choose and no node to install.

| Revision | Contents |
| --- | --- |
| `0.50.0-r1` | ComfyUI 0.50.0, PyTorch 2.16.0 with one fix for the GPU of a macOS VM, torchvision 0.29.2, comfy-cli 1.33.0, Python 3.12.16. Default model: Stable Diffusion 1.5 |

The pages of the [catalog](https://romancone.github.io/utm-recipes/) show the revision in full and write the command for it. The macOS base is built on your own Mac: see [Build the macOS image](../../../docs/build-macos.md).

There is no ComfyUI recipe for Ubuntu or Debian. ComfyUI runs on PyTorch, and PyTorch has no GPU backend for the Vulkan device of a Linux VM on a Mac; on the CPU, 20 steps took two minutes and ComfyUI ran out of memory in a 6 GB VM before the image was finished.

## Requirements

| | Minimum | Recommended |
| --- | --- | --- |
| Mac | Apple Silicon, 16 GB | Apple Silicon, 24 GB or more |
| VM | 4 cores, 6144 MiB, 6 GB of free disk in the VM | 4 cores, 8192 MiB |

Measured on an Apple M4 with 16 GB, Stable Diffusion 1.5 at 512×512, 20 steps:

| VM memory | First image after a start | Next images | 768×768 |
| --- | --- | --- | --- |
| 6144 MiB | 54 to 58 s | 32 to 37 s | not run |
| 8192 MiB | 57 s | 24 s | 81 s |

With 6144 MiB the VM uses about 0.5 GB of swap while it generates; with 8192 MiB the next images are faster. On disk: ComfyUI's environment 1.9 GB, the model 2.1 GB, tools 0.3 GB. Larger models need more of both; these figures are what was run, not a rule.

A user must be signed in at the VM's console for the GPU to be available; the base signs `vmuser` in by itself.

## Create and open

```sh
utm-cli create comfyui --base ~/utm-bases/macos-27-arm64-r1/macos-27-arm64-r1.utm --app comfyui/0.50.0-r1
utm-cli start comfyui
```

The first start takes about three minutes: it installs the environment and downloads the model (2.1 GB) inside the VM. `start` then prints the address of the page, for example `http://127.0.0.1:8188/`, and says that it answers. The address is on the Mac's loopback only and stays until `utm-cli stop comfyui`. Later starts download nothing.

## Make an image

1. Open the address in a browser on the Mac. Close the release notes.
2. Under **Recent**, open **Text to image (SD 1.5)**. It is also in the Workflows panel (press `W`).
3. Type your prompt into the upper **CLIP Text Encode (Prompt)** box. The lower one says what the image should not show.
4. Press **Run**. The image appears in the **Save Image** box.
5. Right-click the image and choose **Save Image**: the browser downloads the PNG to the Mac.

The workflow is ComfyUI's classic text-to-image graph: Load Checkpoint, two prompts, a 512×512 empty latent image, KSampler (20 steps, `euler`, `normal`, CFG 7), VAE Decode, Save Image. It starts with the seed 29 and takes a new random seed after every run. The recipe saves it once, among your own workflows, because ComfyUI 0.50.0 opens with a workflow for a 20 GB model and has no template for Stable Diffusion 1.5. Change it, save it under another name or delete it as you like; it is not written again.

This workflow is the one that was tested. ComfyUI's templates (**Templates** on the start page) each need their own models, most of them far larger than this VM; none was tested. The partner nodes need a Comfy account and send your data to that service; they were not tested either.

## The model

The default is Stable Diffusion 1.5, pruned, half precision: `v1-5-pruned-emaonly-fp16.safetensors`, 2.1 GB, from [Comfy-Org/stable-diffusion-v1-5-archive](https://huggingface.co/Comfy-Org/stable-diffusion-v1-5-archive) at one fixed commit, public, no login. Its license is the [CreativeML Open RAIL-M](https://huggingface.co/spaces/CompVis/stable-diffusion-license) license, which restricts some uses of the model and of its images; read it before you publish or sell what you make. The recipe holds the address and not the file: ComfyUI's own command-line tool, comfy-cli, downloads it in the VM on first start.

**Another model by address.** Set `MODEL_URL` to the HTTPS address of a checkpoint file; the address must end in the file name. The file is downloaded on the next start if the VM does not have it yet, and you choose it in the **Load Checkpoint** box. An empty `MODEL_URL` downloads nothing.

```sh
utm-cli create comfyui --base ~/utm-bases/macos-27-arm64-r1/macos-27-arm64-r1.utm --app comfyui/0.50.0-r1 \
  --env MODEL_URL=https://huggingface.co/Comfy-Org/stable-diffusion-v1-5-archive/resolve/9cfd069101959ca3828bf9c04a4419870832b74f/v1-5-pruned-emaonly.safetensors
```

**Your own file.** Copy it into the VM's checkpoint folder, then press `R` in the page and choose it in **Load Checkpoint**:

```sh
utm-cli put comfyui my-model.safetensors /Users/vmuser/comfyui/data/models/checkpoints/my-model.safetensors
```

**A model that needs a login.** Download it yourself inside the VM, over SSH, with the tool of its publisher, into `~/comfyui/data/models/checkpoints`. Never put a token into a setting, a command or the catalog page. The owner of the Mac can read everything in the VM.

## Settings

| Setting | Default | Meaning |
| --- | --- | --- |
| `MODEL_URL` | Stable Diffusion 1.5, fp16 | Address of the checkpoint that is downloaded on first start |
| `PORT` | `8188` | Port on the VM's loopback address |

The VM's size is set when it is created (`--cpu-cores`, `--memory-mib`).

## Which PyTorch this is

The official PyTorch 2.16.0 wheel computes linear layers with a bias wrongly on the GPU of a macOS VM, with no error ([pytorch/pytorch#212046](https://github.com/pytorch/pytorch/issues/212046)). With it ComfyUI draws a washed-out image that looks plausible and is wrong. This recipe therefore installs `torch 2.16.0+utm.1`, the same build as the [PyTorch recipe](../pytorch/README.md#which-pytorch-this-is): PyTorch v2.16.0 with that one fix, one file of the release `v2.16.0-utm.1` of [romancone/pytorch](https://github.com/romancone/pytorch), checked against its SHA-256 before it is installed.

ComfyUI runs on PyTorch's MPS device, on stock Metal; the base's capability shim is not used. The CPU fallback of PyTorch is off: an operation MPS lacks raises an error instead of running slowly on the CPU without notice.

## Storage, restart and replacement

Everything of yours is in `~/comfyui/data` in the VM: `models`, `output` (your images), `input`, and `user` (your workflows and settings). The program is apart from it. A restart keeps all of it and downloads nothing. The disk belongs to the VM: removing or replacing the VM deletes the models and the images, so save what you want to keep to the Mac first.

An interrupted model download leaves a file ending in `.part` in the checkpoint folder; the next start downloads the model again, and you can delete the `.part` file.

## Notebooks

JupyterLab is part of the base and independent of ComfyUI: `utm-cli workspace comfyui web` opens it on another address, with its own token, and ComfyUI keeps running. The recipe registers no notebook kernel. See [the workspace guide](../../../docs/workspace.md).

## Checks

```sh
utm-cli status comfyui
utm-cli ssh comfyui 'tail -20 ~/Library/Logs/utm-base-app.log'
```

`status` reports the service as running and the page as answering. The log names the device (`Device: mps`), the PyTorch version (`2.16.0+utm.1`) and the time of every run.

## Limits

- Tested with one Mac, one macOS version and the one workflow above: see [the results](../../../docs/results/macos-27-arm64-r1.md).
- ComfyUI has no login. It listens on the VM's loopback address only; do not change that.
- No custom nodes are installed, and ComfyUI-Manager is not part of this recipe.
- ComfyUI 0.50.0 is released under GPL-3.0, as is comfy-cli; PyTorch and the model have their own licenses.
