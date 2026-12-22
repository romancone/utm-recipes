# Catalog contract

[`catalog/catalog.json`](catalog/catalog.json) lists every base image and application recipe with its pins, its digests and what was tested. Tools read that file. It is generated; nobody edits it by hand.

| File | Role |
| --- | --- |
| `base-image/ubuntu/sources` | One line per base: `<release>-<arch>-<revision>=<serial> <Canonical URL> sha256:<digest>` |
| `base-image/ubuntu/<release>/r<N>/cloud-init.yaml` | The build-only document of a base. The folder holds nothing else. |
| `apps/ubuntu/<app>/<upstream release>-r<N>/` | `compose.yaml` and, if needed, `.env.example`. Three files is the limit for any future kind of recipe, hidden and nested ones included. |
| `docs/catalog/records.json` | What cannot be derived from the recipes: state, frozen digests, builder pin, artifact digests and compatibility results. Edited by hand. |
| `docs/catalog/catalog.py` | Generates `catalog.json` from the files above and checks everything on this page. |

## Revisions

A base and an application have separate revisions. A revision never changes: `records.json` holds the digests of its files, and everything in a release tag is compared with that tag. Any changed input, urgent fixes included, needs a new revision.

## States and results

| State of a revision | Meaning |
| --- | --- |
| `stable` | Can be selected, and can appear in a channel. |
| `experimental` | Can be selected only by exact version and with an explicit opt-in. |
| `legacy` | Can be selected only by exact version. |
| `withdrawn` | Cannot be selected. Its files and its record stay. |

Each pair of base and application has its own result: `untested` until there is evidence, then `tested` or `incompatible`. A result names the exact archive digest and the runtime it was obtained with, and links to the evidence. It says nothing about other pairs or runtimes.

## Selection

Select the operating system and base first, then an optional application. `catalog.py select` is the reference:

- **`latest`** is computed: the newest release, then the newest revision, that is stable, tested and has an artifact. For an application, the newest stable one tested on the selected base. If the newest is withdrawn, `latest` moves to the next eligible one.
- **`recommended`** is a decision recorded in `records.json`. It becomes empty when its target is no longer eligible. It never moves by itself.
- The default is `recommended`. Both channels can be empty. If the default is empty, nothing is chosen instead: select `latest` or an exact version.

```bash
python3 docs/catalog/catalog.py select --os ubuntu --base ubuntu-26.04-arm64-r1 --app llama.cpp --app-version latest
```
