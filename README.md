# backdrivelabs

Robot learning environments packaged as [Harbor](https://harborframework.com) tasks.

| Environment | What it is | Tasks | Status |
| :-- | :-- | :-- | :-- |
| [`robodojo/`](robodojo/README.md) | [RoboDojo](https://github.com/RoboDojo-Benchmark/RoboDojo) simulation benchmark: a coding agent writes a bimanual manipulation policy, scored by success rate in Isaac Sim | 54 | Untested |
| [`robotwin/`](robotwin/README.md) | [RoboTwin 2.0](https://github.com/RoboTwin-Platform/RoboTwin) simulation benchmark: a coding agent writes a bimanual manipulation policy, scored by success rate in SAPIEN, in clean and domain-randomized settings | 100 | Untested |
| [`robolab/`](robolab/README.md) | [RoboLab](https://github.com/NVlabs/RoboLab) simulation benchmark (RoboLab-120): a coding agent writes a policy for a Franka arm in the DROID setup, scored by success rate in Isaac Lab | 120 | Untested |

Each environment directory holds a `tasks/` folder of Harbor tasks (`task.toml`, `instruction.md`, `environment/`, `tests/`, `solution/`) and a README covering how to build, run and publish it.

## License

Apache 2.0, see [LICENSE](LICENSE). Upstream benchmarks keep their own licenses.
