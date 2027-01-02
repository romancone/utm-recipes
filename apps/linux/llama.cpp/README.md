# llama.cpp on Linux

The llama.cpp server in an Ubuntu or a Debian VM, on the GPU of the Mac through Vulkan: an OpenAI-compatible HTTP API and a chat page in the browser.

It is the unmodified ARM64 container image that llama.cpp publishes for Vulkan, started by Docker Compose. Revisions are folders next to this guide. Each pins the image by digest. Ubuntu 26.04 ARM64 r1 and Debian 13 ARM64 r1 share these revisions; the examples below use the Ubuntu base, and `--base debian-13-arm64-r1` selects Debian. Each base is tested on its own, and the catalog page of a revision says for the base you choose whether that combination was tested. While the catalog offers no download of a base, build it ([Build a Linux base](../../../docs/build.md)) and name the bundle of your build instead: `--base <output folder>/<tag>.utm`.

| Revision | Model | Starts with the defaults |
| --- | --- | --- |
| `b13499-r2` | llama.cpp downloads a default model on first start; your own GGUF file is an option | Yes |
| `b13499-r1` | your own GGUF file, copied into the VM | No, `LLAMA_MODEL` must name your file |

The pages of the [catalog](https://romancone.github.io/utm-recipes/) show each revision in full and write the command for it.

## Requirements

| | Minimum | Recommended |
| --- | --- | --- |
| Mac | Apple Silicon, 16 GB | Apple Silicon, 16 GB or more |
| VM for the application alone | 2 cores, 2048 MiB | 4 cores, 4096 MiB |
| VM with the default model of `b13499-r2` | 4 cores, 4096 MiB, 6 GB of free disk in the VM | 4 cores, 6144 MiB |

The application needs little: the image is about 200 MB and the server a few hundred megabytes of memory. The model and the request decide the rest. A model must fit into the VM's memory together with its context: the default model is a 1.3 GB file and was run at 4096 MiB with a context of 4096 tokens. A larger model or context needs more memory; these figures are what was run, not a rule for other models.

The VM needs the base's virtual GPU (`/dev/dri/renderD128`). Without it the container does not start; nothing falls back to the CPU.

## Model

**`b13499-r2`, default.** `MODEL_URL` is the HTTPS address of one GGUF file. llama.cpp downloads it on first start into a Docker volume of the VM and reads it from there on every later start. The default is Qwen3.5-2B, quantised to Q4_K_M, published under Apache-2.0, pinned to one commit of its repository so the bytes do not change. To use another model, set `MODEL_URL` to another GGUF file. The model lives on the VM's disk: a new VM downloads it again.

**Your own file.** Set `COMPOSE_PROFILES=file` in `b13499-r2`, or use `b13499-r1`. Put the GGUF file into a folder of the VM and name both:

```sh
utm-cli ssh llama 'sudo install -d -o vmuser -g vmuser /srv/models'
utm-cli put llama ~/models/model.gguf /srv/models/model.gguf
```

`MODELS_DIR` is that folder in the VM, mounted read-only at `/models`. `LLAMA_MODEL` is the file as the container sees it, for example `/models/model.gguf`. A missing folder, an empty `LLAMA_MODEL` and a file that is not there each stop the start with a message; they are not replaced by a default.

## A model that needs a credential

The default model is public and needs none. For a gated or private model, download the file yourself inside the VM with your credential and run it as your own file. Never put a credential into a setting, a command or the catalog page.

```sh
utm-cli create llama --base ubuntu-26.04-arm64-r1 --app llama.cpp/b13499-r2 --env COMPOSE_PROFILES=file
utm-cli start llama --no-app
utm-cli ssh llama
```

In the VM:

```sh
sudo install -d -o vmuser -g vmuser /srv/models
read -rs TOKEN    # paste the token and press Return: it is not shown and not written to the shell history
printf 'header = "Authorization: Bearer %s"\n' "$TOKEN" | curl -fL --config - -o /srv/models/model.gguf "https://huggingface.co/<owner>/<repository>/resolve/<commit>/<file>.gguf"
unset TOKEN
exit
```

Then `utm-cli start llama` starts the server with that file. The token is used for the one download and these steps store it nowhere: it goes to curl on standard input, so it is in no command line that another process could read. The model file stays in the VM.

The owner of the Mac can read everything in the VM. The VM keeps what you put on its disk until the VM is removed, and a replacement VM starts without it: repeat these steps there. utm-cli and the catalog page take no credential and deliver none; `--secret NAME` only records that a variable is one you set in the VM: a value given for it is refused, and the VM's environment file gets no line for it, not even the recipe's default.

## Settings

| Setting | Default | Meaning |
| --- | --- | --- |
| `COMPOSE_PROFILES` (`r2`) | `download` | `download`: llama.cpp fetches `MODEL_URL`. `file`: your own GGUF |
| `MODEL_URL` (`r2`) | Qwen3.5-2B Q4_K_M | GGUF file to download on first start |
| `LLAMA_MODEL` | `/models/model.gguf` | With your own file: its path inside the container |
| `MODELS_DIR` | `/srv/models` | With your own file: its folder in the VM |
| `CONTEXT_SIZE` | `4096` | Context in tokens. Changing it does not change the model |
| `LLAMA_PORT` | `8080` | Port on the VM's loopback address |
| `LOG_VERBOSITY` | `3` | `4` also logs the GPU device and the layers it runs |

Settings are fixed when the VM is created: `utm-cli create ... --env CONTEXT_SIZE=8192`. A VM with other settings is a new VM: `utm-cli replace llama --as llama2 --env CONTEXT_SIZE=8192` makes it, requires its interfaces to be verified (see Connect) and only then removes the old one. The new VM downloads the default model again; a file of your own is not carried over and must be copied into the new VM, which `replace` cannot wait for: with your own file, make the new VM with `create` and `start --no-app` instead.

## Connect

The server listens on the VM's loopback address only and has no authentication. `utm-cli start` forwards it to the Mac's loopback address and prints the addresses:

```
API        http://127.0.0.1:8080/v1  verified: answers (HTTP 200 at the recipe's check /v1/models)
WEB_UI     http://127.0.0.1:8080/  verified: answers (HTTP 200 at /)
```

`verified` means a request succeeded that succeeds only on a working interface. `/v1` is the base address for clients, and the server answers 404 to a plain request there whether or not a model is loaded, so revision `b13499-r2` declares the request that shows the API works: `UTM_CHECK_API=/models` in its `.env.example`. The `r1` revision declares no interface and no check: utm-cli forwards and checks nothing for it. utm-cli 0.7.0 or later asks `/v1/models` at `start`, `status`, `restart` and `replace`, with nothing for you to type, and the address for clients stays `/v1`. An earlier utm-cli runs the same recipe without that check and reports the API as `reachable: not verified`. `utm-cli replace` therefore needs 0.7.0 or later for this recipe.

`/v1/models` answers 200 once the server serves. `utm-cli replace` keeps a new VM only when every interface is verified. A request that returns text, as below, is still the only proof that the model answers; utm-cli never sends one as a check.

On first start the address answers once the model is downloaded and loaded; until then `start` waits and `utm-cli status llama` shows the state. If port 8080 is in use on the Mac, another is taken and printed; `utm-cli start llama --port 8080=18080` fixes one.

```sh
curl -s http://127.0.0.1:8080/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"What is the capital of France? One word."}],"max_tokens":800}'
```

The answer is JSON with the text in `choices[0].message.content` and the token counts in `usage`. The default model reasons before it answers, and the reasoning counts against `max_tokens`: with a small limit the answer comes back empty, with `finish_reason` `length`. 800 tokens were enough for this question. Open `http://127.0.0.1:8080/` in a browser for the chat page. Any OpenAI-compatible client works with the base URL `http://127.0.0.1:8080/v1` and any API key.

From another computer, the owner of the Mac hands out an access profile ([remote access](https://github.com/romancone/utm-cli/blob/main/docs/remote-access.md)); its `README.txt` has the commands and the same addresses.

## By hand, without utm-cli

For a VM made with the [walkthrough](../../../docs/walkthrough.md), with your own GGUF file and revision `b13499-r1`.

The [recipe](b13499-r1/compose.yaml) downloads no model: you bring a GGUF file that fits in the VM's memory.

On the Mac, copy the model into the VM:

```bash
scp -i ~/my-vm/key -P 2222 your-model.gguf vmuser@127.0.0.1:
```

In the VM, put it in the model folder and fetch the recipe:

```bash
sudo install -D -m 0644 your-model.gguf /srv/models/your-model.gguf && rm your-model.gguf
mkdir -p ~/llama && cd ~/llama
R=https://raw.githubusercontent.com/romancone/utm-recipes/main/apps/linux/llama.cpp/b13499-r1
curl -fsSL "$R/compose.yaml" -o compose.yaml
curl -fsSL "$R/.env.example" -o .env
```

Edit `.env`. Two values describe the model, one on each side of the mount:

| Value | Meaning | Example |
| --- | --- | --- |
| `MODELS_DIR` | Folder in the VM. Mounted read-only at `/models` in the container. | `/srv/models` |
| `LLAMA_MODEL` | The file as the container sees it, always under `/models`. Required. | `/models/your-model.gguf` |

Start the server and ask it something:

```bash
LOG_VERBOSITY=4 docker compose up -d
until curl -sf http://127.0.0.1:8080/health; do sleep 1; done
curl -s http://127.0.0.1:8080/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"messages": [{"role": "user", "content": "What is the capital of France?"}]}' | jq -r '.choices[0].message.content'
```

If the health check does not answer within a minute or two after the image is downloaded, look at `docker compose logs`.

Confirm that the model runs on the GPU:

```bash
docker compose logs | grep -E 'using device|offloaded'
```

Both must hold: the device is `Virtio-GPU Venus`, and all layers are offloaded, for example `offloaded 25/25 layers to GPU`. These lines need `LOG_VERBOSITY=4`; a plain `docker compose up -d` returns to the quieter default.

To change the context size, edit `CONTEXT_SIZE` in `.env` and run `docker compose up -d` again. The model stays where it is.

The API listens only inside the VM and has no authentication. To use it from the Mac, open a tunnel and browse to `http://127.0.0.1:8080`:

```bash
ssh -i ~/my-vm/key -p 2222 -N -L 127.0.0.1:8080:127.0.0.1:8080 vmuser@127.0.0.1
```

For `b13499-r2` by hand, fetch its two files the same way and start it with `docker compose up -d`: with the defaults of its `.env.example` it downloads the default model itself.

## Notebooks

JupyterLab is part of the base, not of this recipe: `utm-cli workspace llama web` switches it on for the VM and `utm-cli workspace llama cli` switches it off. [The workspace guide](../../../docs/workspace.md) has the modes, the token and the files.

The llama.cpp image is a compiled server and contains no Python, so this application has no kernel of its own: `utm-cli workspace llama kernel ... --service` cannot make one from it. With this application the workspace offers three things:

- **Terminal.** A shell in the VM, for example for `docker compose logs` in `~/.local/share/utm-cli/application`.
- **Files.** `~/workspace` in the VM, the same folder as over SSH.
- **API.** A notebook on JupyterLab's own Python can send requests to `http://127.0.0.1:8080/v1` in the VM, as any OpenAI-compatible client does.

A request to the API from a notebook uses the server. It does not run the notebook in the application's environment.

## Check that it works

- A request as above returns text, not only a listening port: that is the check that counts.
- The GPU: with `LOG_VERBOSITY=4` the server's log names the Vulkan device and `offloaded N/N layers to GPU`: `utm-cli ssh llama 'cd ~/.local/share/utm-cli/application && docker compose logs' | grep -i -e vulkan -e offloaded`.
- After `utm-cli restart llama` the same request works again without a new download.

## Limits

- The GPU path is Vulkan through the VM's Venus device, which passes the calls to the GPU of the Mac. All layers of the default model run there; nothing in this recipe runs a model on the CPU.
- Tested on one Mac, an Apple M4 with 16 GB, with the default model in a 6144 MiB VM, on Ubuntu and on Debian each on its own. Other Macs, models and sizes are untested.
- The API and the chat page have no login. They listen on the VM's loopback address only; anyone who can use the Mac can use them.
- The model is on the VM's disk: removing or replacing the VM deletes it. The new VM downloads the default model again; a GGUF file of your own (`COMPOSE_PROFILES=file`) is not downloaded: copy it into the new VM again.
- llama.cpp has its own license (MIT), and so does the model you run.

Measured results for exact revisions and bases are in [docs/results](../../../docs/results/). Shared steps are in the [walkthrough](../../../docs/walkthrough.md), in [Build a Linux base](../../../docs/build.md) and in [the workspace guide](../../../docs/workspace.md).
