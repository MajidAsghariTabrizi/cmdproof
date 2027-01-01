# Hello CLI: a third-party CmdProof adapter

This is a separate, installable Python package, not a built-in CmdProof spec.
It contains a tiny real `hello-cli greet` command with `--name NAME` and
`--shout`. Its adapter only imports the public `cmdproof.models` API; it
describes the command and does not run it.

## Try it in an isolated environment

From the CmdProof repository root, create a fresh virtual environment
(Python 3.11 or newer):

```sh
python -m venv .venv-adapter
# POSIX:
. .venv-adapter/bin/activate
```

On Windows PowerShell, activate with:

```powershell
.\.venv-adapter\Scripts\Activate.ps1
```

The following commands work in both shells after activation:

```sh
python -m pip install -e . -e examples/adapters/hello-cli
hello-cli greet --help
hello-cli greet --name x --shout
cmdproof list
cmdproof check "hello-cli greet --name x"
cmdproof check "hello-cli greet --nmae x"
```

The real greeting command prints `HELLO, X!`. The list includes `hello-cli`
(version 0.1.0); the first check returns `VALID` with exit code 0, and the
misspelled option returns `INVALID` with exit code 1. Neither check runs
`hello-cli`; it only validates the command string. The example requires no
service, API key, or network connection when running.

Run the included offline smoke tests from the repository root (standard
library `unittest`, no extra test dependency):

```sh
python -m unittest discover -s examples/adapters/hello-cli/tests -v
```

For a strictly offline installation, prepare a wheelhouse on a connected
machine with the same Python/platform first (use the repository checkout to
build the local projects, not a published example):

```sh
python -m pip wheel --wheel-dir wheelhouse . examples/adapters/hello-cli hatchling editables
```

Copy the checkout and wheelhouse to the offline machine. In the fresh,
activated environment, install the local build backend and editable-build dependency from the wheelhouse
and install the projects in editable mode, without contacting an index:

```sh
python -m pip install --no-index --find-links wheelhouse hatchling editables
python -m pip install --no-index --find-links wheelhouse --no-build-isolation -e . -e examples/adapters/hello-cli
```

Then run the same commands above; no network or help probe is needed.

## How discovery works

Nothing changes in CmdProof's source or built-in registry. Installing this
package registers the module in the standard Python entry-point group:

```toml
[project.entry-points."cmdproof.adapters"]
hello-cli = "hello_cli.adapters"
```

CmdProof loads the module via the entry point and calls its no-argument
`load_specs()` function. Alternatively, a `"module:object"` entry point is
supported if that object exposes a callable `load_specs()` attribute;
pointing directly at the loader function does not meet this contract.

The adapter constructs a `CommandSpec`, including its source reference and
verified version, and returns a list containing its JSON-compatible dict.
The definitions are backed by the real parser in
[`src/hello_cli/cli.py`](src/hello_cli/cli.py). For a real external adapter,
derive the options from verified help output or official documentation, and
update the source and tested version when its CLI changes. See
[Command specifications](../../../docs/COMMAND_SPECIFICATIONS.md#plugin-adapters).

As with any installed Python plugin, entry-point loading imports code.
Only install adapters you trust; the validation result is not an execution
approval or a security boundary.

To remove this example adapter from the virtual environment:

```sh
python -m pip uninstall cmdproof-hello-cli-example
```
