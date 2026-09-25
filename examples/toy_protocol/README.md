# Toy protocol fixture

This directory is a complete, self-contained package that the six gate families
can be run against. It has nothing to do with any real study, and it is small
enough to read in a few minutes.

Everything here is synthetic. `data/measurements.csv` was generated from the
recipe recorded in `contract.json` under `data.generator`, and
`env/CROSS_ENVIRONMENT.json` is a fixture record in the shape that a real
cross-environment comparison would take. Neither file records a measurement or
an observed run. Both declare that about themselves.

## What is here

| Path | Role |
| --- | --- |
| `PROTOCOL_BODY.md` | the plan; the first thirty-six lines are the frozen prefix |
| `contract.json` | the one place a pre-specified value is written down |
| `data/measurements.csv` | the synthetic table the plan refers to |
| `CLAIMS_REGISTRY.csv` | one row per claim, each with a `does_NOT_support` cell |
| `WORDING_BANLIST.txt` | phrasings that fail a gate instead of surviving review |
| `env/CROSS_ENVIRONMENT.json` | the cross-environment comparison record |
| `gates/gate_spec.json` | the gate specification: seven gates over six families |
| `SHA256SUMS.manifest` | the shipped file set, declared once, with digests |
| `SEAL.json` | the digest of the manifest, kept outside the manifest |
| `expected_outputs/` | committed reports for byte-for-byte comparison |

## Run it

From the repository root, with nothing installed:

```
python3 -m pahf check  --package-root examples/toy_protocol
python3 -m pahf mutate --package-root examples/toy_protocol
```

To confirm that a fresh run agrees with what is committed here:

```
bash scripts/reproduce_expected_outputs.sh --check
```

## Two exclusions worth knowing about

`SEAL.json` and `expected_outputs/` are outside the tracked file set, and this
is declared in `gates/gate_spec.json` under `exclude`, not left implicit.

The reason is the same in both cases: a file cannot record a digest that
depends on itself. The manifest cannot hold its own digest, so the seal sits
outside it. A gate report states how many paths the manifest declares, so
declaring the gate report inside the manifest would make the report's own
digest an input to the number the report prints.

Every gate that relies on the tracked set says so in its `does_not_check`
field, and the exclusions are named there.
