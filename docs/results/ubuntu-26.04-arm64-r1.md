# Results: Ubuntu 26.04 ARM64 r1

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
