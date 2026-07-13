"""Command-line interface for the Task Automation Agent.

Commands:
    auto email   --limit 10 [--all] [--in-progress] [--no-tasks]
    auto scrape  <url> --instructions "..."
    auto run-all
    auto dashboard
    auto config-check
    auto init-db
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from auto import __version__
from auto.config import get_settings
from auto.logging_config import get_logger, setup_logging

# Reconfigure stdout/stderr to replace unencodable characters (like emojis)
# with a replacement character rather than raising a UnicodeEncodeError on legacy Windows consoles.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(errors="replace")

app = typer.Typer(
    add_completion=False,
    help="API-first Task Automation Agent (Gemini default).",
    no_args_is_help=True,
)
console = Console()
logger = get_logger(__name__)


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"task-automation-agent {__version__}")
        raise typer.Exit()


@app.callback()
def _main(
    _version: Optional[bool] = typer.Option(
        None, "--version", callback=_version_callback, is_eager=True,
        help="Show version and exit.",
    ),
) -> None:
    """Initialise logging for every command."""
    setup_logging()


# --------------------------------------------------------------------------- #
# email
# --------------------------------------------------------------------------- #
@app.command()
def email(
    limit: int = typer.Option(
        10, "--limit", "-n", help="Max emails to process."
    ),
    all_messages: bool = typer.Option(
        False, "--all", help="Include read emails (default: unread only)."
    ),
    in_progress: bool = typer.Option(
        False, "--in-progress",
        help="Mark extracted tasks as 'in progress' while processing.",
    ),
    no_tasks: bool = typer.Option(
        False, "--no-tasks", help="Analyse only; do not push tasks."
    ),
) -> None:
    """Fetch Gmail, summarise, and extract action items as tasks."""
    from auto.email_triage.processor import EmailProcessor

    processor = EmailProcessor()
    try:
        results = processor.process(
            limit=limit,
            unread_only=not all_messages,
            mark_in_progress=in_progress,
            push_tasks=not no_tasks,
        )
    except Exception as exc:  # noqa: BLE001
        console.print(f"[red]Email processing failed:[/red] {exc}")
        raise typer.Exit(code=1)

    if not results:
        console.print("[yellow]No new emails to process.[/yellow]")
        return

    for res in results:
        body = [f"[bold]Summary:[/bold] {res.analysis.summary}"]
        if res.analysis.action_items:
            body.append("\n[bold]Action items:[/bold]")
            for item in res.analysis.action_items:
                due = f" (due {item.due_date})" if item.due_date else ""
                body.append(
                    f"  • {item.title} "
                    f"[dim][{item.priority.value}/{item.status.value}]{due}[/dim]"
                )
        else:
            body.append("\n[dim]No action items.[/dim]")
        console.print(
            Panel(
                "\n".join(body),
                title=f"[cyan]{res.email.subject}[/cyan]",
                subtitle=f"from {res.email.sender}",
            )
        )

    total_tasks = sum(len(r.created_task_ids) for r in results)
    console.print(
        f"\n[green]Processed {len(results)} email(s); "
        f"created {total_tasks} task(s).[/green]"
    )


# --------------------------------------------------------------------------- #
# scrape
# --------------------------------------------------------------------------- #
@app.command()
def scrape(
    url: str = typer.Argument(..., help="URL to scrape."),
    instructions: str = typer.Option(
        ...,
        "--instructions",
        "-i",
        help='What to extract, e.g. "Extract the latest job postings".',
    ),
    no_csv: bool = typer.Option(False, "--no-csv", help="Skip CSV export."),
) -> None:
    """Scrape a URL and extract structured data with the LLM."""
    from auto.scraping.scraper import WebScraper

    scraper = WebScraper()
    try:
        outcome = scraper.scrape(url, instructions, save_csv=not no_csv)
    except Exception as exc:  # noqa: BLE001
        console.print(f"[red]Scrape failed:[/red] {exc}")
        raise typer.Exit(code=1)

    console.print(
        Panel(outcome.extraction.summary, title=f"[cyan]Summary — {url}[/cyan]")
    )

    items = outcome.extraction.items
    if items:
        table = Table(show_lines=False, header_style="bold magenta")
        headers: list[str] = []
        for row in items:
            for key in row:
                if key not in headers:
                    headers.append(key)
        for header in headers:
            table.add_column(header, overflow="fold")
        for row in items[:50]:  # cap console rows
            table.add_row(*[str(row.get(h, "")) for h in headers])
        console.print(table)
        console.print(f"[green]Extracted {len(items)} item(s).[/green]")
    else:
        console.print("[yellow]No items extracted.[/yellow]")

    if outcome.csv_path:
        console.print(f"[green]CSV saved to:[/green] {outcome.csv_path}")
    console.print(f"[dim]Stored in DB (scrape id {outcome.scrape_id}).[/dim]")


# --------------------------------------------------------------------------- #
# run-all
# --------------------------------------------------------------------------- #
@app.command(name="run-all")
def run_all(
    limit: int = typer.Option(10, "--limit", "-n", help="Emails to process."),
) -> None:
    """Run the full email pipeline (extend here for scheduled scrapes)."""
    from auto.email_triage.processor import EmailProcessor

    console.print("[bold]Running full automation pipeline…[/bold]")
    processor = EmailProcessor()
    results = processor.process(limit=limit)
    total_tasks = sum(len(r.created_task_ids) for r in results)
    console.print(
        f"[green]Done. {len(results)} email(s), {total_tasks} task(s).[/green]"
    )


# --------------------------------------------------------------------------- #
# dashboard
# --------------------------------------------------------------------------- #
@app.command()
def dashboard(
    port: int = typer.Option(8501, "--port", "-p", help="Streamlit port."),
) -> None:
    """Launch the optional Streamlit dashboard."""
    app_path = Path(__file__).resolve().parent.parent / "dashboard" / "app.py"
    if not app_path.exists():
        console.print("[red]Dashboard app not found.[/red]")
        raise typer.Exit(code=1)
    console.print(f"[green]Starting dashboard on http://localhost:{port}[/green]")
    try:
        subprocess.run(
            [
                sys.executable, "-m", "streamlit", "run", str(app_path),
                "--server.port", str(port),
            ],
            check=True,
        )
    except FileNotFoundError:
        console.print("[red]Streamlit not installed. Run: pip install streamlit[/red]")
        raise typer.Exit(code=1)
    except subprocess.CalledProcessError as exc:
        raise typer.Exit(code=exc.returncode)


# --------------------------------------------------------------------------- #
# config-check
# --------------------------------------------------------------------------- #
@app.command(name="config-check")
def config_check() -> None:
    """Show resolved config and which credentials are present."""
    settings = get_settings()
    cfg = settings.config
    sec = settings.secrets

    table = Table(title="Configuration", header_style="bold cyan")
    table.add_column("Setting")
    table.add_column("Value")
    table.add_row("LLM provider", cfg.llm.provider)
    table.add_row("Fallback order", ", ".join(cfg.llm.fallback_order) or "—")
    table.add_row("Gemini model", cfg.llm.gemini.model)
    table.add_row("Task backend", cfg.tasks.backend)
    table.add_row("Database", str(settings.database_path()))
    console.print(table)

    def mark(value: Optional[str]) -> str:
        return "[green]set[/green]" if value else "[red]missing[/red]"

    creds = Table(title="Credentials", header_style="bold cyan")
    creds.add_column("Key")
    creds.add_column("Status")
    creds.add_row("GEMINI_API_KEY", mark(sec.gemini_api_key))
    creds.add_row("ANTHROPIC_API_KEY", mark(sec.anthropic_api_key))
    creds.add_row("OPENAI_API_KEY", mark(sec.openai_api_key))
    creds.add_row("GROK_API_KEY", mark(sec.grok_api_key))
    creds.add_row("GMAIL_ADDRESS", mark(sec.gmail_address))
    creds.add_row("GMAIL_APP_PASSWORD", mark(sec.gmail_app_password))
    creds.add_row("TODOIST_API_TOKEN", mark(sec.todoist_api_token))
    creds.add_row("NOTION_API_KEY", mark(sec.notion_api_key))
    creds.add_row("NOTION_DATABASE_ID", mark(sec.notion_database_id))
    console.print(creds)


# --------------------------------------------------------------------------- #
# init-db
# --------------------------------------------------------------------------- #
@app.command(name="init-db")
def init_db() -> None:
    """Create the SQLite database and schema."""
    from auto.storage.database import Database

    settings = get_settings()
    db = Database(settings.database_path())
    db.close()
    console.print(f"[green]Database ready at {settings.database_path()}[/green]")


if __name__ == "__main__":  # pragma: no cover
    app()
