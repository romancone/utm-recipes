# llama.cpp on macOS

The llama.cpp server in a macOS VM, on the GPU of the Mac through Metal: an OpenAI-compatible HTTP API and a chat page in the browser.

It is the unmodified macOS ARM64 binary of the llama.cpp release, installed by mise with a pinned checksum and started by the macOS base at login. Revisions are folders next to this guide.

| Revision | Model | Starts with the defaults |
| --- | --- | --- |
| `b13526-r2` | llama.cpp downloads a default model on first start; your own GGUF file is an option | Yes |
| `b13526-r1` | your own GGUF file, copied into the VM | No, `MODEL_PATH` must name your file |

The pages of the [catalog](https://romancone.github.io/utm-recipes/) show each revision in full and write the command for it. The macOS base is built on your own Mac: see [Build the macOS image](../../../docs/build-macos.md).

## Requirements

| | Minimum | Recommended |
| --- | --- | --- |
| Mac | Apple Silicon, 16 GB | Apple Silicon, 24 GB or more |
| VM with the default model of `b13526-r2` | 4 cores, 6144 MiB | 4 cores, 8192 MiB |

A macOS guest itself uses about 3 GB of memory, so the application has what is left. The default model is a 1.3 GB file and was run in a 6144 MiB VM with a context of 4096 tokens. A larger model or context needs more; these figures are what was run, not a rule for other models.

In a VM, stock Metal reports a GPU family that llama.cpp does not accept. The base carries a Metal capability shim for this, and the recipe starts the server through it (`METAL_SHIM=on`). The shim applies to this one process. If it is missing or its probe fails, the server is not started: nothing falls back to the CPU or to stock Metal.

## Model

**`b13526-r2`, default.** `MODEL_URL` is the HTTPS address of one GGUF file. llama.cpp downloads it on first start into its cache in the VM (`~/Library/Caches/llama.cpp`) and reads it from there afterwards. The default is Qwen3.5-2B, quantised to Q4_K_M, published under Apache-2.0, pinned to one commit of its repository. To use another model, set `MODEL_URL` to another GGUF file. The cache is on the VM's disk: a new VM downloads the model again.

**Your own file.** Set `MODEL_PATH` to a GGUF file in the VM, in `b13526-r2` or `b13526-r1`; nothing is downloaded then.

```sh
utm-cli ssh llama 'mkdir -p ~/models'
utm-cli put llama ~/models/model.gguf /Users/vmuser/models/model.gguf
```

A `MODEL_PATH` that is not a file in the VM, and no model at all, each stop the start with a message.

## A model that needs a credential

The default model is public and needs none. For a gated or private model, download the file yourself inside the VM with your credential and run it as your own file. Never put a credential into a setting, a command or the catalog page.

```sh
utm-cli create llama --base macos-27-arm64-r1 --app llama.cpp/b13526-r2 --env MODEL_PATH=/Users/vmuser/models/model.gguf
utm-cli start llama --no-app
utm-cli ssh llama
```

In the VM:

```sh
mkdir -p ~/models
read -rs TOKEN    # paste the token and press Return: it is not shown and not written to the shell history
printf 'header = "Authorization: Bearer %s"\n' "$TOKEN" | curl -fL --config - -o ~/models/model.gguf "https://huggingface.co/<owner>/<repository>/resolve/<commit>/<file>.gguf"
unset TOKEN
exit
```

Then `utm-cli start llama` starts the server with that file. The token is used for the one download and these steps store it nowhere: it goes to curl on standard input, so it is in no command line that another process could read. The model file stays in the VM.

The owner of the Mac can read everything in the VM. The VM keeps what you put on its disk until the VM is removed, and a replacement VM starts without it: repeat these steps there. utm-cli and the catalog page take no credential and deliver none; `--secret NAME` only records that a variable is one you set in the VM: a value given for it is refused, and the VM's environment file gets no line for it, not even the recipe's default.

## Settings

| Setting | Default | Meaning |
| --- | --- | --- |
| `MODEL_URL` (`r2`) | Qwen3.5-2B Q4_K_M | GGUF file to download on first start |
| `MODEL_PATH` | empty in `r2` | Your own GGUF file in the VM; replaces the download |
| `CONTEXT_SIZE` | `4096` | Context in tokens. Changing it does not change the model |
| `PORT` | `8080` | Port on the VM's loopback address |
| `METAL_SHIM` | `on` | `off`: stock Metal, for diagnostics only |
| `LOG_VERBOSITY` | `3` | `4` also logs the GPU device and the layers it runs |

Settings are fixed when the VM is created: `utm-cli create ... --env CONTEXT_SIZE=8192`. A VM with other settings is a new VM: `utm-cli replace llama --as llama2 --env CONTEXT_SIZE=8192`. mise hands every variable of the environment file to the server, so a variable of your own, such as `--env LLAMA_ARG_THREADS=4`, is accepted too.

## Connect

The server listens on the VM's loopback address only and has no authentication. `utm-cli start` forwards it to the Mac's loopback address and prints the addresses:

```
API        http://127.0.0.1:8080/v1  verified: answers (HTTP 200 at the recipe's check /v1/models)
WEB_UI     http://127.0.0.1:8080/  verified: answers (HTTP 200 at /)
```

`verified` means a request succeeded that succeeds only on a working interface. `/v1` is the base address for clients, and the server answers 404 to a plain request there whether or not a model is loaded, so revision `b13526-r2` declares the request that shows the API works: `UTM_CHECK_API=/models` in its `.env.example`. The `r1` revision declares no interface and no check: utm-cli forwards and checks nothing for it. utm-cli 0.7.0 or later asks `/v1/models` at `start`, `status`, `restart` and `replace`, with nothing for you to type, and the address for clients stays `/v1`. An earlier utm-cli runs the same recipe without that check and reports the API as `reachable: not verified`. `utm-cli replace` therefore needs 0.7.0 or later for this recipe.

`/v1/models` answers 200 once the server serves. `utm-cli replace` keeps a new VM only when every interface is verified. A request that returns text, as below, is still the only proof that the model answers; utm-cli never sends one as a check.

On first start the address answers once the model is downloaded and loaded. If port 8080 is in use on the Mac, another is taken and printed; `utm-cli start llama --port 8080=18080` fixes one.

```sh
curl -s http://127.0.0.1:8080/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"What is the capital of France? One word."}],"max_tokens":800}'
```

The answer is JSON with the text in `choices[0].message.content` and the token counts in `usage`. The default model reasons before it answers, and the reasoning counts against `max_tokens`: with a small limit the answer comes back empty, with `finish_reason` `length`. 800 tokens were enough for this question. The application's addresses are on the Mac; the VM's desktop (Screen Sharing) is a separate service with its own port and is not needed for the API. From another computer, use an access profile ([remote access](https://github.com/romancone/utm-cli/blob/main/docs/remote-access.md)).

## By hand, without `create --app`

For a VM made with `utm-cli copy create`, as in [Build the macOS image](../../../docs/build-macos.md), with your own model and revision `b13526-r1`.

Copy the recipe and your model into the VM. `copy list` shows the VM's address in its last column; the VM's key is in `~/utm-data/instances/my-mac`:

```bash
vm=$(utm-cli/.build/release/utm-cli copy list | awk -F'\t' '$1 == "my-mac" {print $5}')
to_vm() { scp -r -i ~/utm-data/instances/my-mac/key -o IdentitiesOnly=yes -o UserKnownHostsFile=~/utm-data/instances/my-mac/known_hosts "$@"; }
utm-cli/.build/release/utm-cli copy ssh my-mac 'mkdir -p ~/models'
to_vm utm-recipes/apps/macos/llama.cpp/b13526-r1 "vmuser@${vm}:llama.cpp"
to_vm ~/Downloads/model.gguf "vmuser@${vm}:models/"
```

In the VM (`utm-cli copy ssh my-mac`), write your settings and select the application:

```bash
cp ~/llama.cpp/.env.example ~/llama.cpp.env
nano ~/llama.cpp.env        # set MODEL_PATH; change only the lines you need
utm-app-select ~/llama.cpp --env-file ~/llama.cpp.env
tail -f ~/Library/Logs/utm-base-app.log
```

`utm-app-select` installs the pinned application, starts it and starts it again at every login of the VM. To change a setting, edit that line of your file and run `utm-app-select` again; the other values stay as they are. Then, in the VM:

```bash
curl -s http://127.0.0.1:8080/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"What is the capital of France?"}],"max_tokens":800}'
```

Only one application runs in a VM at a time.

The checks under "Check that it works" apply to this VM too: run the `curl` request and the `grep` in the VM itself, through `utm-cli copy ssh my-mac`, where the examples say `utm-cli ssh llama`. This VM has no forward to the Mac; restart it with `utm-cli copy stop my-mac` and `utm-cli copy start my-mac`.

## Notebooks

The recipe installs no notebook server and no kernel. From a notebook, use the HTTP API above with any OpenAI-compatible client.

## Check that it works

- A request as above returns text: that is the check that counts.
- The GPU: `utm-cli ssh llama 'grep -e utm-metal-shim -e LumeMetalCapabilities ~/Library/Logs/utm-base-app.log'` shows the shim in use; with `LOG_VERBOSITY=4` the log also has `offloaded N/N layers to GPU`.
- After `utm-cli restart llama` the same request works again without a new download.

## Limits

- The GPU path is Metal through the base's capability shim. On stock Metal (`METAL_SHIM=off`) llama.cpp does not accept the GPU of a VM; that setting is for diagnostics.
- A user must be signed in at the VM's console for the GPU to be available; the base signs `vmuser` in by itself.
- Tested on one Mac, an Apple M4 with 16 GB, with the default model in a 6144 MiB VM. Other Macs, models and sizes are untested.
- The API and the chat page have no login. They listen on the VM's loopback address only; anyone who can use the Mac can use them.
- The model is on the VM's disk: removing or replacing the VM deletes it. The new VM downloads the default model again; a GGUF file of your own (`MODEL_PATH`) is not downloaded: copy it into the new VM again.
- llama.cpp has its own license (MIT), and so does the model you run.

Measured results for exact revisions and bases are in [docs/results](../../../docs/results/). Shared steps are in the [walkthrough](../../../docs/walkthrough.md).
