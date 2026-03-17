"""Rich-based terminal rendering for grok-cli."""

from __future__ import annotations

import sys

from rich.console import Console
from rich.live import Live
from rich.markdown import Markdown
from rich.panel import Panel
from rich.text import Text
from rich.theme import Theme

from .client import StreamChunk, Usage

GROK_THEME = Theme({
    "grok.prompt": "bold green",
    "grok.response": "white",
    "grok.error": "bold red",
    "grok.info": "cyan",
    "grok.dim": "dim",
    "grok.reasoning": "dim italic yellow",
    "grok.search": "bold magenta",
})

console = Console(theme=GROK_THEME)


def print_welcome(model: str, search: bool) -> None:
    search_badge = " [magenta][LIVE SEARCH][/magenta]" if search else ""
    console.print(
        Panel(
            f"[bold cyan]grok-cli v0.1.0[/bold cyan]\n"
            f"Model: [green]{model}[/green]{search_badge}\n"
            f"Type [green]/help[/green] for commands, [green]/exit[/green] to quit",
            title="[bold]Grok[/bold]",
            border_style="cyan",
            padding=(1, 2),
        )
    )
    console.print()


def print_error(msg: str) -> None:
    console.print(f"[grok.error]Error:[/grok.error] {msg}")


def print_info(msg: str) -> None:
    console.print(msg)


def print_command_result(result: str) -> None:
    console.print(result)


def print_usage(usage: Usage) -> None:
    console.print(
        f"[dim]tokens: {usage.prompt_tokens} in / {usage.completion_tokens} out "
        f"({usage.total_tokens} total)[/dim]"
    )


def render_streaming(chunk_iter, *, show_tokens: bool = False) -> tuple[str, Usage | None]:
    """Render a streaming response with live updating. Returns (full_content, usage)."""
    full_content = ""
    full_reasoning = ""
    last_usage: Usage | None = None
    in_reasoning = False

    with Live("", console=console, refresh_per_second=15, vertical_overflow="visible") as live:
        for chunk in chunk_iter:
            if chunk.reasoning:
                if not in_reasoning:
                    in_reasoning = True
                full_reasoning += chunk.reasoning
                # Show reasoning in a dim panel
                display = Text()
                if full_reasoning:
                    display.append("thinking: ", style="dim yellow")
                    # Show last 200 chars of reasoning to keep it compact
                    tail = full_reasoning[-200:] if len(full_reasoning) > 200 else full_reasoning
                    display.append(tail, style="dim italic")
                    display.append("\n\n")
                if full_content:
                    display.append(full_content)
                live.update(display)

            if chunk.content:
                in_reasoning = False
                full_content += chunk.content
                try:
                    rendered = Markdown(full_content)
                except Exception:
                    rendered = Text(full_content)

                if full_reasoning:
                    display = Text()
                    display.append(f"[thought for {len(full_reasoning)} chars]\n\n", style="dim")
                    live.update(display)
                    # After first content chunk, just show the markdown
                    live.update(rendered)
                    full_reasoning_shown = True
                else:
                    live.update(rendered)

            if chunk.usage:
                last_usage = chunk.usage

        # Final render
        if full_content:
            try:
                live.update(Markdown(full_content))
            except Exception:
                live.update(Text(full_content))

    console.print()

    if show_tokens and last_usage:
        print_usage(last_usage)

    return full_content, last_usage


def render_static(content: str, *, show_tokens: bool = False, usage: Usage | None = None) -> None:
    """Render a non-streaming response."""
    try:
        console.print(Markdown(content))
    except Exception:
        console.print(content)
    console.print()

    if show_tokens and usage:
        print_usage(usage)
