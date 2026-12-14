# utm-recipes

Reproducible recipes for running macOS and Linux virtual machines on Apple Silicon with [UTM](https://mac.getutm.app/).

**Project status — catalog scaffold.** No recipe has been released yet. Development releases will contain recipes and local verification steps. Building versioned VM images is a later milestone. The catalog below describes planned coverage, not tested compatibility.

## Planned catalog

Browse by use case. Each application has one recipe and may appear in multiple groups. Each guest variant is verified independently.

| Group | Candidate recipes |
| --- | --- |
| AI and ML frameworks | PyTorch, Jupyter |
| Text generation | llama.cpp, Ollama, MLX-LM |
| Image and video generation | ComfyUI, DiffusionKit |
| AI agents | Coding agent environments |
| Batch data processing | Python, Spark |
| Speech transcription | whisper.cpp, MLX Whisper |
| Fine-tuning | MLX-LM, PyTorch |
| Virtual computing | macOS desktop, Linux desktop |
| GPU programming | Metal, Vulkan |
| Graphics rendering | Blender |
| Apple development | Xcode, iOS Simulator |

## First recipe target

| Recipe | Guest | Compute target | Status |
| --- | --- | --- | --- |
| llama.cpp | macOS arm64 | Metal | Planned |
| llama.cpp | Linux arm64 | Vulkan | Planned |

A working example should let a reader set up the guest, run a small public model, verify a local response and confirm the actual compute device. Record the tested hardware, UTM version, guest release and any manual steps.

## Proposed layout

```text
base/                     Guest OS preparation
shared/                   Reusable local setup and checks
recipes/
  llama.cpp/
    README.md             Prerequisites, use and verification
    recipe.yaml           Catalog metadata
    versions              Pinned dependencies and checksums
    macos/                Guest-specific setup
    linux/                Guest-specific setup
    verify.sh             Local smoke test
```

Add directories as working examples land. Keep shared files independent of any particular deployment.

## Recipe metadata

The proposed `recipe.yaml` describes a recipe for catalog and build tools. UTM does not import it. Use [UTM's supported automation interfaces](https://docs.getutm.app/scripting/scripting/) for VM operations. Keep guest OS, UTM virtualization backend and application compute backend distinct.

```yaml
schema_version: 1
name: llama.cpp
categories: [text-generation]
variants:
  macos:
    arch: arm64
    compute: metal
  linux:
    arch: arm64
    compute: vulkan
```

## Contributing

Submit a focused pull request with reproducible local steps and sanitized results. Include dependency sources and checksums. Keep generated VM bundles, disk images, credentials, personal settings and deployment-specific configuration out of Git.

## License

[Apache License 2.0](LICENSE). Third-party software, operating systems and model weights retain their own licenses.
