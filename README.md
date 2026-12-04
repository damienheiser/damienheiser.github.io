# Damien Heiser / After Hours

[Open the portfolio](https://damienheiser.github.io/) · [Original After Hours board](https://damienheiser.com/) · [GitHub profile README](https://github.com/damienheiser/damienheiser/blob/main/README.md)

The introduction and directory ship as ordinary HTML. The lettering comes from the original After Hours board. A deferred WebAssembly module uses the Nocturne SDK for the star field and animated ink. [Nocturne SDK v2.0.0](https://github.com/arf-io/nocturne-sdk/tree/11319d3274b3a1a529a75c243d190b841bcd0028)

The refresh workflow is scheduled daily at 08:23 UTC. You can also run **Publish Afterhours** from the Actions tab. The checked-in snapshot includes personal originals, public Augment Research Foundry originals, contributed forks, and upstream contributions. The directory links to public evidence of the contributions.

## Build locally

Use Python 3.10 or newer. The first two commands render the checked-in snapshot. The third serves it locally.

```sh
python3 -m pip install -r requirements.txt
python3 scripts/render.py
python3 -m http.server 8000
```

To refresh the snapshot first, run `python3 scripts/sync.py` with a signed-in GitHub CLI or a `GH_TOKEN` that can read public repositories.

GitHub Pages serves the static files on the `gh-pages` branch. After rendering, a maintainer can run `bash scripts/publish.sh` from the repository to publish that version.
