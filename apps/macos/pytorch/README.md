# PyTorch on macOS

A Python environment with PyTorch in a macOS VM, on the GPU of the Mac through Metal: for scripts over SSH and notebooks in JupyterLab.

The recipe installs Python 3.12, `torch`, `torchvision`, `numpy` and `ipykernel` into `~/pytorch` in the VM and registers that interpreter as the notebook kernel `pytorch`. It serves nothing, takes no model and leaves nothing running. Transformers, Diffusers, models and other frameworks are yours to add.

| Revision | Contents |
| --- | --- |
| `2.16.0-r1` | PyTorch 2.16.0 with one fix for the GPU of a macOS VM, torchvision 0.29.2, numpy 2.6.0, ipykernel 7.4.0, Python 3.12.16 |

The pages of the [catalog](https://romancone.github.io/utm-recipes/) show the revision in full and write the command for it. The macOS base is built on your own Mac: see [Build the macOS image](../../../docs/build-macos.md).

## Which PyTorch this is

The official PyTorch 2.16.0 wheel computes `nn.Linear` with a bias wrongly on the GPU of a macOS VM: for two or more input rows the bias is left out, with no error ([pytorch/pytorch#212046](https://github.com/pytorch/pytorch/issues/212046)). `nn.GRU`, `nn.TransformerEncoderLayer` and every model that ends in a linear layer are affected.

This recipe therefore installs `torch 2.16.0+utm.1`: PyTorch v2.16.0 with that one fix, built from [romancone/pytorch](https://github.com/romancone/pytorch), branch `agent/028-mps-2.16.0`, with PyTorch's own build settings for macOS ARM64 wheels. It is one file of that repository's release `v2.16.0-utm.1`, and the recipe checks its SHA-256 before installing it; a file that does not match is refused. Everything else comes unmodified from PyPI. The licenses and notices of PyTorch and its components are inside the wheel, as in the official one.

The fix adds the bias in a separate step on the GPU of a VM. On a Mac itself PyTorch works as before. The cost in the VM is about 3 to 5 microseconds for a small linear layer and about 3% for a large one.

When an official PyTorch release contains the fix and passes the same checks, a new revision of this recipe will install the official wheel again.

## Requirements

| | Minimum | Recommended |
| --- | --- | --- |
| Mac | Apple Silicon, 16 GB | Apple Silicon, 24 GB or more |
| VM | 4 cores, 6144 MiB, 2 GB of free disk in the VM | 4 cores, 8192 MiB or more for larger models |

A macOS guest itself uses about 3 GB of memory. The environment is about 750 MB on disk and Python 70 MB. A ResNet-18 trained at batch 32 in a 6144 MiB VM with more than half of the VM's memory free; your models decide what you need beyond that. These figures are what was run, not a rule.

A user must be signed in at the VM's console for the GPU to be available; the base signs `vmuser` in by itself.

The recipe needs [utm-cli](https://github.com/romancone/utm-cli#install) 0.6.0 or later: it is the first version that reports a start task that ends, as this one does, as a successful start.

## Create and use

```sh
utm-cli create pytorch --base ~/utm-bases/macos-27-arm64-r1/macos-27-arm64-r1.utm --app pytorch/2.16.0-r1
utm-cli start pytorch
```

The first start installs the environment: the wheel is 125 MB, and the rest is small. Later starts change nothing.

Over SSH, the interpreter is `~/pytorch/bin/python`:

```sh
utm-cli ssh pytorch '~/pytorch/bin/python -c "import torch; print(torch.__version__, torch.backends.mps.is_available())"'
utm-cli put pytorch train.py /Users/vmuser/workspace/train.py
utm-cli ssh pytorch 'cd ~/workspace && ~/pytorch/bin/python train.py'
```

In your code, use the GPU with `device = torch.device("mps")`.

Add packages to the same environment with the base's uv:

```sh
utm-cli ssh pytorch 'uv pip install --python ~/pytorch/bin/python einops timm'
```

A package that depends on `torch` keeps this build. `uv pip install --upgrade torch`, or a package that demands another torch version, replaces it with the official wheel and brings the defect back; `~/pytorch/bin/python -c "import torch; print(torch.__version__)"` shows which one is installed.

## Notebooks

```sh
utm-cli workspace pytorch web
utm-cli workspace pytorch token
```

Open the address the first command prints, paste the token, and choose the kernel **PyTorch 2.16.0** (`pytorch`). It is the same interpreter and the same packages as over SSH, and `~/workspace` holds the same files in both. `utm-cli workspace pytorch cli` closes JupyterLab again; SSH and PyTorch stay as they are. [The workspace guide](../../../docs/workspace.md) has the rest.

## Settings

None. The VM's size is set when it is created (`--cpu-cores`, `--memory-mib`).

## Storage and replacement

The environment, your packages and `~/workspace` are on the VM's disk. They survive a stop, a start and a restart, and so does the Web mode. Removing or replacing the VM deletes them: copy what you need off the VM first.

## Check that it works

- The recipe's start task prints the environment into `~/Library/Logs/utm-base-app.log` and ends; nothing is left running. `utm-cli status pytorch` reports that as `service passed`, with utm-cli 0.6.0 or later. utm-cli 0.5.0 reports the service as not running, which is wrong for this recipe, so use 0.6.0 or later.
- The result is right, not only fast. This prints two rows of zeros with this build and the bias with the official wheel in a VM:

```sh
utm-cli ssh pytorch '~/pytorch/bin/python -c "
import torch, torch.nn.functional as F
x, w, b = torch.randn(2, 8), torch.randn(3, 8), torch.tensor([100., 200., 300.])
print((F.linear(x, w, b) - F.linear(x.to(\"mps\"), w.to(\"mps\"), b.to(\"mps\")).cpu()).round())"'
```

- The GPU does the work: `torch.mps.driver_allocated_memory()` grows while a model is on `mps`, and training is several times faster than with `device="cpu"`.
- An operation that MPS does not implement raises `NotImplementedError`. `PYTORCH_ENABLE_MPS_FALLBACK=1` in the environment of your script runs such an operation on the CPU instead. MPS has no 64-bit floats: use `float32`.

## The capability shim

PyTorch 2.16.0 runs on stock Metal in the VM. The recipe does not use the base's capability shim, and it is not needed: with the shim, `conv1d` and `nn.LSTM` fail. `utm-cli status` still reports the shim's own probe under `acceleration`; that line describes the base, not this recipe.

## Known limits

- Tested on one configuration: a macOS 27.3 VM on an Apple M4 with macOS 27.3 and UTM 5.0.9. Other Macs and macOS versions are untested.
- The fix covers the linear layer's bias. A comparison of 166 results of common operations and modules with the CPU agrees on 165; the remaining one is a gradient that differs by about 0.0001 on a Mac itself as well.
- Only the `torch` wheel for Python 3.12 on macOS ARM64 is built. torchvision is the official wheel; no `torchaudio` is installed.

Measured results for exact revisions and bases are in [docs/results](../../../docs/results/). Shared steps are in the [walkthrough](../../../docs/walkthrough.md).
