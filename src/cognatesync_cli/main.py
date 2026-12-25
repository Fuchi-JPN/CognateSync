"""CognateSync command line entry point."""

from __future__ import annotations

import click

from cognatesync_cli.commands import (
    audit,
    gate,
    glossary,
    i18n,
    init,
    job,
    ledger,
    mcp,
    mirror,
    package,
    projects,
    report,
    rules,
    serve,
    spec,
    status,
    verify,
)
from cognatesync_core import __version__


@click.group()
@click.version_option(__version__, "--version", prog_name="cognatesync")
def cli() -> None:
    """CognateSync: auditable multilingual source generation."""


cli.add_command(init.init_cmd)
cli.add_command(rules.rules_cmd)
cli.add_command(audit.audit_cmd)
cli.add_command(gate.gate_cmd)
cli.add_command(glossary.glossary_group)
cli.add_command(i18n.i18n_group)
cli.add_command(ledger.ledger_group)
cli.add_command(status.status_cmd)
cli.add_command(mirror.mirror_cmd)
cli.add_command(verify.verify_cmd)
cli.add_command(package.package_cmd)
cli.add_command(projects.projects_group)
cli.add_command(report.report_cmd)
cli.add_command(serve.serve_cmd)
cli.add_command(job.job_group)
cli.add_command(mcp.mcp_cmd)
cli.add_command(spec.spec_cmd)


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
