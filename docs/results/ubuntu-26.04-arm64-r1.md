# Results: Ubuntu 26.04 ARM64 r1

**Superseded, 2026-12-22.** The archive in the first table (SHA-256 `4768740f…`) contained a guest firewall that the recipe no longer sets up. It was never published and is kept as history. The current candidate and its results are in [Second candidate](#second-candidate-2026-12-22).

Tested on 2026-12-22, before publication, with the archive that this catalog lists. Results apply to these exact versions only.

| Item | Value |
| --- | --- |
| Archive | `ubuntu-26.04-arm64-r1-utm.zip`, 1,105,268,329 bytes, SHA-256 `4768740fac0a1705cf02c6ce472f44e1d9f003c78ca47c1050c439c803ce6747` |
| Manifest and bundle | `ubuntu-26.04-arm64-r1.manifest.json`, SHA-256 `a6d414362dcf44d477586202b1a0180efde00728ac67917e0d4b58715c63c8f2`; bundle tree digest `882d1acc940c2bab29ccca9462eab3934d5de7693a331377afba25173889aeae` |
| Recipe commit | `98bf3fc32acd217170223f4bdac0a99de888498f` |
| Builder and verifier | utm-cli `9deaa09e2c82a221be0b210ec52f213fb94d3c95`, version 0.3.0, `builder/` tree `b9b6628d41687b3de37a41be527e584c14b3402e`, unchanged |
| Mac | Apple M4, 16 GB, macOS 27.3 (26C62), stock UTM 5.0.9 |
| VM | 4 cores, 6 GB, kernel 7.0.0-48-generic, Mesa 26.2.4-1ubuntu1~26.04.1, Docker 29.1.3, Compose 2.40.3+ds1-0ubuntu1 |

## Base

The archive was built from clean checkouts. The builder's 59 offline tests passed. `builder/ubuntu/verify --clone` then passed all 80 checks on two clones, made one after the other from an unbooted template:

- Each clone had its own VM UUID, MAC address, machine ID, instance ID, host name and SSH host keys. They stayed the same after a restart.
- UTM gave both clones the template's MAC address. The verifier refused it and set a new one before the first start; the walkthrough has the same step.
- The template never started, and the archive and the sealed bundle were unchanged at the end.

A third clone booted without any application input. It had no container or container image, its Vulkan device was `Virtio-GPU Venus (Apple M4)`, and a container could reach a public HTTPS address.

## llama.cpp b13499-r1

On the third clone, with `compose.yaml` and `.env.example` from the catalog and Qwen2.5 0.5B Instruct (Q4_K_M GGUF, SHA-256 `74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db`):

| Check | Result |
| --- | --- |
| "What is the capital of France?" | "The capital of France is Paris." |
| Device and layers in the llama.cpp log | `Virtio-GPU Venus (Apple M4)`, 25 of 25 layers offloaded |
| Speed after the first request | 99 to 105 generated tokens per second in three requests |
| API address | `127.0.0.1:8080` in the VM only |
| `CONTEXT_SIZE` from 4096 to 8192 | The server reports 8192 and the same model path; the model file is unchanged and still answers |
| Empty `LLAMA_MODEL` | Refused by Compose |
| Missing `MODELS_DIR` | Refused by Docker; the folder is not created |
| GPU device taken away | llama.cpp does not start; the GPU check fails |

The recipe was copied into the VM from the checkout, since it was not published yet. VM settings were made through UTM's scripting interface, not by clicking.

## Portable checks

The offline catalog tests, the catalog check and the cloud-init schema check passed on macOS and in the Ubuntu VM. Hosted GitHub Actions had not run at this point.

## Second candidate, 2026-12-22

This candidate replaces the one above. It is not published.

- The recipe no longer sets up a guest firewall. Ubuntu's and Docker's default network rules apply, and whoever creates a VM decides its firewall policy.
- The builder no longer records values that nothing read, and its seal no longer repeats checks that the cleanup commands already enforce. It runs no `nft` command.

| Item | Value |
| --- | --- |
| Archive | `ubuntu-26.04-arm64-r1-utm.zip`, 1,105,464,937 bytes, SHA-256 `7550bbb56d6934e496e5a713aef4b5eb1052d90adde2abe01e91f2ea715cbd60` |
| Manifest and bundle | `ubuntu-26.04-arm64-r1.manifest.json`, SHA-256 `c9f53877619a84c0cc8b632da9b50823fd9bd25fdc2f1f4cf61b46e7d363a646`; bundle tree digest `8b87ede388507fbc1ac3037fd9247ced938625bc4badb819a279a4c60e759c57` |
| `SHA256SUMS` | SHA-256 `fd134ce68d74a07a18d0377785af3c5678f73c342cb6d822e01475d6b100c8da` |
| Recipe commit | `54ddc3dc68c05ece01c19daee3ae16bb532e2a05`; cloud-init document SHA-256 `85aabded776d3e06ebc1458011240b3d44fe12ef3bb09dc39a623c87f751713a` |
| Builder and verifier | utm-cli `e9be75be4c5c4f7bc89b12fff22c15453b3d6aac`, version 0.3.0, `builder/` tree `518ae6afb3540c59aaadaf701e873b81873609b7` |
| Mac | Apple M4, 16 GB, macOS 27.3 (26C62), stock UTM 5.0.9 |
| VM | 4 cores, 6 GB, kernel 7.0.0-48-generic, Mesa 26.2.4-1ubuntu1~26.04.1, Docker 29.1.3, Compose 2.40.3+ds1-0ubuntu1; the same 699 package versions as the first candidate |

### Commands

Both repositories were clean checkouts of the commits above. `$O` is the output folder and `$N` is `ubuntu-26.04-arm64-r1`.

```bash
Tests/builder/run
builder/ubuntu/build --source-url "$url" --serial 20261212 --sha256 "$sha" \
  --cloud-init utm-recipes/base-image/ubuntu/26.04/r1/cloud-init.yaml --revision r1 --output "$O"
builder/ubuntu/verify --clone --archive "$O/$N-utm.zip" --manifest "$O/$N.manifest.json" --sealed "$O/$N.utm"
builder/ubuntu/verify --archive "$O/$N-utm.zip" --manifest "$O/$N.manifest.json" --sealed "$O/$N.utm" --gguf qwen2.5-0.5b-instruct-q4_k_m.gguf
python3 catalog/test_catalog.py
python3 catalog/catalog.py site <new folder> --assets <folder with the three release files>
```

### Base

| Check | Result |
| --- | --- |
| Builder offline tests | 59 passed, 0 failed, none skipped |
| Build | 194 seconds; the seal confirmed its 7 checks |
| `verify --clone`, two clones of an unbooted template | 80 checks passed, 159 seconds |
| `verify`, two direct imports with the GPU workload and the Compose check | 73 checks passed, 270 seconds |

- Each clone had its own VM UUID, MAC address, machine ID, instance ID, host name and SSH host keys. They stayed the same after a restart, and so did the data written before it.
- UTM again gave both clones the template's MAC address; the verifier refused it and set a new one before the first start.
- The template never started. The archive and the sealed bundle were unchanged after every run.
- Direct imports keep the archive's VM identifier and so share a machine ID, as the builder's guide documents. Their host keys, instance IDs and host names differed.

A further clone booted without any application input, 26 seconds to the first SSH login. It had no container or container image and its Vulkan device was `Virtio-GPU Venus (Apple M4)`. Names resolved and a public HTTPS address answered, both from the VM and from a container.

### llama.cpp b13499-r1

On that clone, with the unchanged `compose.yaml` and `.env.example` and the same model as before (Qwen2.5 0.5B Instruct, Q4_K_M GGUF, SHA-256 `74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db`), context size 4096:

| Check | Result |
| --- | --- |
| "What is the capital of France?" | "The capital of France is Paris." |
| Device and layers in the llama.cpp log | `Virtio-GPU Venus (Apple M4)`, 25 of 25 layers offloaded |
| API address | `127.0.0.1:8080` in the VM only. The VM's network address refuses the port. From the Mac it answers through an SSH tunnel and not without one |

Speed, in generated tokens per second. The cold request is the first one after the server starts: the question above, 36 prompt tokens and 8 generated tokens. Each warm request generates 64 tokens from "The capital of France is" with the prompt cache off, as in the first candidate's run.

| Run | Server ready | Cold request | Warm requests | Warm median |
| --- | --- | --- | --- | --- |
| This candidate, run 1, first boot | 10 s | 8.8 (1.2 s in all) | 93.5, 93.6, 94.8, 95.7, 97.2 | 94.8 |
| This candidate, run 1, after a VM restart | 9 s | 9.1 (1.2 s) | 98.3, 95.9, 98.2, 95.5, 98.8 | 98.2 |
| This candidate, run 2, first boot | 12 s | 7.2 (1.6 s) | 94.1, 94.5, 95.6, 90.8, 94.6 | 94.5 |
| This candidate, run 2, after a VM restart | 10 s | 8.6 (1.2 s) | 97.1, 94.1, 95.1, 97.3, 94.3 | 95.1 |
| First candidate, measured again, first boot | 10 s | 8.1 (1.3 s) | 93.4, 93.9, 93.3, 95.1, 96.0 | 93.9 |
| First candidate, measured again, after a VM restart | 10 s | 9.1 (1.2 s) | 93.3, 94.3, 93.2, 93.7, 95.5 | 93.7 |

The warm medians are 94.5 to 98.2, below the 99 to 105 of the first candidate's three requests earlier that day. The image is not the cause: the first candidate, measured again between the two runs of this one on fresh clones, gave 93.7 and 93.9. The Mac reported no thermal or performance warning. The verifier's own workload (context size 2048, cold request of 12 tokens) gave warm medians of 93.4 and 95.4 on the two direct imports, with cold requests at 15.5 and 13.3.

### Not repeated

- The `CONTEXT_SIZE` change, the empty `LLAMA_MODEL`, the missing `MODELS_DIR` and the run without the GPU device. The application files are the same as in the first candidate.
- VM settings were again made through UTM's scripting interface, not by clicking.

### Portable checks

The 17 offline catalog tests pass on macOS (Python 3.15.3 and 3.9.6) and in the Ubuntu VM (Python 3.14.4), where the catalog check and the cloud-init schema check pass too. With this candidate's three files the download page offers one download. With the first candidate's files it offers none and reports the mismatch. With no release it offers none.
