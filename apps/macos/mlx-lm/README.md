# MLX LM on macOS

The MLX LM server in a macOS VM, on the GPU of the Mac through Metal: an OpenAI-compatible HTTP API for models in MLX format.

It is the unmodified `mlx-lm` package from PyPI, installed by the base's uv into its own environment and started by the macOS base at login. Its Python version, `mlx` and `mlx-lm` are pinned exactly; its other dependencies are fixed by a date after which nothing newer is taken. Revisions are folders next to this guide.

| Revision | Model | Starts with the defaults |
| --- | --- | --- |
| `0.32.2-r2` | MLX LM downloads a default model on first start; your own model folder is an option | Yes |
| `0.32.2-r1` | your own MLX model folder, copied into the VM | No, `MODEL_PATH` must name your folder |

The pages of the [catalog](https://romancone.github.io/utm-recipes/) show each revision in full and write the command for it. The macOS base is built on your own Mac: see [Build the macOS image](../../../docs/build-macos.md).

## Requirements

| | Minimum | Recommended |
| --- | --- | --- |
| Mac | Apple Silicon, 16 GB | Apple Silicon, 24 GB or more |
| VM with the default model of `0.32.2-r2` | 4 cores, 6144 MiB, 4 GB of free disk in the VM | 4 cores, 8192 MiB |

A macOS guest itself uses about 3 GB of memory. The application's environment is about 1 GB on disk. The default model is 1.7 GB and was run in a 6144 MiB VM. A larger model needs more; these figures are what was run, not a rule for other models.

MLX works on stock Metal in the VM, so the capability shim is off by default (`METAL_SHIM=off`). With `METAL_SHIM=on` the server is started through the base's shim, which refuses to start it if the shim is missing or its probe fails.

## Model

**`0.32.2-r2`, default.** `MODEL` is a Hugging Face repository of a model in MLX format. MLX LM downloads it on first start into its cache in the VM (`~/.cache/huggingface`) and reads it from there afterwards. The default is `mlx-community/Qwen3.5-2B-4bit`: Qwen3.5-2B in 4-bit MLX format, published under Apache-2.0. MLX LM takes the repository's current files; it has no setting for one commit of a repository, so this default is not pinned to exact bytes. To use another model, set `MODEL` to another repository. The cache is on the VM's disk: a new VM downloads the model again.

**Your own folder.** Set `MODEL_PATH` to a model folder in the VM (`config.json`, tokenizer files and weights), in `0.32.2-r2` or `0.32.2-r1`; nothing is downloaded then.

Copy the folder into the VM with `scp -r`, as shown under "By hand" below, for example to `/Users/vmuser/models/model`.

A `MODEL_PATH` without a `config.json`, and no model at all, each stop the start with a message.

## A model that needs a credential

The default model is public and needs none. For a gated or private repository, log in to Hugging Face inside the VM with the tool that MLX LM is installed with. Never put a token into a setting, a command or the catalog page.

```sh
utm-cli create mlx --base macos-27-arm64-r1 --app mlx-lm/0.32.2-r2 --env MODEL=<owner>/<repository>
utm-cli start mlx
utm-cli ssh mlx
```

In the VM:

```sh
~/.local/share/uv/tools/mlx-lm/bin/hf auth login
exit
```

`hf auth login` asks for the token without showing it and keeps it in `~/.cache/huggingface/token` in the VM. MLX LM reads it from there when it fetches the model on the first request; until you have logged in, a request for a gated model fails and the server stays up. `hf auth logout` removes the token.

The owner of the Mac can read everything in the VM. The VM keeps what you put on its disk until the VM is removed, and a replacement VM starts without it: repeat these steps there. utm-cli and the catalog page take no credential and deliver none; `--secret NAME` only records that a variable is one you set in the VM: a value given for it is refused, and the VM's environment file gets no line for it, not even the recipe's default.

## Settings

| Setting | Default | Meaning |
| --- | --- | --- |
| `MODEL` (`r2`) | `mlx-community/Qwen3.5-2B-4bit` | Hugging Face repository to download on first start |
| `MODEL_PATH` | empty in `r2` | Your own model folder in the VM; replaces the download |
| `PORT` | `8080` | Port on the VM's loopback address |
| `METAL_SHIM` | `off` | `on`: start through the base's capability shim |

Settings are fixed when the VM is created: `utm-cli create ... --env PORT=8081`. A VM with other settings is a new VM: `utm-cli replace mlx --as mlx2 --env MODEL=<repository>`. mise hands every variable of the environment file to the server, so a variable of your own is accepted too.

## Connect

The server listens on the VM's loopback address only and has no authentication. `utm-cli start` forwards it to the Mac's loopback address and prints the address:

```
API        http://127.0.0.1:8080/v1  verified: answers (HTTP 200 at the recipe's check /v1/models)
```

`verified` means a request succeeded that succeeds only on a working interface. `/v1` is the base address for clients, and the server answers 404 to a plain request there whether or not a model is loaded, so revision `0.32.2-r2` declares the request that shows the API works: `UTM_CHECK_API=/models` in its `.env.example`. The `r1` revision declares no interface and no check: utm-cli forwards and checks nothing for it. utm-cli 0.7.0 or later asks `/v1/models` at `start`, `status`, `restart` and `replace`, with nothing for you to type, and the address for clients stays `/v1`. An earlier utm-cli runs the same recipe without that check and reports the API as `reachable: not verified`. `utm-cli replace` therefore needs 0.7.0 or later for this recipe.

`/v1/models` answers 200 once the server serves; MLX LM loads the model only when it is first asked, so the check does not show that the model is there. `utm-cli replace` keeps a new VM only when every interface is verified. A request that returns text, as below, is still the only proof that the model answers; utm-cli never sends one as a check.

On first start the address answers once the environment is installed. MLX LM fetches and loads the model when it is first asked, so the first request takes as long as the download; later requests are immediate. If port 8080 is in use on the Mac, another is taken and printed; `utm-cli start mlx --port 8080=18080` fixes one.

```sh
curl -s http://127.0.0.1:8080/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"What is the capital of France? One word."}],"max_tokens":800}'
```

The answer is JSON with the text in `choices[0].message.content` and the token counts in `usage`. The default model reasons before it answers, and the reasoning counts against `max_tokens`: with a small limit the answer comes back empty, with `finish_reason` `length`. 800 tokens were enough for this question. There is no chat page: MLX LM serves the API only. From another computer, use an access profile ([remote access](https://github.com/romancone/utm-cli/blob/main/docs/remote-access.md)).

## By hand, without `create --app`

For a VM made with `utm-cli copy create`, as in [Build the macOS image](../../../docs/build-macos.md), with your own model and revision `0.32.2-r1`.

Copy the recipe and your model into the VM. `copy list` shows the VM's address in its last column; the VM's key is in `~/utm-data/instances/my-mac`:

```bash
vm=$(utm-cli/.build/release/utm-cli copy list | awk -F'\t' '$1 == "my-mac" {print $5}')
to_vm() { scp -r -i ~/utm-data/instances/my-mac/key -o IdentitiesOnly=yes -o UserKnownHostsFile=~/utm-data/instances/my-mac/known_hosts "$@"; }
utm-cli/.build/release/utm-cli copy ssh my-mac 'mkdir -p ~/models'
to_vm utm-recipes/apps/macos/mlx-lm/0.32.2-r1 "vmuser@${vm}:mlx-lm"
to_vm ~/Downloads/model "vmuser@${vm}:models/"
```

In the VM (`utm-cli copy ssh my-mac`), write your settings and select the application:

```bash
cp ~/mlx-lm/.env.example ~/mlx-lm.env
nano ~/mlx-lm.env        # set MODEL_PATH; change only the lines you need
utm-app-select ~/mlx-lm --env-file ~/mlx-lm.env
tail -f ~/Library/Logs/utm-base-app.log
```

`utm-app-select` installs the pinned application, starts it and starts it again at every login of the VM. To change a setting, edit that line of your file and run `utm-app-select` again; the other values stay as they are. Then, in the VM:

```bash
curl -s http://127.0.0.1:8080/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"What is the capital of France?"}],"max_tokens":800}'
```

Only one application runs in a VM at a time.

The checks under "Check that it works" apply to this VM too: run the `curl` request and the `grep` in the VM itself, through `utm-cli copy ssh my-mac`, where the examples say `utm-cli ssh mlx`. This VM has no forward to the Mac; restart it with `utm-cli copy stop my-mac` and `utm-cli copy start my-mac`.

## Notebooks

The recipe installs no notebook server and no kernel. From a notebook, use the HTTP API above with any OpenAI-compatible client. To use `mlx_lm` as a Python library in a notebook inside the VM, that notebook's kernel needs its own environment with `mlx-lm`; the server's environment is not a kernel.

## Check that it works

- A request as above returns text: that is the check that counts.
- The GPU: `utm-cli bench` records the Mac's GPU load during the requests, and reports the backend as unverified because MLX LM logs nothing about it. In the VM, `vmmap --summary $(pgrep -f mlx_lm.server)` shows the server's GPU memory in the line `IOAccelerator (graphics)`: about the size of the model once it is loaded.
- After `utm-cli restart mlx` the same request works again without a new download.

## Limits

- The GPU path is stock Metal, which MLX uses in a VM without the capability shim. MLX LM logs nothing about the GPU; the checks above are how to see it.
- A user must be signed in at the VM's console for the GPU to be available; the base signs `vmuser` in by itself.
- MLX LM loads the model at the first request, not at start. The start check shows that the server answers, not that the model is there.
- There is no chat page: MLX LM serves the API only.
- Tested on one Mac, an Apple M4 with 16 GB, in a 6144 MiB VM. With the recipe files as they are now only the default model was run, downloaded and as a folder of your own; [an earlier run](../../../docs/results/macos-27-arm64-r1.md) used a 6-bit model with earlier files. Other Macs and sizes are untested.
- The API has no login. It listens on the VM's loopback address only; anyone who can use the Mac can use it.
- The model is on the VM's disk: removing or replacing the VM deletes it. The new VM downloads the default model again; a model folder of your own (`MODEL_PATH`) is not downloaded: copy it into the new VM again.
- MLX LM has its own license (MIT), and so does the model you run.

Measured results for exact revisions and bases are in [docs/results](../../../docs/results/). Shared steps are in the [walkthrough](../../../docs/walkthrough.md).
