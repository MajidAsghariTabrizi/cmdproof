"""Third-party adapter: return specs using only CmdProof's public models."""

from __future__ import annotations

from cmdproof.models import CommandSpec, OptionSpec, SpecSource, SubcommandSpec


def load_specs() -> list[dict]:
    """Called by CmdProof via the installed cmdproof.adapters entry point."""
    spec = CommandSpec(
        name="hello-cli",
        executable="hello-cli",
        description="A tiny greeting CLI",
        version_tested="0.1.0",
        version_range="==0.1.0",
        source=SpecSource(
            type="verified-adapter",
            references=["examples/adapters/hello-cli/src/hello_cli/cli.py"],
            verified_version="0.1.0",
            notes="Arguments defined by the included parser; see hello-cli greet --help.",
        ),
        subcommands={
            "greet": SubcommandSpec(
                name="greet",
                description="Print a greeting",
                options=[
                    OptionSpec(long="--name", takes_value=True, value_name="NAME", description="Name to greet"),
                    OptionSpec(long="--shout", description="Print in uppercase"),
                ],
            )
        },
    )
    return [spec.model_dump(mode="json")]
