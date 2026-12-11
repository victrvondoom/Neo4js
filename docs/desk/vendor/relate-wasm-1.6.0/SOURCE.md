# Vendored Relate WebAssembly engine

These files are an unmodified copy of [`@relate/relate-wasm` 1.6.0](https://www.npmjs.com/package/@relate/relate-wasm/v/1.6.0), the same engine version as the `relate-db==1.6.0` Python wheel used by the CLI. The package is published under the Apache License 2.0, included here as [LICENSE](LICENSE). Its [README](README.md) documents the API.

The npm tarball matched the registry integrity value `sha512-pmGhfJ10eF9eFI8zBDYm80diFOCn3FDmzLXYEMHfz2UZnVrsVxN+gpl3kn9H7Fx7REV0dOSmkA3FkMR72BqyXQ==` before extraction. `python -m unittest tests.test_desk` checks these SHA-256 values:

| File | SHA-256 |
| --- | --- |
| relate.js | `34042ab1c6f0932ab43e2ea35934869a0e7601f980c292d936b4031311d396df` |
| relate_bg.wasm | `6f8fbec6a0d2cbd472ca7d035263055931bed21b054c5f26ba77e65c8048e23f` |
| envelope.js | `d8f6cc32068bc491d51b490cc07f3c7b91fa01af271cdcc0233d0a8939c32f7c` |
| snippets/relate-wasm-790feba5c64d2149/js/opfs.js | `493a1c8d8a761ead191addd9701a2dd15276db250cda2323ad3659c1c9c7474e` |

The browser desk uses the in-memory `RelateDb` on the page thread. It does not open OPFS storage.
